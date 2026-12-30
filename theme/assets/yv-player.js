/* The player of the recorded lessons (window.YV). It lives beside the app's pages, so it keeps playing while you move around.
   client_code/recordings.py talks to it; links come from the server (they run out, then the player asks for a new one).
     YV.setup(ask)        ask(id, seconds): Python fetches a link and calls YV.open
     YV.open(rec, at)     rec = the answer of recording_link; at = seconds, or null to go on where you were
     YV.toggle(id)        play or pause if id is in the player already (false: it isn't)
     YV.allow(yes)        no access any more: a paid lesson stops
     YV.paint()           mark the rows (data-yv) that play or were heard
   Place, speed and "heard" are kept in this browser only. */
(function () {
  'use strict';
  if (window.YV) return;
  const KEY = 'yv:progress', W = {
    en: { play: 'Play', pause: 'Pause', back: 'Back 15 seconds', on: 'Forward 30 seconds', next: 'Next recording', close: 'Close the player', speed: 'Speed', at: 'Place in the recording', bad: 'This recording stopped loading. Press play to try again.', wait: 'Loading' },
    fr: { play: 'Lire', pause: 'Pause', back: 'Reculer de 15 secondes', on: 'Avancer de 30 secondes', next: 'Enregistrement suivant', close: 'Fermer le lecteur', speed: 'Vitesse', at: "Position dans l'enregistrement", bad: 'La lecture a été interrompue. Appuyez sur Lire pour réessayer.', wait: 'Chargement' } };
  const SPEEDS = [0.8, 1, 1.2, 1.5, 1.8];
  let ask = null, a = null, box = null, cur = null, el = {}, lastTry = 0, saved = 0, broken = false;
  const mem = (() => { try { return Object.assign({ at: {}, heard: {}, rate: 1 }, JSON.parse(localStorage.getItem(KEY) || '{}')); } catch (e) { return { at: {}, heard: {}, rate: 1 }; } })();
  const keep = () => { try { localStorage.setItem(KEY, JSON.stringify(mem)); } catch (e) { /* private window: the place is not kept */ } };
  const clock = (s) => { s = Math.max(0, Math.floor(s || 0)); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); };
  const words = () => W[cur && cur.lang === 'fr' ? 'fr' : 'en'];
  const svg = (d) => '<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><path fill="currentColor" d="' + d + '"/></svg>';
  const PLAY = svg('M7 4.5v15l12.5-7.5z'), PAUSE = svg('M6 4.5h4.2v15H6zM13.8 4.5H18v15h-4.2z');

  function audio() {
    if (a) return a;
    a = new Audio(); a.preload = 'auto';
    for (const e of ['play', 'pause', 'waiting', 'playing']) a.addEventListener(e, draw);
    a.addEventListener('timeupdate', tick);
    a.addEventListener('loadedmetadata', () => { if (cur && cur.at) { a.currentTime = Math.min(cur.at, Math.max(0, a.duration - 1)); cur.at = 0; } a.playbackRate = mem.rate; tick(); });
    a.addEventListener('ended', () => { if (!cur) return; mem.heard[cur.id] = 1; delete mem.at[cur.id]; keep(); draw(); if (cur.next) ask(cur.next, 0); });
    a.addEventListener('error', () => {
      if (!cur || !a.getAttribute('src')) return;
      if (Date.now() - lastTry > 20000) { lastTry = Date.now(); ask(cur.id, spot()); }   // most likely the link ran out: one new one
      else fail();
    });
    return a;
  }
  // Phones only let a page start sound inside a tap, and the link arrives a moment later: wake the player in the tap itself.
  document.addEventListener('click', (e) => {
    if (a || !e.target.closest || !e.target.closest('[data-yv]')) return;
    const x = audio(); x.src = 'data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA='; const p = x.play(); if (p) p.catch(() => {});
  }, true);

  function build() {
    if (box) return;
    box = document.createElement('section'); box.className = 'ui yv-dock'; box.hidden = true; box.setAttribute('aria-label', 'Player');
    box.innerHTML = '<div class="yv-in"><div class="yv-name"><b></b><span></span></div><div class="yv-keys">'
      + '<button type="button" data-k="back">15</button><button type="button" data-k="play" class="yv-main"></button><button type="button" data-k="on">30</button>'
      + '<button type="button" data-k="next">' + svg('M5 4.5v15L15.5 12zM16.5 4.5H19v15h-2.5z') + '</button></div>'
      + '<div class="yv-line"><span class="yv-now">0:00</span><input type="range" min="0" step="1" value="0"><span class="yv-end">0:00</span></div>'
      + '<select></select><button type="button" data-k="close" class="yv-x">' + svg('M6.4 5 12 10.6 17.6 5 19 6.4 13.4 12l5.6 5.6-1.4 1.4-5.6-5.6L6.4 19 5 17.6l5.6-5.6L5 6.4z') + '</button><p class="yv-msg" role="status"></p></div>';
    document.body.appendChild(box);
    const q = (s) => box.querySelector(s);
    el = { title: q('.yv-name b'), group: q('.yv-name span'), play: q('[data-k=play]'), back: q('[data-k=back]'), on: q('[data-k=on]'), next: q('[data-k=next]'), close: q('[data-k=close]'), bar: q('input'), now: q('.yv-now'), end: q('.yv-end'), rate: q('select'), msg: q('.yv-msg') };
    for (const s of SPEEDS) el.rate.add(new Option(s + '×', s));
    if (!SPEEDS.includes(mem.rate)) mem.rate = 1;
    el.rate.value = mem.rate;
    el.play.onclick = () => (a.paused ? start() : a.pause());
    el.back.onclick = () => jump(-15); el.on.onclick = () => jump(30);
    el.next.onclick = () => cur && cur.next && ask(cur.next, null);
    el.close.onclick = close;
    el.bar.oninput = () => { a.currentTime = +el.bar.value; tick(); };
    el.rate.onchange = () => { mem.rate = +el.rate.value; a.playbackRate = mem.rate; keep(); };
    window.addEventListener('resize', place);
    window.addEventListener('hashchange', () => setTimeout(place, 400));
  }
  const spot = () => (a && a.currentTime) || (cur && cur.at) || 0;
  function jump(n) { if (a.duration) { a.currentTime = Math.min(a.duration - 0.5, Math.max(0, a.currentTime + n)); tick(); } }
  function start() {
    if (broken) { broken = false; lastTry = Date.now(); ask(cur.id, spot()); return; }
    const p = a.play(); if (p) p.catch(draw);   // the browser wants another tap: the button shows "Play"
  }
  function fail() { broken = true; if (el.msg) el.msg.textContent = words().bad; draw(); }
  function close() {
    remember(); cur = null; broken = false; a.pause(); a.removeAttribute('src'); a.load();
    box.hidden = true; document.documentElement.classList.remove('yv-open'); paint();
  }
  function remember() { if (cur && a.duration && a.currentTime > 5) { if (a.currentTime < a.duration - 5) mem.at[cur.id] = Math.floor(a.currentTime); keep(); } }
  function tick() {
    if (!cur || !box) return;
    const d = (isFinite(a.duration) && a.duration) || cur.secs || 0, t = a.currentTime;
    el.bar.max = Math.floor(d); if (document.activeElement !== el.bar || a.paused === false) el.bar.value = Math.floor(t);
    el.bar.style.setProperty('--yv', (d ? (100 * t) / d : 0) + '%');
    el.now.textContent = clock(t); el.end.textContent = clock(d); el.bar.setAttribute('aria-valuetext', clock(t) + ' / ' + clock(d));
    if (Date.now() - saved > 5000) { saved = Date.now(); remember(); }
  }
  function draw() {
    if (!box || !cur) { paint(); return; }
    const w = words(), on = !a.paused && !a.ended;
    el.play.innerHTML = on ? PAUSE : PLAY; el.play.setAttribute('aria-label', on ? w.pause : w.play);
    if (!broken) el.msg.textContent = on && a.readyState < 3 ? w.wait : '';
    if ('mediaSession' in navigator) navigator.mediaSession.playbackState = on ? 'playing' : 'paused';
    paint();
  }
  function place() {   // above the phone's tab bar, if there is one
    if (!box) return;
    const bar = document.querySelector('.ui-tabbar'), h = bar && getComputedStyle(bar).display !== 'none' ? bar.offsetHeight : 0;
    box.style.bottom = h + 'px'; document.documentElement.style.setProperty('--yv-room', box.offsetHeight + 'px');
  }
  function paint() {
    const on = a && cur && !a.paused && !a.ended;
    for (const r of document.querySelectorAll('[data-yv]')) {
      const id = r.getAttribute('data-yv'), me = !!cur && cur.id === id;
      r.classList.toggle('yv-on', me); r.classList.toggle('yv-playing', me && !!on); r.classList.toggle('yv-done', !!mem.heard[id]);
      if (me) r.setAttribute('aria-current', 'true'); else r.removeAttribute('aria-current');
    }
  }
  function open(rec, at) {
    audio(); build(); remember();
    cur = { id: rec.id, title: rec.title, group: rec.group, lang: rec.lang, secs: rec.secs, free: !!rec.free, next: rec.next || null, prev: rec.prev || null, at: at === null || at === undefined ? mem.at[rec.id] || 0 : at };
    broken = false; const w = words();
    el.title.textContent = cur.title; el.group.textContent = cur.group; el.title.lang = cur.lang; el.next.disabled = !cur.next;
    for (const [k, n] of [['back', el.back], ['on', el.on], ['next', el.next], ['close', el.close], ['at', el.bar], ['speed', el.rate]]) n.setAttribute('aria-label', w[k]);
    box.hidden = false; document.documentElement.classList.add('yv-open'); place();
    a.src = rec.url; a.playbackRate = mem.rate; start(); tick(); draw();
    if ('mediaSession' in navigator && window.MediaMetadata) {
      const m = navigator.mediaSession; m.metadata = new MediaMetadata({ title: cur.title, artist: cur.group, album: document.title.split('·').pop().trim() });
      const set = (k, f) => { try { m.setActionHandler(k, f); } catch (e) { /* this browser has no such button */ } };
      set('play', start); set('pause', () => a.pause()); set('seekbackward', () => jump(-15)); set('seekforward', () => jump(30));
      set('nexttrack', cur.next ? () => ask(cur.next, null) : null); set('previoustrack', cur.prev ? () => ask(cur.prev, null) : null);
    }
  }
  window.addEventListener('pagehide', () => { if (cur) remember(); });
  window.YV = {
    setup(f) { ask = f; }, open, paint,
    toggle(id) { if (!cur || cur.id !== id) return false; if (a.paused) start(); else a.pause(); return true; },
    allow(yes) { if (!yes && cur && !cur.free) close(); },
    failed() { if (cur) { if (a.paused || a.error) fail(); } else if (a) { a.pause(); a.removeAttribute('src'); } },
    state() { return { id: cur && cur.id, playing: !!(a && cur && !a.paused), at: a ? a.currentTime : 0, secs: a ? a.duration : 0, broken }; }
  };
})();
