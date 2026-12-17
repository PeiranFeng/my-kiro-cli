"""Inline-SVG chart helpers for the summary HTML; every title, legend and note is page text, never SVG text.

Usage: import this module, put CHART_CSS into the page <style>, and embed the returned HTML strings.
"""

import html as _html

PALETTE = ['#2d6cdf', '#e0702b', '#2e9d5b', '#8e5bd1', '#999999']

CHART_CSS = """
  .chart { margin: 14px 0 18px; padding: 10px 12px; border: 1px solid #e3e6ee; border-radius: 6px; background: #fbfcfe; }
  .chart .ct { font-size: 14px; font-weight: 600; margin-bottom: 6px; }
  .chart .lg { margin: 4px 0 6px; font-size: 12px; }
  .chart .lg span { display: block; margin: 2px 0; }
  .chart .lg i { display: inline-block; width: 12px; height: 12px; margin-right: 6px; vertical-align: -1px; }
  .chart .src { font-size: 12px; color: #666; margin-top: 4px; }
  .stats { display: flex; flex-wrap: wrap; gap: 12px; margin: 10px 0; }
  .stat { flex: 1 1 200px; border: 1px solid #d8dee9; border-radius: 6px; padding: 10px 14px; background: #f7f9fd; }
  .stat .n { font-size: 24px; font-weight: 700; color: #2d6cdf; }
  .stat .l { font-size: 12px; color: #555; }
"""

NAV_CSS = """
  html { scroll-behavior: smooth; }
  [id] { scroll-margin-top: 12px; }
  .nav { position: fixed; top: 0; left: 0; bottom: 0; width: 248px; overflow-y: auto; box-sizing: border-box; padding: 18px 12px; background: #fff; border-right: 1px solid #e3e6ee; font-size: 13px; }
  .nav a { display: block; padding: 4px 8px; border-radius: 4px; color: #3b4254; text-decoration: none; }
  .nav a:hover { background: #eef3fd; color: #2d6cdf; }
  .nav .l1 { margin-top: 8px; font-weight: 600; }
  .nav .l2 { padding-left: 24px; font-size: 12px; color: #5b6478; }
  .nav a[class*="s-"]::before { content: ""; display: inline-block; width: 8px; height: 8px; margin-right: 6px; border-radius: 50%; }
  .nav a.s-active::before, .nav a.s-open::before, .nav a.s-done::before { background: #2e9d5b; }
  .nav a.s-blocked::before { background: #e0702b; }
  .nav a.s-archived::before { background: #aab0bd; }
  .main { margin-left: 248px; }
  @media (max-width: 900px) { .nav { position: static; width: auto; border-right: 0; border-bottom: 1px solid #e3e6ee; } .main { margin-left: 0; } }
  @media print { .nav { display: none; } .main { margin-left: 0; } }
"""


def sidebar(entries: list[tuple]) -> str:
    """entries: [(section id, title, [(subsection id, title)], optional status)]; status is a key of summary_page.STATUS_LABEL and shows as a colored dot."""
    esc = _html.escape
    parts = ['<nav class="nav">']
    for sid, title, children, *rest in entries:
        status = f' s-{rest[0]}' if rest and rest[0] else ''
        parts.append(f'<a class="l1{status}" href="#{sid}">{esc(title)}</a>')
        parts.extend(f'<a class="l2" href="#{cid}">{esc(ctitle)}</a>' for cid, ctitle in children)
    parts.append('</nav>')
    return ''.join(parts)


def _wrap(title: str, svg: str, note: str = '', legend: str = '') -> str:
    note_html = f'<div class="src">{note}</div>' if note else ''
    return f'<div class="chart"><div class="ct">{title}</div>{legend}{svg}{note_html}</div>'


def _legend(entries: list[tuple[str, str]]) -> str:
    return '<div class="lg">' + ''.join(f'<span><i style="background:{c}"></i>{t}</span>' for t, c in entries) + '</div>'


def stat_cards(cards: list[tuple[str, str]]) -> str:
    """cards: [(big number, label)]."""
    return '<div class="stats">' + ''.join(f'<div class="stat"><div class="n">{n}</div><div class="l">{l}</div></div>' for n, l in cards) + '</div>'


def hbar(title: str, items: list[tuple[str, float]], unit: str = '', fmt: str = '{:,.0f}', label_w: int = 300,
         colors: list[str] | None = None, note: str = '', width: int = 820) -> str:
    """Horizontal bars; label_w must fit the longest label at 7 px per ASCII character and 13 px per Chinese character."""
    top = max(v for _, v in items) or 1
    bar_h, gap = 22, 8
    parts = [f'<svg viewBox="0 0 {width} {10 + len(items) * (bar_h + gap)}" width="100%" role="img" aria-label="{title}">']
    for i, (label, v) in enumerate(items):
        y = 6 + i * (bar_h + gap)
        w = (width - label_w - 130) * v / top
        parts.append(f'<text x="{label_w - 8}" y="{y + 15}" font-size="12" text-anchor="end">{label}</text>')
        parts.append(f'<rect x="{label_w}" y="{y}" width="{max(w, 1):.1f}" height="{bar_h}" fill="{colors[i] if colors else PALETTE[0]}" rx="2"/>')
        parts.append(f'<text x="{label_w + w + 6:.1f}" y="{y + 15}" font-size="12">{fmt.format(v)}{unit}</text>')
    parts.append('</svg>')
    return _wrap(title, ''.join(parts), note)


def gbar(title: str, categories: list[str], series: list[tuple[str, list[float]]], fmt: str = '{:,.0f}',
         note: str = '', width: int = 820, height: int = 270) -> str:
    """Vertical grouped bars; category labels stay short (one line under the group), series names go to the legend."""
    left, bottom, top = 70, 30, 16
    plot_h = height - top - bottom
    peak = max(v for _, vs in series for v in vs) or 1
    group_w = (width - left - 10) / len(categories)
    bar_w = group_w * 0.8 / len(series)
    parts = [f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" aria-label="{title}">']
    for t in range(5):
        y = top + plot_h - plot_h * t / 4
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{width - 10}" y2="{y:.1f}" stroke="#e3e6ee"/>'
                     f'<text x="{left - 6}" y="{y + 4:.1f}" font-size="11" text-anchor="end">{fmt.format(peak * t / 4)}</text>')
    for i, category in enumerate(categories):
        x0 = left + i * group_w + group_w * 0.1
        for k, (_, values) in enumerate(series):
            h = plot_h * values[i] / peak
            x = x0 + k * bar_w
            parts.append(f'<rect x="{x:.1f}" y="{top + plot_h - h:.1f}" width="{bar_w - 2:.1f}" height="{max(h, 0.5):.1f}" fill="{PALETTE[k]}"/>')
            parts.append(f'<text x="{x + bar_w / 2 - 1:.1f}" y="{top + plot_h - h - 4:.1f}" font-size="10" text-anchor="middle">{fmt.format(values[i])}</text>')
        parts.append(f'<text x="{left + i * group_w + group_w / 2:.1f}" y="{top + plot_h + 18}" font-size="12" text-anchor="middle">{category}</text>')
    parts.append('</svg>')
    return _wrap(title, ''.join(parts), note, _legend([(name, PALETTE[k]) for k, (name, _) in enumerate(series)]))


def stack(title: str, parts_: list[tuple[str, int, str]], total_label: str, note: str = '', width: int = 820) -> str:
    """One stacked bar; parts_: [(name, count, color)]; names and shares go to the legend, one entry per line."""
    total = sum(v for _, v, _ in parts_)
    svg = [f'<svg viewBox="0 0 {width} 44" width="100%" role="img" aria-label="{title}">']
    x = 0.0
    for _, v, color in parts_:
        w = (width - 20) * v / total
        svg.append(f'<rect x="{x:.1f}" y="6" width="{w:.1f}" height="32" fill="{color}"/>')
        x += w
    svg.append('</svg>')
    legend = _legend([(f'{name}：{v:,}（{100 * v / total:.1f}%）', color) for name, v, color in parts_])
    return _wrap(title, ''.join(svg), f'{note} {total_label}：{total:,}'.strip(), legend)
