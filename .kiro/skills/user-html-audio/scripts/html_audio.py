"""Spoken audio for self-contained HTML: every element marked data-say gets a play control with the mp3 embedded as base64.

Two steps. synthesize() turns the marked texts into mp3 files in a cache directory with the edge-tts command line
(network needed); inject() is a pure transform that embeds the cached mp3 files, so it can be repeated and tested.
The sources of the control's CSS and script live in audio/ (audio.css, audio.js) and are read once at import.
"""
import base64
import hashlib
import re
import subprocess
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from typing import NamedTuple

VOICES = {'female': 'en-US-AvaNeural', 'male': 'en-US-AndrewNeural'}
DEFAULT_VOICE = 'female'
RATES = (0.25, 0.5, 0.75, 1, 1.25)
SCRIPT_ID = 'html-audio-script'
SCRIPT_EXTERNAL = re.compile(r'https?:|\bfetch\s*\(|XMLHttpRequest|\bimport\s*\(|importScripts|WebSocket|sendBeacon')

_SRC = Path(__file__).parent / 'audio'
AUDIO_CSS = (_SRC / 'audio.css').read_text(encoding='utf-8').strip()
AUDIO_JS = (_SRC / 'audio.js').read_text(encoding='utf-8').strip()


class Item(NamedTuple):
    text: str
    voice: str


class _Span(NamedTuple):
    item: Item
    end: int


class _Finder(HTMLParser):
    """Locates elements with a data-say attribute: the spoken item and the offset right after the element's end tag."""

    def __init__(self, doc: str):
        super().__init__()
        self.doc = doc
        self.line_starts = [0] + [m.end() for m in re.finditer('\n', doc)]
        self.spans: list[_Span] = []
        self._open = None  # [tag, depth, say, voice, text parts]

    def _offset(self) -> int:
        line, col = self.getpos()
        return self.line_starts[line - 1] + col

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if self._open is not None:
            if 'data-say' in attrs:
                raise ValueError('data-say elements cannot be nested')
            if tag == self._open[0]:
                self._open[1] += 1
        elif 'data-say' in attrs:
            voice = attrs.get('data-voice') or DEFAULT_VOICE
            if voice not in VOICES:
                raise ValueError(f'data-voice must be one of {sorted(VOICES)}, got {voice!r}')
            self._open = [tag, 0, attrs['data-say'] or '', voice, []]

    def handle_data(self, data):
        if self._open is not None:
            self._open[4].append(data)

    def handle_endtag(self, tag):
        if self._open is None or tag != self._open[0]:
            return
        if self._open[1]:
            self._open[1] -= 1
            return
        _, _, say, voice, parts = self._open
        text = say or ' '.join(''.join(parts).split())
        if not text:
            raise ValueError('a data-say element has no text to speak')
        self.spans.append(_Span(Item(text, voice), self.doc.index('>', self._offset()) + 1))
        self._open = None


def _spans(doc: str) -> list[_Span]:
    finder = _Finder(doc)
    finder.feed(doc)
    finder.close()
    return finder.spans


def collect(doc: str) -> list[Item]:
    """The distinct texts to speak, in document order."""
    return list(dict.fromkeys(span.item for span in _spans(doc)))


def cache_path(item: Item, cache_dir) -> Path:
    key = hashlib.sha256(f'{VOICES[item.voice]}\n{item.text}'.encode()).hexdigest()[:24]
    return Path(cache_dir) / f'{key}.mp3'


def synthesize(items, cache_dir, run=subprocess.run) -> int:
    """Generate the missing mp3 files with edge-tts; return how many were generated."""
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    made = 0
    for item in items:
        target = cache_path(item, cache_dir)
        if target.exists():
            continue
        with tempfile.TemporaryDirectory(dir=cache_dir) as tmp:
            text_file, media_file = Path(tmp) / 'text.txt', Path(tmp) / 'out.mp3'
            text_file.write_text(item.text, encoding='utf-8')
            done = run(['uvx', 'edge-tts', '--voice', VOICES[item.voice], '--file', str(text_file),
                        '--write-media', str(media_file)], capture_output=True, text=True)
            if done.returncode != 0:
                raise RuntimeError(f'edge-tts failed for {item.text!r}: {done.stderr.strip()}')
            media_file.replace(target)
        made += 1
    return made


def _control(mp3: bytes) -> str:
    src = base64.b64encode(mp3).decode()
    return ('<span class="ha" data-pen-skip><button type="button" class="ha-play" title="播放">▶</button>'
            f'<audio preload="none" src="data:audio/mpeg;base64,{src}"></audio></span>')


def _panel() -> str:
    def row(label: str, attr: str, options, extra: str = '') -> str:
        buttons = ''.join(f'<button type="button" data-{attr}="{value}">{text}</button>' for value, text in options)
        return f'<div class="ha-row{extra}"><span class="ha-label">{label}</span>{buttons}</div>'

    rates = [(r, f'{r}×') for r in RATES]
    switch = ('<div class="ha-row"><span class="ha-label">模式</span><label class="ha-switch">'
              '<input type="checkbox" role="switch" id="ha-loop"><span class="ha-track"></span>循环</label></div>')
    pause = ('<div class="ha-row ha-loop-only"><span class="ha-label">停顿</span>'
             '<input id="ha-pause" type="range" min="0" max="10" step="0.5"><span id="ha-pause-val"></span></div>')
    return ('<div id="ha-root" data-pen-skip><button id="ha-fab" type="button" title="音频设置">♪</button>'
            '<div id="ha-panel" hidden><div id="ha-handle">音频设置（可拖动）</div><div class="ha-body">'
            + row('倍速', 'rate', rates)
            + switch
            + pause
            + row('提醒音', 'beep', [('none', '无'), ('tick', '滴'), ('double', '嘟嘟')], ' ha-loop-only')
            + '</div></div></div>')


def inject(doc: str, cache_dir) -> str:
    """Return doc with a play control after every data-say element, the CSS before </head> and the settings panel and script before the last </body>."""
    if f'id="{SCRIPT_ID}"' in doc:
        raise ValueError('audio is already injected')
    head = re.search(r'</head\s*>', doc, re.I)
    bodies = list(re.finditer(r'</body\s*>', doc, re.I))
    if not head or not bodies or bodies[-1].start() < head.start():
        raise ValueError('doc needs </head> before </body>')
    spans = _spans(doc)
    if not spans:
        raise ValueError('doc has no data-say element')
    for span in reversed(spans):
        path = cache_path(span.item, cache_dir)
        if not path.exists():
            raise FileNotFoundError(f'no cached audio for {span.item.text!r}; run synthesize first')
        doc = doc[:span.end] + _control(path.read_bytes()) + doc[span.end:]
    head = re.search(r'</head\s*>', doc, re.I)
    body_end = list(re.finditer(r'</body\s*>', doc, re.I))[-1].start()
    script = f'<script id="{SCRIPT_ID}">{AUDIO_JS}</script>'
    return doc[:head.start()] + f'<style>{AUDIO_CSS}</style>' + doc[head.start():body_end] + _panel() + script + doc[body_end:]
