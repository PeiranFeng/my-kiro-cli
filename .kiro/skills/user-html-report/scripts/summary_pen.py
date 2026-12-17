"""Highlighter ("pen") that Page.render() appends to every page: CSS, markup and one inline script, plus the empty
JSON block the script reads saved highlights and notes from. Standard library only; no external resource.

summary_page.check() accepts exactly these two script elements, identified by SCRIPT_ID and DATA_ID.
The sources live in pen/ (pen.css, pen.html, pen.js) and are read once at import.
"""
from pathlib import Path

SCRIPT_ID = 'pen-script'
DATA_ID = 'pen-data'
EMPTY_DATA = '{"marks":[],"notes":[]}'

_SRC = Path(__file__).parent / 'pen'
PEN_CSS = (_SRC / 'pen.css').read_text(encoding='utf-8')
PEN_HTML = (_SRC / 'pen.html').read_text(encoding='utf-8').strip()
PEN_JS = (_SRC / 'pen.js').read_text(encoding='utf-8').strip()


def markup() -> str:
    """The static fragment placed before </body>; the data block stays empty so rendering is reproducible."""
    return f'{PEN_HTML}<script type="application/json" id="{DATA_ID}">{EMPTY_DATA}</script><script id="{SCRIPT_ID}">{PEN_JS}</script>'
