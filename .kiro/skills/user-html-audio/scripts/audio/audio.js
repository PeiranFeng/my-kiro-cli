(function () {
  var RATES = [0.25, 0.5, 0.75, 1, 1.25];
  var MODES = ['once', 'loop'];
  var BEEPS = ['none', 'tick', 'double'];
  var KEY = 'html-audio-settings';

  var s = { rate: 1, mode: 'once', pause: 1.5, beep: 'tick' };
  var saved = JSON.parse(localStorage.getItem(KEY) || '{}');
  if (RATES.indexOf(saved.rate) >= 0) s.rate = saved.rate;
  if (MODES.indexOf(saved.mode) >= 0) s.mode = saved.mode;
  if (BEEPS.indexOf(saved.beep) >= 0) s.beep = saved.beep;
  if (saved.pause >= 0 && saved.pause <= 10) s.pause = saved.pause;

  var panel = document.getElementById('ha-panel');
  var fab = document.getElementById('ha-fab');
  var handle = document.getElementById('ha-handle');
  var loopSwitch = document.getElementById('ha-loop');
  var pauseInput = document.getElementById('ha-pause');
  var pauseVal = document.getElementById('ha-pause-val');
  var boxes = Array.prototype.map.call(document.querySelectorAll('.ha'), function (el) {
    return { audio: el.querySelector('audio'), play: el.querySelector('.ha-play'), timer: null };
  });

  var ctx = null;
  function tone(at, freq, len, gain) {
    var osc = ctx.createOscillator();
    var amp = ctx.createGain();
    osc.type = 'sine';
    osc.frequency.value = freq;
    amp.gain.setValueAtTime(0.0001, at);
    amp.gain.linearRampToValueAtTime(gain, at + 0.01);
    amp.gain.exponentialRampToValueAtTime(0.0001, at + len);
    osc.connect(amp);
    amp.connect(ctx.destination);
    osc.start(at);
    osc.stop(at + len + 0.02);
  }
  function beep(kind) {
    if (kind === 'none') return 0;
    var t = ctx.currentTime;
    if (kind === 'tick') { tone(t, 1200, 0.12, 0.12); return 160; }
    tone(t, 700, 0.12, 0.16);
    tone(t + 0.2, 700, 0.12, 0.16);
    return 360;
  }
  function wakeAudioContext() {
    ctx = ctx || new AudioContext();
    ctx.resume();
  }

  function save() { localStorage.setItem(KEY, JSON.stringify(s)); }
  function mark(attr, value) {
    panel.querySelectorAll('[data-' + attr + ']').forEach(function (b) {
      b.classList.toggle('on', b.dataset[attr] === String(value));
    });
  }
  function showSettings() {
    mark('rate', s.rate);
    loopSwitch.checked = s.mode === 'loop';
    mark('beep', s.beep);
    panel.dataset.mode = s.mode;
    pauseInput.value = s.pause;
    pauseVal.textContent = s.pause + ' 秒';
    boxes.forEach(function (b) { b.audio.playbackRate = s.rate; });
  }

  function setActive(box, on) {
    box.play.textContent = on ? '⏸' : '▶';
    box.play.classList.toggle('on', on);
  }
  function stop(box) {
    clearTimeout(box.timer);
    box.timer = null;
    box.audio.pause();
    setActive(box, false);
  }
  function start(box) {
    box.timer = null;
    box.audio.currentTime = 0;
    box.audio.playbackRate = s.rate;
    box.audio.play();
  }
  function repeat(box) {
    box.timer = setTimeout(function () {
      var wait = beep(s.beep);
      box.timer = setTimeout(function () { start(box); }, wait);
    }, s.pause * 1000);
  }

  boxes.forEach(function (box) {
    box.play.addEventListener('click', function () {
      if (!box.audio.paused || box.timer) { stop(box); return; }
      boxes.forEach(stop);
      wakeAudioContext();
      start(box);
    });
    box.audio.addEventListener('play', function () { setActive(box, true); });
    box.audio.addEventListener('ended', function () {
      if (s.mode === 'loop') repeat(box); else setActive(box, false);
    });
  });

  panel.querySelectorAll('[data-rate]').forEach(function (b) {
    b.addEventListener('click', function () { s.rate = parseFloat(b.dataset.rate); save(); showSettings(); });
  });
  loopSwitch.addEventListener('change', function () { s.mode = loopSwitch.checked ? 'loop' : 'once'; save(); showSettings(); });
  panel.querySelectorAll('[data-beep]').forEach(function (b) {
    b.addEventListener('click', function () {
      s.beep = b.dataset.beep;
      save();
      showSettings();
      wakeAudioContext();
      beep(s.beep);
    });
  });
  pauseInput.addEventListener('input', function () { s.pause = parseFloat(pauseInput.value); save(); showSettings(); });

  fab.addEventListener('click', function () {
    panel.hidden = !panel.hidden;
    fab.classList.toggle('on', !panel.hidden);
  });

  var drag = null;
  handle.addEventListener('pointerdown', function (e) {
    if (e.button !== 0) return;
    var r = panel.getBoundingClientRect();
    drag = { dx: e.clientX - r.left, dy: e.clientY - r.top };
    panel.style.right = 'auto';
    panel.style.bottom = 'auto';
    panel.style.left = r.left + 'px';
    panel.style.top = r.top + 'px';
    handle.setPointerCapture(e.pointerId);
  });
  handle.addEventListener('pointermove', function (e) {
    if (!drag) return;
    panel.style.left = Math.max(0, Math.min(e.clientX - drag.dx, window.innerWidth - panel.offsetWidth)) + 'px';
    panel.style.top = Math.max(0, Math.min(e.clientY - drag.dy, window.innerHeight - panel.offsetHeight)) + 'px';
  });
  function endDrag() { drag = null; }
  handle.addEventListener('pointerup', endDrag);
  handle.addEventListener('pointercancel', endDrag);

  showSettings();
})();
