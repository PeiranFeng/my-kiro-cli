"""Highlighter ("pen") for self-contained HTML: CSS, markup and one inline script, plus the empty JSON block the script
reads saved highlights and notes from. Standard library only; no external resource.

Two entry points: markup()/PEN_CSS for a page builder that assembles its own document (summary_page.Page), and
inject() for an HTML file written by someone else (the teach lessons).
The sources live in pen/ (pen.css, pen.html, pen.js) and are read once at import.
"""
import json
import re
from pathlib import Path

SCRIPT_ID = 'pen-script'
DATA_ID = 'pen-data'
EMPTY_DATA = '{"marks":[],"notes":[]}'
DATA_PROBLEM = 'pen data block is not an object with "marks" and "notes" arrays'
SCRIPT_EXTERNAL = re.compile(r'https?:|\bfetch\s*\(|XMLHttpRequest|\bimport\s*\(|importScripts|WebSocket|sendBeacon')

_SRC = Path(__file__).parent / 'pen'
PEN_CSS = (_SRC / 'pen.css').read_text(encoding='utf-8')
PEN_HTML = (_SRC / 'pen.html').read_text(encoding='utf-8').strip()
PEN_JS = (_SRC / 'pen.js').read_text(encoding='utf-8').strip()


def markup() -> str:
    """The static fragment placed before </body>; the data block stays empty so rendering is reproducible."""
    return f'{PEN_HTML}<script type="application/json" id="{DATA_ID}">{EMPTY_DATA}</script><script id="{SCRIPT_ID}">{PEN_JS}</script>'


def data_problem(text: str) -> str | None:
    """Return DATA_PROBLEM unless text is a JSON object whose "marks" and "notes" are arrays."""
    try:
        data = json.loads(text)
    except ValueError:
        return DATA_PROBLEM
    ok = isinstance(data, dict) and isinstance(data.get('marks'), list) and isinstance(data.get('notes'), list)
    return None if ok else DATA_PROBLEM


def inject(doc: str) -> str:
    """Return doc with the pen's CSS before </head> and its markup before the last </body>; the doc's own scripts are untouched."""
    if f'id="{SCRIPT_ID}"' in doc or f'id="{DATA_ID}"' in doc:
        raise ValueError('pen is already injected')
    head = re.search(r'</head\s*>', doc, re.I)
    bodies = list(re.finditer(r'</body\s*>', doc, re.I))
    if not head or not bodies or bodies[-1].start() < head.start():
        raise ValueError('doc needs </head> before </body>')
    body_end = bodies[-1].start()
    return doc[:head.start()] + f'<style>{PEN_CSS}</style>' + doc[head.start():body_end] + markup() + doc[body_end:]
