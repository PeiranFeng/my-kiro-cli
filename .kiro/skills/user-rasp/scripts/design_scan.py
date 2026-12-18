"""Scan the design/ files a PR (or the working tree) changes, and report scope, stage status and traceability gaps.

CLI: python3 design_scan.py --repo <repo> [--base <branch>] [--only <group>]  -> one JSON line on stdout.
Library: scan(repo, base) returns the same dict; trace_rows(), impact_rows(), additions() and clause_rows() build the traceability, change-impact, added-decision and clause-mapping rows.
Read-only: only git and gh read commands run. Exit code 2 and one stderr line on failure.
"""
import argparse
import json
import os
import re
import subprocess
import sys

KIND = r'(?:[RASDTVG]|Phase)'
ID = rf'{KIND}-(?:IS\d+-)?\d{{3}}(?:\.(?:IS\d+-)?\d{{3}})*'
ITEM = re.compile(rf'^\s*- ({ID}):\s*(.*)')
REF = re.compile(rf'({ID})(?:@(\.{{1,2}}(?:/[\w.-]+)*))?')
STAGE1 = ('requirement.md', 'architecture.md', 'verification.md')
STAGE2 = ('specification.md', 'design.md', 'test.md')


def run(repo, *cmd, check=True):
    p = subprocess.run(cmd, cwd=repo, capture_output=True, text=True)
    if check and p.returncode:
        raise SystemExit(f'{" ".join(cmd)}: {p.stderr.strip()}')
    return p.stdout


def pr_info(repo):
    p = subprocess.run(['gh', 'pr', 'view', '--json', 'number,url,title,baseRefName,state,reviewDecision,statusCheckRollup'],
                       cwd=repo, capture_output=True, text=True)
    if p.returncode:
        return None
    info = json.loads(p.stdout)
    if info['state'] != 'OPEN':
        return None
    checks = info.pop('statusCheckRollup') or []
    info['checks'] = {}
    for c in checks:
        key = c.get('conclusion') or c.get('state') or c.get('status') or 'UNKNOWN'
        info['checks'][key] = info['checks'].get(key, 0) + 1
    return info


def changed_files(repo, base):
    """Files under design/ that differ from the merge base: committed on the branch, uncommitted, and untracked."""
    mb = run(repo, 'git', 'merge-base', 'HEAD', f'origin/{base}').strip()
    names = set(run(repo, 'git', 'diff', '--name-only', mb, '--', 'design').split())
    names |= set(run(repo, 'git', 'ls-files', '--others', '--exclude-standard', 'design').split())
    return sorted(n for n in names if n.endswith('.md') and os.path.exists(os.path.join(repo, n)))


def parent(i):
    return i.rsplit('.', 1)[0] if '.' in i else None


def ancestors(i):
    while parent(i):
        i = parent(i)
        yield i


class Design:
    """Every item under design/, keyed by (folder, id); folder is relative to design/."""

    def __init__(self, repo):
        self.root = os.path.join(repo, 'design')
        self.text, self.retired, self.files = {}, set(), {}
        for d, _, fs in os.walk(self.root):
            rel = os.path.relpath(d, self.root)
            for f in fs:
                if not f.endswith('.md'):
                    continue
                self.files.setdefault(rel, []).append(f)
                for line in open(os.path.join(d, f), encoding='utf-8'):
                    m = ITEM.match(line)
                    if m:
                        self.text[(rel, m.group(1))] = m.group(2)
                        if re.match(r'(RETIRED|REPLACED by)', m.group(2)):
                            self.retired.add((rel, m.group(1)))
        self.cites, self.dangling = {}, []
        for (k, i), t in self.text.items():
            for m in REF.finditer(t):
                tgt = os.path.normpath(os.path.join(k, m.group(2))) if m.group(2) else k
                if m.group(1) == i and tgt == k:
                    continue
                self.cites.setdefault((tgt, m.group(1)), set()).add((k, i))
                if (tgt, m.group(1)) not in self.text:
                    self.dangling.append(((k, i), (tgt, m.group(1))))

    def citers(self, x, types, descend=False):
        """Items of the given kinds citing x, an ancestor of x, or (descend) a descendant of x."""
        keys = [x] + [(x[0], a) for a in ancestors(x[1])]
        if descend:
            keys += [y for y in self.text if y[0] == x[0] and y[1].startswith(x[1] + '.')]
        return {c for y in keys for c in self.cites.get(y, ()) if kind(c) in types and c not in self.retired}

    def is_leaf(self, x):
        return not any(y[0] == x[0] and y[1].startswith(x[1] + '.') for y in self.text)


def kind(x):
    return x[1].split('-', 1)[0]


def is_meta(design, x):
    return design.text[x].startswith('覆盖目标')


COVER = {'R': ('S', '没有 S 条目覆盖该需求'), 'S': ('T', '没有 T 条目证明该规格'),
         'V': ('T', '没有 T 条目覆盖该验证'), 'A': ('DV', '没有 D 或 V 条目引用该架构约束')}
UP = {'D': ('S', 'D 条目没有引用 S 条目'), 'T': ('S', 'T 条目没有引用 S 条目'), 'S': ('R', 'S 条目没有引用 R 条目')}


def live_items(design, folder):
    return [x for x in design.text if x[0] == folder and x not in design.retired]


def coverage(design, folders):
    """Per kind: leaf count and how many leaves are cited directly, only through a parent item, or not at all.

    A parent item's citation covers its children only loosely, so it is counted apart from a direct citation.
    """
    counts = {t: {'leaves': 0, 'direct': 0, 'indirect': 0, 'none': 0} for t in COVER}
    items = []
    for k in folders:
        for x in live_items(design, k):
            t = kind(x)
            if t not in COVER or not design.is_leaf(x) or (t in 'VT' and is_meta(design, x)):
                continue
            want = COVER[t][0]
            direct = [c for c in design.cites.get(x, ()) if kind(c) in want and c not in design.retired]
            level = 'direct' if direct else ('indirect' if design.citers(x, want) else 'none')
            counts[t]['leaves'] += 1
            counts[t][level] += 1
            if level != 'direct':
                items.append((x, COVER[t][1] if level == 'none' else '仅经父条目覆盖，没有直接引用', level))
    return counts, items


def gaps(design, folders):
    """Link problems: items without an upward citation, dangling and retired references."""
    out = []
    for k in folders:
        for x in live_items(design, k):
            t = kind(x)
            if t in UP and not (t == 'T' and is_meta(design, x)):
                want = UP[t][0]
                chain = [x] + [(x[0], a) for a in ancestors(x[1])] + [y for y in design.text if y[0] == x[0] and y[1].startswith(x[1] + '.')]
                if not any(kind(r) == want for c in chain for r in refs_of(design, c)):
                    out.append((x, UP[t][1], 'link'))
    out += [(a, f'引用了不存在的条目 {b[1]}@{b[0]}', 'link') for a, b in design.dangling if a[0] in folders]
    out += [(a, f'引用了已退役的条目 {b[1]}', 'link') for b in design.retired for a in design.cites.get(b, ()) if a[0] in folders and a not in design.retired]
    return out


STOP_ID = re.compile(ID + r'(?:@[\w./-]*)?')
WORD = re.compile(r'[A-Za-z][A-Za-z0-9_]{2,}|\d+(?:\.\d+)?')
LIMIT_WORDS = ('少于', '不少于', '至少', '至多', '恰', '只', '仅', '全部', '每', '前', '不含', '不', '无', '保留', '独立', '之前', '之后', '不晚于', '早于')


FUNCTION_WORDS = {'and', 'all', 'from', 'the', 'for', 'with', 'not', 'are', 'any', 'has', 'its', 'into', 'than', 'then', 'that',
                  'this', 'when', 'where', 'which', 'can', 'may', 'must', 'only', 'each', 'per', 'via', 'one', 'two'}


def tokens(text):
    return {w.lower() for w in WORD.findall(STOP_ID.sub(' ', text))} - FUNCTION_WORDS


def additions(result, folders):
    """Words and numbers in S, D and T items that no Stage 1 item or glossary entry of the folders contains.

    Each one is a candidate decision the later stages added; the reader of the list classifies it.
    """
    d = result['_design']
    stage1 = set()
    for x in d.text:
        if x[0] in folders and kind(x) in 'RAVG':
            stage1 |= tokens(d.text[x])
    found = {}
    for x in sorted(d.text):
        if x[0] in folders and kind(x) in 'SDT' and x not in d.retired:
            for w in tokens(d.text[x]) - stage1:
                found.setdefault(w, []).append(x)
    return [{'token': w, 'items': xs} for w, xs in sorted(found.items())]


def clause_rows(result, folders):
    """Per top-level R item: its numbers and identifiers, and which citing S items contain each; limit words listed for manual mapping."""
    d = result['_design']
    rows = []
    for x in sorted(x for x in d.text if x[0] in folders and kind(x) == 'R' and '.' not in x[1] and x not in d.retired):
        fam = [y for y in d.text if y[0] == x[0] and (y == x or y[1].startswith(x[1] + '.'))]
        S = {c for y in fam for c in d.cites.get(y, ()) if kind(c) == 'S'}
        s_text = {s: tokens(' '.join(d.text[y] for y in d.text if y[0] == s[0] and (y == s or y[1].startswith(s[1] + '.')))) for s in S}
        text = ' '.join(d.text[y] for y in fam)
        rows.append({'id': x, 'limit_words': [w for w in LIMIT_WORDS if w in text],
                     'clauses': [{'token': w, 'in': sorted(s for s, ts in s_text.items() if w in ts)} for w in sorted(tokens(text))]})
    return rows


def refs_of(design, x):
    out = []
    for m in REF.finditer(design.text.get(x, '')):
        tgt = os.path.normpath(os.path.join(x[0], m.group(2))) if m.group(2) else x[0]
        out.append((tgt, m.group(1)))
    return out


def stage_status(design, folder, outside, pr):
    present = set(design.files.get(folder, []))
    def state(names, optional):
        got = [n for n in names if n in present]
        if len(got) == len(names):
            return '已完成'
        if got:
            return '部分'
        return '不适用' if optional else '未开始'
    return {
        'stage1': state(STAGE1, True), 'stage1_missing': [n for n in STAGE1 if n not in present],
        'stage2': state(STAGE2, False), 'stage2_missing': [n for n in STAGE2 if n not in present],
        'stage3': '已完成' if 'plan.md' in present else '未开始',
        'stage4': ('进行中' if ('progress.md' in present or any(f.startswith(folder + '/') for f in outside)) else '未开始'),
        'pr_review': '无进行中的 PR' if not pr else (pr.get('reviewDecision') or '无评审结论'),
    }


def group_key(design, folder):
    tags = [re.search(r'IS(\d+)', x[1]).group(1) for x in design.text if x[0] == folder and re.search(r'IS\d+', x[1])]
    return f'IS{max(set(tags), key=tags.count)}' if tags else folder


def scan(repo, base=None, only=None):
    repo = os.path.abspath(repo)
    base = base or (pr_info(repo) or {}).get('baseRefName')
    if not base:
        raise SystemExit('no open PR for the current branch: pass --base')
    files = changed_files(repo, base)
    design = Design(repo)
    folders = sorted({os.path.relpath(os.path.dirname(f), 'design') for f in files})
    outside = [f for f in set(run(repo, 'git', 'diff', '--name-only', run(repo, 'git', 'merge-base', 'HEAD', f'origin/{base}').strip()).split())
               if not f.startswith('design/')]
    pr = pr_info(repo)
    groups = {}
    for k in folders:
        groups.setdefault(group_key(design, k), []).append(k)
    if only:
        groups = {n: ks for n, ks in groups.items() if n == only or any(k.startswith(only) for k in ks)}
        folders = sorted(k for ks in groups.values() for k in ks)
        files = [f for f in files if os.path.relpath(os.path.dirname(f), 'design') in folders]
    g = gaps(design, folders)
    cov, cov_items = coverage(design, folders)
    return {
        'repo': repo, 'base': base, 'pr': pr, 'files': files, 'outside_design': sorted(outside),
        'groups': {name: {'folders': ks, 'stages': {k: stage_status(design, k, outside, pr) for k in ks},
                          'counts': {k: {t: sum(1 for x in design.text if x[0] == k and kind(x) == t) for t in 'RAVSDTG'} for k in ks}}
                   for name, ks in groups.items()},
        'coverage': cov,
        'gaps': [{'folder': x[0], 'id': x[1], 'problem': p, 'level': lv} for x, p, lv in cov_items + g],
        '_design': design,
    }


def trace_rows(result, folders):
    """One row per top-level R item of the folders: its S, D, V, T citers (children folded into their top-level item)."""
    d = result['_design']
    def top(c):
        return (c[0], c[1].split('.')[0])
    def show(cs):
        seen = []
        for c in sorted(top(c) for c in cs):
            if c not in seen:
                seen.append(c)
        return seen
    rows = []
    for x in sorted(x for x in d.text if x[0] in folders and kind(x) == 'R' and '.' not in x[1] and x not in d.retired):
        family = [y for y in d.text if y[0] == x[0] and (y == x or y[1].startswith(x[1] + '.'))]
        S = {c for y in family for c in d.cites.get(y, ()) if kind(c) == 'S'}
        D = {c for s in S for y in d.text if y[0] == s[0] and (y == s or y[1].startswith(s[1] + '.')) for c in d.cites.get(y, ()) if kind(c) == 'D'}
        T = {c for s in S for y in d.text if y[0] == s[0] and (y == s or y[1].startswith(s[1] + '.')) for c in d.cites.get(y, ()) if kind(c) == 'T'}
        V = {c for y in family for c in d.cites.get(y, ()) if kind(c) == 'V'}
        rows.append({'id': x, 'text': d.text[x], 'S': show(S), 'D': show(D), 'V': show(V), 'T': show(T)})
    return rows


def impact_rows(result, folders):
    """One row per top-level R, A and V item of the folders: the downstream S, D, V, T items a change to it would touch."""
    d = result['_design']

    def family(x):
        return [y for y in d.text if y[0] == x[0] and (y == x or y[1].startswith(x[1] + '.'))]

    def citers(xs, types):
        return {c for y in xs for c in d.cites.get(y, ()) if kind(c) in types and c not in d.retired}

    def top(c):
        return (c[0], c[1].split('.')[0])

    def show(cs):
        return sorted({top(c) for c in cs})

    rows = []
    for x in sorted(x for x in d.text if x[0] in folders and kind(x) in 'RAV' and '.' not in x[1] and x not in d.retired):
        fam = family(x)
        if kind(x) == 'R':
            S = citers(fam, 'S')
            D = citers([y for s in S for y in family(s)], 'D')
            T = citers([y for s in S for y in family(s)], 'T')
            V = citers(fam, 'V')
        elif kind(x) == 'A':
            S, D, V = set(), citers(fam, 'D'), citers(fam, 'V')
            T = citers([y for v in V for y in family(v)], 'T')
        else:
            S, D, V = set(), set(), set()
            T = citers(fam, 'T')
        parts = {'S': show(S), 'D': show(D), 'V': show(V), 'T': show(T)}
        rows.append({'id': x, 'kind': kind(x), 'text': d.text[x], **parts, 'total': sum(len(v) for v in parts.values())})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--repo', required=True)
    ap.add_argument('--base')
    ap.add_argument('--only', help='keep one group: an issue tag such as IS<number>, or a folder prefix under design/')
    a = ap.parse_args()
    try:
        r = scan(a.repo, a.base, a.only)
    except SystemExit as e:
        print(e, file=sys.stderr)
        sys.exit(2)
    r.pop('_design')
    print(json.dumps(r, ensure_ascii=False))


if __name__ == '__main__':
    main()
