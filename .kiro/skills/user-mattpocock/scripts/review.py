"""Spaced-review scheduler for a teach workspace; the topic decides what an item is, config.json decides carriers and pacing.

Files live in <workspace>/review/: state.json (items and their history) and config.json (optional, see DEFAULT_CONFIG).
Dates are Beijing calendar dates; every command that changes state rewrites state.json atomically, and any error leaves it untouched.
"""
import argparse
import json
import os
import sys
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

DEFAULT_CONFIG = {
    'intervals': [1, 3, 7, 14, 30, 60],
    'carriers': {},
    'minutes': {'closed': 1, 'open': 3},
    'new_content_limit_minutes': 45,
    'daily_limit_minutes': 90,
}
CARRIER_TYPES = ('closed', 'open')
MIN_CARRIERS = 3
STATUS_DAYS = 7


class ReviewError(Exception):
    pass


def read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except json.JSONDecodeError as e:
        raise ReviewError(f'{path}: invalid JSON at line {e.lineno}: {e.msg}') from e


def parse_date(text, where: str) -> date:
    try:
        return date.fromisoformat(text)
    except (TypeError, ValueError) as e:
        raise ReviewError(f'{where}: date must be YYYY-MM-DD, got {text!r}') from e


def load_config(path: Path) -> dict:
    cfg = {key: (value.copy() if isinstance(value, (dict, list)) else value) for key, value in DEFAULT_CONFIG.items()}
    if path.exists():
        user = read_json(path)
        unknown = sorted(set(user) - set(cfg))
        if unknown:
            raise ReviewError(f'{path}: unknown keys {unknown}, allowed {sorted(cfg)}')
        cfg['minutes'].update(user.pop('minutes', {}))
        cfg.update(user)
    check_config(cfg, path)
    return cfg


def check_config(cfg: dict, path: Path):
    intervals = cfg['intervals']
    if not intervals or any(not isinstance(n, int) or n < 1 for n in intervals) or intervals != sorted(set(intervals)):
        raise ReviewError(f'{path}: intervals must be strictly increasing positive integers, got {intervals}')
    bad = {name: kind for name, kind in cfg['carriers'].items() if kind not in CARRIER_TYPES}
    if bad:
        raise ReviewError(f'{path}: carrier types must be one of {CARRIER_TYPES}, got {bad}')
    if set(cfg['minutes']) != set(CARRIER_TYPES) or any(m <= 0 for m in cfg['minutes'].values()):
        raise ReviewError(f'{path}: minutes needs a positive number for each of {CARRIER_TYPES}, got {cfg["minutes"]}')
    if cfg['new_content_limit_minutes'] <= 0 or cfg['daily_limit_minutes'] < max(cfg['minutes'].values()):
        raise ReviewError(f'{path}: new_content_limit_minutes must be positive and daily_limit_minutes at least the longest item')


def load_state(path: Path, cfg: dict) -> dict:
    if not path.exists():
        return {'items': []}
    state = read_json(path)
    for item in state['items']:
        unknown = [c for c in item['carriers'] if c not in cfg['carriers']]
        if unknown:
            raise ReviewError(f'{path}: item {item["id"]!r} uses carriers {unknown} that config.json does not define')
    return state


def save_state(path: Path, state: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix='.tmp')
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def add_item(state: dict, cfg: dict, item_id: str, text: str, carriers: list[str], today: date) -> dict:
    if any(i['id'] == item_id for i in state['items']):
        raise ReviewError(f'add: id {item_id!r} already exists')
    if len(carriers) < MIN_CARRIERS or len(set(carriers)) != len(carriers):
        raise ReviewError(f'add: item {item_id!r} needs at least {MIN_CARRIERS} distinct carriers, got {carriers}')
    unknown = [c for c in carriers if c not in cfg['carriers']]
    if unknown:
        raise ReviewError(f'add: carriers {unknown} are not defined in config.json (defined: {sorted(cfg["carriers"])})')
    item = {
        'id': item_id, 'text': text, 'stage': 1,
        'last_reviewed': today.isoformat(),
        'next_due': (today + timedelta(days=cfg['intervals'][0])).isoformat(),
        'carriers': carriers, 'history': [],
    }
    state['items'].append(item)
    return item


def apply_result(item: dict, cfg: dict, day: date, carrier: str, correct: bool, key: str) -> bool:
    """Returns False when this result was already recorded under the same key."""
    if any(h['key'] == key for h in item['history']):
        return False
    if carrier not in item['carriers']:
        raise ReviewError(f'record: item {item["id"]!r} has no carrier {carrier!r} (has {item["carriers"]})')
    if day <= date.fromisoformat(item['last_reviewed']):
        raise ReviewError(f'record: item {item["id"]!r} was last reviewed on {item["last_reviewed"]}, practice date {day} is not later')
    intervals = cfg['intervals']
    item['stage'] = min(item['stage'] + 1, len(intervals)) if correct else 1
    item['last_reviewed'] = day.isoformat()
    item['next_due'] = (day + timedelta(days=intervals[item['stage'] - 1])).isoformat()
    item['history'].append({'date': day.isoformat(), 'carrier': carrier, 'correct': correct, 'key': key})
    return True


def record(state: dict, cfg: dict, day: date, results: list[tuple[str, str, bool, str]]) -> int:
    """results are (item_id, carrier, correct, key); returns how many were newly applied."""
    by_id = {i['id']: i for i in state['items']}
    missing = sorted({r[0] for r in results if r[0] not in by_id})
    if missing:
        raise ReviewError(f'record: unknown item ids {missing}; nothing was written')
    return sum(apply_result(by_id[item_id], cfg, day, carrier, correct, key) for item_id, carrier, correct, key in results)


def results_from_file(path: Path) -> tuple[date, list[tuple[str, str, bool, str]]]:
    data = read_json(path)
    for field in ('practice_date', 'reviews'):
        if field not in data:
            raise ReviewError(f'{path}: missing field {field!r}')
    results = []
    for n, r in enumerate(data['reviews']):
        if not (isinstance(r.get('item_id'), str) and isinstance(r.get('carrier'), str) and isinstance(r.get('correct'), bool)):
            raise ReviewError(f'{path}: reviews[{n}] needs string item_id, string carrier and boolean correct, got {r}')
        results.append((r['item_id'], r['carrier'], r['correct'], f'{path.name}|{r["item_id"]}|{r["carrier"]}'))
    return parse_date(data['practice_date'], f'{path}: practice_date'), results


def pick_carrier(item: dict) -> str:
    """The carrier unused for longest, never the one used last time."""
    last_used = {h['carrier']: h['date'] for h in item['history']}
    previous = item['history'][-1]['carrier'] if item['history'] else None
    return min((c for c in item['carriers'] if c != previous), key=lambda c: last_used.get(c, ''))


def plan_due(state: dict, cfg: dict, today: date) -> dict:
    rows = []
    for item in state['items']:
        overdue = (today - date.fromisoformat(item['next_due'])).days
        if overdue < 0:
            continue
        carrier = pick_carrier(item)
        kind = cfg['carriers'][carrier]
        rows.append({'id': item['id'], 'text': item['text'], 'carrier': carrier, 'type': kind,
                     'minutes': cfg['minutes'][kind], 'overdue_days': overdue})
    rows.sort(key=lambda r: (-r['overdue_days'], r['id']))
    due_minutes = sum(r['minutes'] for r in rows)
    scheduled, used = [], 0
    for r in rows:
        if used + r['minutes'] > cfg['daily_limit_minutes']:
            break
        scheduled.append(r)
        used += r['minutes']
    return {'date': today.isoformat(), 'due_minutes': due_minutes,
            'allow_new': due_minutes <= cfg['new_content_limit_minutes'],
            'items': scheduled, 'deferred': [r['id'] for r in rows[len(scheduled):]]}


def summarize(state: dict, cfg: dict, today: date) -> dict:
    plan = plan_due(state, cfg, today)
    since = (today - timedelta(days=STATUS_DAYS - 1)).isoformat()
    recent = [h for i in state['items'] for h in i['history'] if since <= h['date'] <= today.isoformat()]
    return {
        'date': today.isoformat(),
        'stages': {str(s): sum(i['stage'] == s for i in state['items']) for s in range(1, len(cfg['intervals']) + 1)},
        'due_count': len(plan['items']) + len(plan['deferred']),
        'due_minutes': plan['due_minutes'],
        'recent': {'days': STATUS_DAYS, 'correct': sum(h['correct'] for h in recent), 'total': len(recent)},
    }


def beijing_today() -> date:
    return datetime.now(ZoneInfo('Asia/Shanghai')).date()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--workspace', required=True, type=Path, help='teach/<topic> directory')
    p.add_argument('--today', help='override today (YYYY-MM-DD), for tests')
    sub = p.add_subparsers(dest='command', required=True)
    sub.add_parser('due')
    sub.add_parser('status')
    a = sub.add_parser('add')
    a.add_argument('--id', required=True)
    a.add_argument('--text', required=True)
    a.add_argument('--carriers', required=True, help='comma separated')
    r = sub.add_parser('record')
    r.add_argument('--file', type=Path)
    r.add_argument('--item')
    r.add_argument('--carrier')
    r.add_argument('--correct', choices=('true', 'false'))
    r.add_argument('--date')
    return p


def run(args) -> dict:
    review_dir = args.workspace / 'review'
    cfg = load_config(review_dir / 'config.json')
    state_path = review_dir / 'state.json'
    state = load_state(state_path, cfg)
    today = parse_date(args.today, '--today') if args.today else beijing_today()
    if args.command == 'due':
        return plan_due(state, cfg, today)
    if args.command == 'status':
        return summarize(state, cfg, today)
    if args.command == 'add':
        item = add_item(state, cfg, args.id, args.text, [c.strip() for c in args.carriers.split(',')], today)
        save_state(state_path, state)
        return {'id': item['id'], 'next_due': item['next_due']}
    manual = (args.item, args.carrier, args.correct, args.date)
    if args.file is not None:
        if any(v is not None for v in manual):
            raise ReviewError('record: use either --file or --item/--carrier/--correct/--date, not both')
        day, results = results_from_file(args.file)
    else:
        if any(v is None for v in manual):
            raise ReviewError('record: without --file all of --item, --carrier, --correct and --date are required')
        day = parse_date(args.date, '--date')
        results = [(args.item, args.carrier, args.correct == 'true', f'manual|{args.date}|{args.item}|{args.carrier}')]
    applied = record(state, cfg, day, results)
    save_state(state_path, state)
    return {'recorded': applied, 'skipped': len(results) - applied}


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result = run(args)
    except ReviewError as e:
        print(f'error: {e}', file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
