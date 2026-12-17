(function () {
  'use strict';
  const SKIP = 'svg,nav,style,script,noscript,title,.filters,#pen-root,[data-pen-skip]';
  const RECENT_KEY = 'pen:recent';
  const TIP_GAP = 14;
  const DEFAULT_RECENT = ['#ffe066', '#8ce99a', '#74c0fc', '#faa2c1', '#ffa94d'];
  const MAX_RECENT = 5;
  const MSG_MS = 3000;
  const HEX = /^#[0-9a-f]{6}$/;
  const DATA_BLOCK = new RegExp('(<scr' + 'ipt type="application/json" id="pen-data">)[\\s\\S]*?(</scr' + 'ipt>)');

  const $ = (id) => document.getElementById(id);

  function textNodes(doc) {
    const out = [];
    const walker = doc.createTreeWalker(doc.body, NodeFilter.SHOW_TEXT, {
      acceptNode: (n) => (n.nodeValue.trim() && !(n.parentElement && n.parentElement.closest(SKIP))
        ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT)
    });
    while (walker.nextNode()) out.push(walker.currentNode);
    return out;
  }

  function pageHash(list) {
    const str = list.map((n) => n.nodeValue).join('\n');
    let h1 = 0xdeadbeef, h2 = 0x41c6ce57;
    for (let i = 0; i < str.length; i++) {
      const ch = str.charCodeAt(i);
      h1 = Math.imul(h1 ^ ch, 2654435761);
      h2 = Math.imul(h2 ^ ch, 1597334677);
    }
    h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
    h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
    return (4294967296 * (2097151 & h2) + (h1 >>> 0)).toString(16);
  }

  // A mark is [text node index, start offset, end offset, '#rrggbb'].
  function subtract(list, n, s, e) {
    const out = [];
    for (const m of list) {
      if (m[0] !== n || m[2] <= s || m[1] >= e) { out.push(m); continue; }
      if (m[1] < s) out.push([n, m[1], s, m[3]]);
      if (m[2] > e) out.push([n, e, m[2], m[3]]);
    }
    return out;
  }

  function sanitize(raw, list) {
    if (!Array.isArray(raw)) return [];
    return raw.filter((m) => Array.isArray(m) && m.length === 4 && Number.isInteger(m[0]) && Number.isInteger(m[1])
      && Number.isInteger(m[2]) && HEX.test(m[3]) && m[0] >= 0 && m[0] < list.length && m[1] >= 0
      && m[1] < m[2] && m[2] <= list[m[0]].nodeValue.length);
  }

  // A note is one underline: {segs: [[text node index, start, end], ...], texts: [...]}; the segments may sit in several text nodes, texts keep insertion order.
  function validSeg(a, list) {
    return Array.isArray(a) && a.length === 3 && Number.isInteger(a[0]) && Number.isInteger(a[1]) && Number.isInteger(a[2])
      && a[0] >= 0 && a[0] < list.length && a[1] >= 0 && a[1] < a[2] && a[2] <= list[a[0]].nodeValue.length;
  }

  // Also accepts the earlier flat form [node, start, end, text], one underline per entry.
  function sanitizeNotes(raw, list) {
    if (!Array.isArray(raw)) return [];
    const out = [];
    for (const m of raw) {
      if (Array.isArray(m) && m.length === 4 && validSeg(m.slice(0, 3), list) && typeof m[3] === 'string' && m[3] !== '') {
        out.push({ segs: [m.slice(0, 3)], texts: [m[3]] });
      } else if (m && Array.isArray(m.segs) && m.segs.length && m.segs.every((a) => validSeg(a, list))
        && Array.isArray(m.texts) && m.texts.length && m.texts.every((t) => typeof t === 'string' && t !== '')) {
        out.push({ segs: m.segs.map((a) => a.slice()), texts: m.texts.slice() });
      }
    }
    return out;
  }

  function segsOverlap(a, b) { return a[0] === b[0] && a[1] < b[2] && a[2] > b[1]; }

  function touches(note, targets) { return note.segs.some((a) => targets.some((b) => segsOverlap(a, b))); }

  function coalesce(segs) {
    const sorted = segs.map((a) => a.slice()).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    const out = [];
    for (const a of sorted) {
      const last = out[out.length - 1];
      if (last && last[0] === a[0] && a[1] <= last[2]) last[2] = Math.max(last[2], a[2]);
      else out.push(a);
    }
    return out;
  }

  // Adds a text over segs; every underline it intersects (touching is not intersecting) joins into one, whose segments and texts are the unions.
  function addNote(list, segs, text) {
    let cover = segs;
    const taken = new Set();
    for (let grew = true; grew;) {
      grew = false;
      list.forEach((note, i) => {
        if (!taken.has(i) && touches(note, cover)) {
          taken.add(i);
          cover = cover.concat(note.segs);
          grew = true;
        }
      });
    }
    const texts = [];
    list.forEach((note, i) => { if (taken.has(i)) for (const t of note.texts) if (!texts.includes(t)) texts.push(t); });
    if (!texts.includes(text)) texts.push(text);
    const joined = { segs: coalesce(cover), texts };
    const first = list.findIndex((note, i) => taken.has(i));
    const out = [];
    list.forEach((note, i) => {
      if (!taken.has(i)) out.push(note);
      else if (i === first) out.push(joined);
    });
    if (first === -1) out.push(joined);
    return out;
  }

  function mergeNotes(raw, nodeList) {
    let acc = [];
    for (const note of sanitizeNotes(raw, nodeList)) for (const t of note.texts) acc = addNote(acc, note.segs, t);
    return acc;
  }

  function replaceDataBlock(text, list, noteList) {
    if (!DATA_BLOCK.test(text)) throw new Error('文件中没有 pen-data 块');
    const json = JSON.stringify({ marks: list, notes: noteList }).replace(/</g, '\\u003c');
    return text.replace(DATA_BLOCK, (all, open, close) => open + json + close);
  }

  const supported = !!(window.CSS && CSS.highlights && window.Highlight);
  const root = $('pen-root');
  const fab = $('pen-fab');
  const palette = $('pen-palette');
  const handle = $('pen-handle');
  const menu = $('pen-menu');
  const msg = $('pen-msg');
  const notePanel = $('pen-note-panel');
  const noteText = $('pen-note-text');
  const noteAll = $('pen-note-all');
  const noteTip = $('pen-note-tip');
  const delPanel = $('pen-del-panel');
  const delList = $('pen-del-list');
  const delAll = $('pen-del-all');
  const eyeAvailable = 'EyeDropper' in window;

  let msgTimer = 0;
  function fail(text) {
    msg.textContent = text;
    msg.hidden = false;
    clearTimeout(msgTimer);
    msgTimer = setTimeout(() => { msg.hidden = true; }, MSG_MS);
  }

  if (!supported) {
    fab.hidden = true;
    fail('此浏览器不支持画笔');
    return;
  }

  const nodes = textNodes(document);
  const hash = pageHash(nodes);
  const key = 'pen:v1:' + hash;
  const notesKey = 'pen:notes:v1:' + hash;
  const sheet = (() => { const st = document.createElement('style'); document.head.appendChild(st); return st.sheet; })();
  const ruled = new Set();
  let live = new Set();
  let marks = [];
  let notes = [];
  let noteRanges = [];
  let noteRange = null;
  let delRange = null;
  let delChoices = [];
  const baseTips = Array.from(document.querySelectorAll('abbr.tip[data-note]')).map((a) => {
    const r = new Range();
    r.selectNodeContents(a);
    return { range: r, text: a.dataset.note };
  });
  let tipKey = '';
  let recents = [];
  let current = '';
  let tool = 'off';
  let saved = null;
  let menuRange = null;
  let fileHandle = null;

  // The data block is {marks, notes}; a bare array is a legacy block that holds marks only.
  function blockData() {
    let data = null;
    try { data = JSON.parse($('pen-data').textContent); } catch (e) { data = null; }
    if (Array.isArray(data)) return { marks: data, notes: [] };
    return data && typeof data === 'object' ? data : { marks: [], notes: [] };
  }

  function loadStored(storageKey, fallback, clean) {
    let raw = null;
    try { raw = localStorage.getItem(storageKey); } catch (e) { raw = null; }
    try { return clean(raw === null ? fallback : JSON.parse(raw), nodes); } catch (e) { return []; }
  }

  function loadRecents() {
    let list = [];
    try { list = JSON.parse(localStorage.getItem(RECENT_KEY)) || []; } catch (e) { list = []; }
    list = Array.isArray(list) ? list.filter((c) => HEX.test(c)) : [];
    for (const c of DEFAULT_RECENT) if (list.length < MAX_RECENT && !list.includes(c)) list.push(c);
    return list.slice(0, MAX_RECENT);
  }

  function touchRecent(color) {
    recents = [color].concat(recents.filter((c) => c !== color)).slice(0, MAX_RECENT);
    try { localStorage.setItem(RECENT_KEY, JSON.stringify(recents)); } catch (e) { /* storage is best effort */ }
  }

  function paint() {
    const groups = new Map();
    for (const m of marks) {
      const r = new Range();
      r.setStart(nodes[m[0]], m[1]);
      r.setEnd(nodes[m[0]], m[2]);
      if (!groups.has(m[3])) groups.set(m[3], []);
      groups.get(m[3]).push(r);
    }
    const seen = new Set();
    groups.forEach((ranges, color) => {
      const name = 'pen-' + color.slice(1);
      if (!ruled.has(color)) {
        sheet.insertRule('::highlight(' + name + '){background-color:' + color + '}', sheet.cssRules.length);
        ruled.add(color);
      }
      CSS.highlights.set(name, new Highlight(...ranges));
      seen.add(name);
    });
    live.forEach((name) => { if (!seen.has(name)) CSS.highlights.delete(name); });
    live = seen;
  }

  function commit() {
    marks.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    paint();
    try { localStorage.setItem(key, JSON.stringify(marks)); } catch (e) { /* storage is best effort */ }
  }

  function commitNotes() {
    noteRanges = notes.map((note) => note.segs.map((a) => {
      const r = new Range();
      r.setStart(nodes[a[0]], a[1]);
      r.setEnd(nodes[a[0]], a[2]);
      return r;
    }));
    const flat = noteRanges.flat();
    if (flat.length) CSS.highlights.set('pen-note', new Highlight(...flat));
    else CSS.highlights.delete('pen-note');
    hideTip();
    try { localStorage.setItem(notesKey, JSON.stringify(notes)); } catch (e) { /* storage is best effort */ }
  }

  function hideTip() {
    noteTip.hidden = true;
    tipKey = '';
  }

  // Half-open rect test: two notes that meet at an edge never both cover the same pixel.
  function covers(range, x, y) {
    return Array.from(range.getClientRects()).some((r) => x >= r.left && x < r.right && y >= r.top && y < r.bottom);
  }

  function showTip(e) {
    if ((!notes.length && !baseTips.length) || root.contains(e.target)) { hideTip(); return; }
    const texts = baseTips.filter((t) => covers(t.range, e.clientX, e.clientY)).map((t) => t.text);
    noteRanges.forEach((ranges, i) => {
      if (ranges.some((r) => covers(r, e.clientX, e.clientY))) texts.push(...notes[i].texts);
    });
    if (!texts.length) { hideTip(); return; }
    const hitKey = JSON.stringify(texts);
    if (hitKey !== tipKey) {
      tipKey = hitKey;
      noteTip.textContent = '';
      if (texts.length === 1) {
        noteTip.textContent = texts[0];
      } else {
        const ol = document.createElement('ol');
        for (const text of texts) {
          const li = document.createElement('li');
          li.textContent = text;
          ol.appendChild(li);
        }
        noteTip.appendChild(ol);
      }
    }
    noteTip.hidden = false;
    noteTip.style.left = Math.max(0, Math.min(e.clientX + TIP_GAP, window.innerWidth - noteTip.offsetWidth - 8)) + 'px';
    noteTip.style.top = Math.max(0, Math.min(e.clientY + TIP_GAP, window.innerHeight - noteTip.offsetHeight - 8)) + 'px';
  }

  function segments(range) {
    const out = [];
    nodes.forEach((node, n) => {
      if (!range.intersectsNode(node)) return;
      const s = node === range.startContainer ? range.startOffset : 0;
      const e = node === range.endContainer ? range.endOffset : node.nodeValue.length;
      if (s < e) out.push([n, s, e]);
    });
    return out;
  }

  function applyRange(range, color) {
    let next = marks;
    for (const seg of segments(range)) {
      next = subtract(next, seg[0], seg[1], seg[2]);
      if (color) next.push([seg[0], seg[1], seg[2], color]);
    }
    marks = next;
    if (color) { touchRecent(color); renderSwatches(); }
    commit();
  }

  function liveRange() {
    const sel = window.getSelection();
    if (!sel.rangeCount || sel.isCollapsed) return null;
    return sel.getRangeAt(0).cloneRange();
  }

  function clearSelection() { window.getSelection().removeAllRanges(); }

  function inside(range, x, y) {
    return Array.from(range.getClientRects()).some((r) => x >= r.left - 2 && x <= r.right + 2 && y >= r.top - 2 && y <= r.bottom + 2);
  }

  function swatchRow(container, onPick) {
    container.textContent = '';
    for (const c of recents) {
      const b = document.createElement('button');
      b.type = 'button';
      b.style.background = c;
      b.title = c;
      if (c === current && tool === 'pen') b.className = 'cur';
      b.addEventListener('click', () => onPick(c));
      container.appendChild(b);
    }
  }

  function renderSwatches() {
    swatchRow($('pen-swatches'), (c) => { current = c; tool = 'pen'; renderSwatches(); });
    swatchRow($('pen-menu-swatches'), (c) => { applyRange(menuRange, c); closeMenu(); });
    $('pen-erase').classList.toggle('on', tool === 'erase');
    $('pen-color').value = current;
  }

  function pickColor(color) {
    current = color;
    tool = 'pen';
    touchRecent(color);
    renderSwatches();
  }

  function eyedrop(onColor) {
    new EyeDropper().open().then((r) => onColor(r.sRGBHex.toLowerCase())).catch(() => {});
  }

  function place(el, x, y) {
    el.hidden = false;
    el.style.left = Math.max(0, Math.min(x, window.innerWidth - el.offsetWidth - 8)) + 'px';
    el.style.top = Math.max(0, Math.min(y, window.innerHeight - el.offsetHeight - 8)) + 'px';
  }

  function openMenu(x, y) {
    renderSwatches();
    place(menu, x, y);
  }

  function closeMenu() { menu.hidden = true; menuRange = null; }

  function closeNotePanel() { notePanel.hidden = true; noteRange = null; }

  // Every exact, case-sensitive occurrence of the selected text inside single text nodes; null (after a message) when the selection cannot serve as a pattern.
  function matchTargets(segs) {
    if (segs.length !== 1) { fail('批量操作的选区需在同一个文本节点内'); return null; }
    const pattern = nodes[segs[0][0]].nodeValue.slice(segs[0][1], segs[0][2]);
    if (!pattern.trim()) { fail('批量操作的选区不能只有空白'); return null; }
    const targets = [];
    nodes.forEach((node, n) => {
      for (let at = node.nodeValue.indexOf(pattern); at !== -1; at = node.nodeValue.indexOf(pattern, at + pattern.length)) {
        targets.push([n, at, at + pattern.length]);
      }
    });
    return targets;
  }

  function submitNote() {
    const text = noteText.value.trim();
    if (!text) { fail('注释内容不能为空'); return; }
    const segs = segments(noteRange);
    const targets = noteAll.checked ? matchTargets(segs) : segs;
    if (!targets) return;
    if (!targets.length) { fail('选区内没有可注释的文字'); return; }
    if (noteAll.checked) for (const t of targets) notes = addNote(notes, [t], text);
    else notes = addNote(notes, targets, text);
    commitNotes();
    closeNotePanel();
  }

  function closeDelPanel() { delPanel.hidden = true; delRange = null; delChoices = []; }

  // Lists each distinct note text under the selection once; deletion compares texts only, never list positions.
  function openDelPanel(range, x, y) {
    const segs = segments(range);
    const texts = [];
    for (const note of notes) if (touches(note, segs)) for (const t of note.texts) if (!texts.includes(t)) texts.push(t);
    if (!texts.length) { fail('选区内没有可清除的注释'); return; }
    delRange = range;
    delAll.checked = false;
    delList.textContent = '';
    delChoices = texts.map((text) => {
      const label = document.createElement('label');
      label.className = 'pen-check';
      const box = document.createElement('input');
      box.type = 'checkbox';
      box.checked = texts.length === 1;
      label.appendChild(box);
      label.appendChild(document.createTextNode(' ' + text));
      delList.appendChild(label);
      return { box, text };
    });
    place(delPanel, x, y);
  }

  function submitDelete() {
    const chosen = delChoices.filter((c) => c.box.checked).map((c) => c.text);
    if (!chosen.length) { fail('请勾选要删除的注释'); return; }
    const segs = segments(delRange);
    const targets = delAll.checked ? matchTargets(segs) : segs;
    if (!targets) return;
    notes = notes
      .map((note) => (touches(note, targets) ? { segs: note.segs, texts: note.texts.filter((t) => !chosen.includes(t)) } : note))
      .filter((note) => note.texts.length);
    commitNotes();
    closeDelPanel();
  }

  async function save() {
    try {
      if (!window.showSaveFilePicker) throw new Error('此浏览器不支持覆盖保存');
      if (!fileHandle) {
        fileHandle = await window.showSaveFilePicker({
          suggestedName: decodeURIComponent(location.pathname.split('/').pop() || 'report.html'),
          types: [{ description: 'HTML', accept: { 'text/html': ['.html', '.htm'] } }]
        });
      }
      const opts = { mode: 'readwrite' };
      if (await fileHandle.queryPermission(opts) !== 'granted' && await fileHandle.requestPermission(opts) !== 'granted') {
        throw new Error('没有写入该文件的权限');
      }
      const file = await fileHandle.getFile();
      const text = await file.text();
      if (pageHash(textNodes(new DOMParser().parseFromString(text, 'text/html'))) !== hash) {
        const empty = file.size === 0;
        const bad = fileHandle;
        fileHandle = null;
        if (empty) { try { await bad.remove(); } catch (e) { /* a leftover empty file is reported below */ } }
        throw new Error('所选文件不是当前页面');
      }
      const out = replaceDataBlock(text, marks, notes);
      const writable = await fileHandle.createWritable();
      await writable.write(out);
      await writable.close();
    } catch (e) {
      fail(e && e.name === 'AbortError' ? '已取消保存' : '保存失败：' + (e && e.message ? e.message : e));
    }
  }

  const block = blockData();
  marks = loadStored(key, block.marks, sanitize);
  notes = loadStored(notesKey, block.notes, mergeNotes);
  recents = loadRecents();
  current = recents[0];
  paint();
  commitNotes();
  renderSwatches();
  if (!eyeAvailable) { $('pen-eye').hidden = true; $('pen-menu-eye').hidden = true; }

  root.addEventListener('mousedown', (e) => {
    if (!(e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement)) e.preventDefault();
  });

  fab.addEventListener('click', () => {
    const open = palette.hidden;
    palette.hidden = !open;
    fab.classList.toggle('on', open);
    tool = open ? 'pen' : 'off';
    renderSwatches();
  });
  $('pen-color').addEventListener('change', (e) => pickColor(e.target.value.toLowerCase()));
  $('pen-eye').addEventListener('click', () => eyedrop(pickColor));
  $('pen-erase').addEventListener('click', () => { tool = tool === 'erase' ? 'pen' : 'erase'; renderSwatches(); });
  $('pen-clear').addEventListener('click', () => { marks = []; commit(); });

  $('pen-menu-color').addEventListener('change', (e) => { applyRange(menuRange, e.target.value.toLowerCase()); closeMenu(); });
  $('pen-menu-eye').addEventListener('click', () => eyedrop((c) => { applyRange(menuRange, c); closeMenu(); }));
  $('pen-menu-erase').addEventListener('click', () => { applyRange(menuRange, null); closeMenu(); });
  $('pen-menu-note').addEventListener('click', () => {
    const box = menu.getBoundingClientRect();
    noteRange = menuRange;
    closeMenu();
    noteText.value = '';
    noteAll.checked = false;
    place(notePanel, box.left, box.top);
    noteText.focus();
  });
  $('pen-menu-unnote').addEventListener('click', () => {
    const box = menu.getBoundingClientRect();
    const range = menuRange;
    closeMenu();
    openDelPanel(range, box.left, box.top);
  });
  $('pen-del-ok').addEventListener('click', submitDelete);
  $('pen-del-cancel').addEventListener('click', closeDelPanel);
  $('pen-note-ok').addEventListener('click', submitNote);
  $('pen-note-cancel').addEventListener('click', closeNotePanel);
  noteText.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && e.ctrlKey) { e.preventDefault(); submitNote(); }
  });
  $('pen-menu-copy').addEventListener('click', () => {
    const range = menuRange;
    const text = range.toString();
    closeMenu();
    const viaSelection = () => {
      const sel = window.getSelection();
      sel.removeAllRanges();
      sel.addRange(range);
      document.execCommand('copy');
    };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).catch(viaSelection);
    else viaSelection();
  });

  document.addEventListener('selectionchange', () => {
    const r = liveRange();
    if (r && !root.contains(r.commonAncestorContainer)) saved = r;
  });
  document.addEventListener('mousedown', (e) => {
    if (e.button === 0 && !root.contains(e.target)) saved = null;
    if (!menu.hidden && !menu.contains(e.target)) closeMenu();
    if (!notePanel.hidden && !notePanel.contains(e.target)) closeNotePanel();
    if (!delPanel.hidden && !delPanel.contains(e.target)) closeDelPanel();
  });
  let hoverFrame = 0;
  let hoverEvent = null;
  document.addEventListener('mousemove', (e) => {
    hoverEvent = e;
    if (hoverFrame) return;
    hoverFrame = requestAnimationFrame(() => { hoverFrame = 0; showTip(hoverEvent); });
  });
  document.documentElement.addEventListener('mouseleave', hideTip);
  document.addEventListener('mouseup', (e) => {
    if (tool === 'off' || e.button !== 0 || root.contains(e.target)) return;
    const r = liveRange();
    if (!r) return;
    applyRange(r, tool === 'erase' ? null : current);
    clearSelection();
  });
  document.addEventListener('contextmenu', (e) => {
    if (e.shiftKey || root.contains(e.target)) return;
    const r = liveRange() || saved;
    if (!r || !inside(r, e.clientX, e.clientY)) return;
    e.preventDefault();
    menuRange = r;
    openMenu(e.clientX, e.clientY);
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && !menu.hidden) closeMenu();
    if (e.key === 'Escape' && !notePanel.hidden) closeNotePanel();
    if (e.key === 'Escape' && !delPanel.hidden) closeDelPanel();
    if (e.code === 'KeyS' && e.ctrlKey && !e.altKey && !e.shiftKey && !e.metaKey) {
      e.preventDefault();
      save();
    }
  });
  window.addEventListener('scroll', () => { if (!menu.hidden) closeMenu(); hideTip(); }, true);
  window.addEventListener('resize', () => { closeMenu(); closeNotePanel(); closeDelPanel(); });

  let drag = null;
  handle.addEventListener('pointerdown', (e) => {
    if (e.button !== 0) return;
    const r = palette.getBoundingClientRect();
    drag = { dx: e.clientX - r.left, dy: e.clientY - r.top };
    palette.style.right = 'auto';
    palette.style.bottom = 'auto';
    palette.style.left = r.left + 'px';
    palette.style.top = r.top + 'px';
    handle.setPointerCapture(e.pointerId);
  });
  handle.addEventListener('pointermove', (e) => {
    if (!drag) return;
    const left = Math.max(0, Math.min(e.clientX - drag.dx, window.innerWidth - palette.offsetWidth));
    const top = Math.max(0, Math.min(e.clientY - drag.dy, window.innerHeight - palette.offsetHeight));
    palette.style.left = left + 'px';
    palette.style.top = top + 'px';
  });
  const endDrag = () => { drag = null; };
  handle.addEventListener('pointerup', endDrag);
  handle.addEventListener('pointercancel', endDrag);
})();
