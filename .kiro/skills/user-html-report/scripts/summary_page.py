"""Page builder for the summary HTML: one deterministic layout with sidebar, overview table, conclusion card,
status badges, filterable tables, folding and hover tips. Standard library only; the only scripts are the pen script and its data block (summary_pen).

Usage: put this directory on sys.path, build a Page, call add/h2/h3/table/..., then render() and write the string.
render() raises ValueError when check() finds a broken anchor, a duplicate id, an invalid SVG, an external resource or a script other than the pen's.
"""
import html as _html
import json
import re
import xml.dom.minidom
from html.parser import HTMLParser

import summary_charts as charts
import summary_pen as pen

STATUS_LABEL = {'active': ('进行中', 'ok'), 'blocked': ('暂停', 'warn'), 'archived': ('已归档', 'mute'),
                'open': ('开放', 'ok'), 'done': ('已解释', 'ok')}
BADGE_KINDS = ('ok', 'warn', 'bad', 'info', 'plan', 'mute')
MAX_FILTER_VALUES = 8
PEN_SCRIPT_EXTERNAL = re.compile(r'https?:|\bfetch\s*\(|XMLHttpRequest|\bimport\s*\(|importScripts|WebSocket|sendBeacon')
SCRIPT_BLOCK = re.compile(r'<script\b.*?</script>', re.S)
TIP_SKIP_TAGS = {'a', 'abbr', 'code', 'svg', 'style', 'script', 'title', 'nav', 'summary', 'h1', 'h2', 'h3'}

BASE_CSS = """
  :root { --accent: #2d6cdf; --ink: #222a3a; --muted: #5b6478; --line: #e3e6ee; --bg: #f4f6fb; }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--bg); color: var(--ink); line-height: 1.7; font-size: 15px;
         font-family: -apple-system, "Segoe UI", "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", sans-serif; }
  [hidden] { display: none !important; }
  .hero { padding: 28px 32px 22px; background: #14171f; color: #fff; }
  .hero h1 { margin: 0 0 8px; font-size: 24px; line-height: 1.4; }
  .hero .meta { font-size: 13px; opacity: .92; }
  .hero code { background: rgba(255, 255, 255, .22); color: #fff; }
  .hero a { color: #fff; text-decoration: underline; }
  .content { max-width: 1120px; padding: 20px 32px 60px; }
  .card { margin: 18px 0; padding: 6px 22px 16px; background: #fff; border: 1px solid var(--line); border-radius: 10px; box-shadow: 0 1px 3px rgba(30, 40, 70, .05); }
  h2 { margin: 18px 0 10px; padding-left: 10px; border-left: 4px solid var(--accent); font-size: 19px; }
  h3 { margin: 22px 0 8px; font-size: 16px; }
  p { margin: 8px 0; }
  a { color: var(--accent); }
  code { padding: 1px 5px; border-radius: 3px; background: #f1f3f7; font-size: 12.5px; font-family: ui-monospace, "SFMono-Regular", Consolas, monospace; }
  ul { margin: 8px 0; padding-left: 22px; }
  li { margin: 3px 0; }
  .concl { margin: 14px 0; padding: 10px 18px 12px; background: #f1f9f3; border: 1px solid #b9dcc4; border-left: 5px solid #2e9d5b; border-radius: 8px; }
  .concl .ch { margin-bottom: 2px; font-weight: 700; color: #1f7a45; }
  .badge { display: inline-block; padding: 0 8px; margin: 0 2px; border-radius: 10px; font-size: 12px; line-height: 20px; white-space: nowrap; }
  .b-ok { background: #e3f4e9; color: #1f7a45; }
  .b-warn { background: #fdecdc; color: #b4531a; }
  .b-bad { background: #fde3e3; color: #b42a2a; }
  .b-info { background: #e5eefc; color: #2457b5; }
  .b-plan { background: #efe6fa; color: #6a3fb0; }
  .b-mute { background: #eceef2; color: #5b6478; }
  .tablewrap { max-height: 70vh; overflow: auto; border: 1px solid var(--line); border-radius: 8px; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; }
  th, td { padding: 7px 10px; border-bottom: 1px solid var(--line); text-align: left; vertical-align: top; }
  thead th { position: sticky; top: 0; z-index: 1; background: #eef2fa; border-bottom: 2px solid #cdd6e8; }
  tbody tr:nth-child(even) { background: #fafbfe; }
  tbody tr:hover { background: #eef3fd; }
  .tf { position: relative; margin: 10px 0; }
  .rf { position: absolute; opacity: 0; pointer-events: none; }
  .filters { display: flex; flex-wrap: wrap; gap: 6px 18px; margin: 0 0 8px; font-size: 12.5px; }
  .filters .fg { display: flex; flex-wrap: wrap; align-items: center; gap: 4px; }
  .filters .fl { color: var(--muted); margin-right: 2px; }
  .filters label { padding: 1px 10px; border: 1px solid var(--line); border-radius: 12px; background: #fff; cursor: pointer; }
  .filters label:hover { border-color: var(--accent); }
  details.fold { margin: 8px 0; border: 1px solid var(--line); border-radius: 8px; background: #fbfcfe; }
  details.fold > summary { padding: 7px 14px; cursor: pointer; font-weight: 600; color: var(--muted); }
  details.fold[open] > summary { border-bottom: 1px solid var(--line); }
  details.fold > .fb { padding: 4px 16px 10px; }
  abbr.tip { text-decoration: underline dotted var(--accent); text-underline-offset: 3px; cursor: help; }
  .ov td:first-child { white-space: nowrap; font-weight: 600; }
  @media (max-width: 900px) { .hero { padding: 20px 16px; } .content { padding: 12px 12px 40px; } .card { padding: 4px 12px 12px; } }
  @media print { .card { box-shadow: none; } .tablewrap { max-height: none; overflow: visible; } details.fold > .fb { display: block; } }
"""


class Raw(str):
    """Cell or fragment content that is already HTML."""


def md(text: str) -> str:
    """Escape text; a backtick pair becomes code."""
    return re.sub(r'`([^`]+)`', r'<code>\1</code>', _html.escape(text))


def _cell(value) -> str:
    return str(value) if isinstance(value, Raw) else md(str(value))


def _plain(value) -> str:
    return re.sub(r'<[^>]+>', '', _html.unescape(str(value))).strip() if isinstance(value, Raw) else str(value).strip()


def badge(text: str, kind: str = 'mute') -> Raw:
    if kind not in BADGE_KINDS:
        raise ValueError(f'badge kind {kind!r} is not one of {BADGE_KINDS}')
    return Raw(f'<span class="badge b-{kind}">{_html.escape(text)}</span>')


def status_badge(status: str) -> Raw:
    label, kind = STATUS_LABEL[status]
    return badge(label, kind)


def _apply_tips(fragment: str, tips: dict[str, str]) -> str:
    """Wrap each tip key found in running text with <abbr data-note> (the pen script shows it as the first note); tags, links, headings, SVG and existing abbr are left alone."""
    if not tips:
        return fragment
    keys = sorted(tips, key=len, reverse=True)
    pattern = re.compile(r'(?<![A-Za-z0-9-])(' + '|'.join(re.escape(k) for k in keys) + r')(?![A-Za-z0-9-])')
    out, skip = [], 0
    for token in re.split(r'(<[^>]+>)', fragment):
        if token.startswith('<'):
            m = re.match(r'<(/?)([a-zA-Z0-9]+)', token)
            if m and m.group(2).lower() in TIP_SKIP_TAGS and not token.endswith('/>'):
                skip += -1 if m.group(1) else 1
                skip = max(skip, 0)
            out.append(token)
        elif skip:
            out.append(token)
        else:
            out.append(pattern.sub(lambda mm: f'<abbr class="tip" data-note="{_html.escape(tips[mm.group(1)], quote=True)}">{mm.group(1)}</abbr>', token))
    return ''.join(out)


class _Checker(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids, self.dup, self.hrefs, self.problems = set(), set(), [], []
        self.script_text: dict[str, str] = {}
        self._script_id = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if 'id' in a:
            (self.dup if a['id'] in self.ids else self.ids).add(a['id'])
        if tag == 'a' and (a.get('href') or '').startswith('#'):
            self.hrefs.append(a['href'][1:])
        if tag == 'script':
            self._start_script(a)
        elif tag in ('link', 'iframe', 'img', 'object', 'embed'):
            self.problems.append(f'<{tag}> is not allowed')

    def _start_script(self, a):
        kind = (a.get('type') or '').lower()
        expected = pen.DATA_ID if kind == 'application/json' else pen.SCRIPT_ID if kind == '' else None
        if expected is None or a.get('id') != expected or 'src' in a:
            self.problems.append('<script> is not allowed except the pen script and the pen data block')
            return
        self._script_id = expected
        self.script_text[expected] = ''

    def handle_data(self, data):
        if self._script_id:
            self.script_text[self._script_id] += data

    def handle_endtag(self, tag):
        if tag == 'script':
            self._script_id = None


def check(doc: str) -> list[str]:
    """Return the problems of a rendered page: duplicate ids, dangling anchors, invalid SVG, external resources, foreign scripts."""
    c = _Checker()
    c.feed(doc)
    problems = list(c.problems)
    for script_id, text in c.script_text.items():
        if script_id == pen.DATA_ID:
            try:
                data = json.loads(text)
                valid = isinstance(data, dict) and isinstance(data.get('marks'), list) and isinstance(data.get('notes'), list)
            except ValueError:
                valid = False
            if not valid:
                problems.append('pen data block is not an object with "marks" and "notes" arrays')
        elif m := PEN_SCRIPT_EXTERNAL.search(text):
            problems.append(f'pen script references an external resource: {m.group(0)}')
    markup = SCRIPT_BLOCK.sub('', doc)
    problems += [f'duplicate id {i}' for i in sorted(c.dup)]
    problems += [f'anchor #{h} has no id' for h in sorted(set(c.hrefs) - c.ids - c.dup)]
    if re.search(r'@import|url\(\s*[\'"]?https?:', markup):
        problems.append('stylesheet loads an external resource')
    for svg in re.findall(r'<svg.*?</svg>', markup, flags=re.S):
        try:
            xml.dom.minidom.parseString(svg)
        except Exception as e:
            problems.append(f'invalid SVG: {e}')
    return problems


class Page:
    def __init__(self, title: str, meta: str = ''):
        self.title, self.meta = title, meta
        self.body: list[str] = []
        self.nav: list[tuple] = []
        self.css: list[str] = []
        self.tips: dict[str, str] = {}
        self._card_open = False
        self._tables = 0

    # structure
    def add(self, fragment: str) -> None:
        self.body.append(fragment)

    def p(self, text: str) -> None:
        self.add(f'<p>{md(text)}</p>')

    def ul(self, items: list[str]) -> None:
        self.add('<ul>' + ''.join(f'<li>{md(i)}</li>' for i in items) + '</ul>')

    def h2(self, id_: str, title: str, status: str | None = None) -> None:
        """Start a card; nav gets a level-1 entry, with a status dot when status is active, blocked or archived."""
        self._close_card()
        badge_html = status_badge(status) if status else ''
        self.add(f'<section class="card"><h2 id="{id_}">{md(title)} {badge_html}</h2>')
        self._card_open = True
        self.nav.append((id_, title, [], status))

    def h3(self, id_: str, title: str) -> None:
        if not self.nav:
            raise ValueError('h3 needs a preceding h2')
        self.add(f'<h3 id="{id_}">{md(title)}</h3>')
        self.nav[-1][2].append((id_, title))

    def _close_card(self) -> None:
        if self._card_open:
            self.add('</section>')
            self._card_open = False

    # components
    def conclusion(self, fragment: str, label: str = '结论') -> None:
        self.add(f'<div class="concl"><div class="ch">{md(label)}</div>{fragment}</div>')

    def fold(self, summary: str, fragment: str, open_: bool = False) -> None:
        self.add(f'<details class="fold"{" open" if open_ else ""}><summary>{md(summary)}</summary><div class="fb">{fragment}</div></details>')

    def tip(self, key: str, text: str) -> None:
        self.tips[key] = text

    def overview(self, rows: list[tuple[str, str, str, str, str]]) -> None:
        """rows: (section id, title, status, updated time, one-sentence summary); the title links to the section."""
        body = [(Raw(f'<a href="#{i}">{md(t)}</a>'), status_badge(s), u, d) for i, t, s, u, d in rows]
        self.add(self.table(['条目', '状态', '更新时间（北京时间）', '一句话进展'], body, cls='ov'))

    def table(self, head: list[str], rows: list[tuple], filters: dict[int, str] | None = None,
              pills: dict[str, str] | None = None, cls: str = '') -> str:
        """filters maps a column index to its label and adds pure-CSS filter buttons over the column's distinct values;
        pills maps a cell text prefix to a badge kind."""
        self._tables += 1
        tid = f't{self._tables}'
        filters = filters or {}
        pills = pills or {}
        values = {}
        for col in filters:
            seen = []
            for r in rows:
                v = _plain(r[col])
                if v not in seen:
                    seen.append(v)
            if len(seen) > MAX_FILTER_VALUES:
                raise ValueError(f'column {col} has {len(seen)} distinct values; a filter allows at most {MAX_FILTER_VALUES}')
            values[col] = seen

        def render_cell(v):
            text = _plain(v)
            for prefix, kind in pills.items():
                if text.startswith(prefix):
                    return str(badge(text, kind))
            return _cell(v)

        head_html = ''.join(f'<th>{md(h)}</th>' for h in head)
        body_html = []
        for r in rows:
            attrs = ''.join(f' data-v{c}="{values[c].index(_plain(r[c]))}"' for c in filters)
            body_html.append(f'<tr{attrs}>' + ''.join(f'<td>{render_cell(v)}</td>' for v in r) + '</tr>')
        table_html = f'<div class="tablewrap"><table class="{cls}"><thead><tr>{head_html}</tr></thead><tbody>{"".join(body_html)}</tbody></table></div>'
        if not filters:
            return table_html
        radios, groups = [], []
        for col, label in filters.items():
            radios.append(f'<input class="rf" type="radio" name="{tid}-c{col}" id="{tid}-c{col}-all" checked>')
            labels = [f'<label for="{tid}-c{col}-all">全部</label>']
            self.css.append(f'#{tid}-c{col}-all:checked ~ .filters label[for="{tid}-c{col}-all"]{{background:var(--accent);border-color:var(--accent);color:#fff}}')
            for k, v in enumerate(values[col]):
                radios.append(f'<input class="rf" type="radio" name="{tid}-c{col}" id="{tid}-c{col}-{k}">')
                labels.append(f'<label for="{tid}-c{col}-{k}">{md(v)}</label>')
                self.css.append(f'#{tid}-c{col}-{k}:checked ~ .tablewrap tbody tr:not([data-v{col}="{k}"]){{display:none}}')
                self.css.append(f'#{tid}-c{col}-{k}:checked ~ .filters label[for="{tid}-c{col}-{k}"]{{background:var(--accent);border-color:var(--accent);color:#fff}}')
            groups.append(f'<div class="fg"><span class="fl">{md(label)}：</span>{"".join(labels)}</div>')
        return f'<div class="tf">{"".join(radios)}<div class="filters">{"".join(groups)}</div>{table_html}</div>'

    def add_table(self, *args, **kwargs) -> None:
        self.add(self.table(*args, **kwargs))

    # output
    def render(self) -> str:
        self._close_card()
        nav = charts.sidebar([(i, t, c, s) for i, t, c, s in self.nav])
        content = _apply_tips(''.join(self.body), self.tips)
        css = charts.CHART_CSS + charts.NAV_CSS + BASE_CSS + pen.PEN_CSS + '\n'.join(self.css)
        doc = (f'<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
               f'<meta name="viewport" content="width=device-width, initial-scale=1">'
               f'<title>{_html.escape(self.title)}</title><style>{css}</style></head><body>{nav}'
               f'<div class="main"><header class="hero"><h1>{md(self.title)}</h1><div class="meta">{self.meta}</div></header>'
               f'<div class="content">{content}</div></div>{pen.markup()}</body></html>')
        problems = check(doc)
        if problems:
            raise ValueError('; '.join(problems))
        return doc
