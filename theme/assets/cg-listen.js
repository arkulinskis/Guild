/* CAF Guide: hands-free listening (#listen). The device's own voice reads a question, waits, then reads the answer.
   CGListen.player(json, onState) -> { play(), pause(), go(n), set({gap, rate}), stop(), voice() }
     json = [{q, a}], onState(phase, index, seconds) with phase "question" | "wait" | "answer" | "paused" | "done" | "failed".
   For "Sound it out" (#sounds): CGListen.voices('en'|'fr') -> JSON [{id, name, lang, local}], the Canadian ones first;
   CGListen.say(text, 'en'|'fr', rate, done) with the voice picked on this device (stored as qb.voice_en / qb.voice_fr);
   CGListen.hush(); CGListen.onVoices = function, called when the browser has loaded its list.
   A voice stored on the device is preferred, so the text isn't sent to a speech service when the device has one.
   The screen is kept awake while it plays (when the browser allows it). */
(function () {
  if (window.CGListen) return;
  var syn = window.speechSynthesis;
  function chosen(l) {
    var id = window.UI && UI.store.get('voice_' + l, null);
    return (id && syn && syn.getVoices().find(function (v) { return v.voiceURI === id; })) || null;
  }
  function voices(l) {
    var ca = new RegExp('^' + l + '[-_]CA', 'i'), all = syn ? syn.getVoices().filter(function (v) { return v.lang.toLowerCase().indexOf(l) === 0; }) : [];
    function rank(v) { return (ca.test(v.lang) ? 0 : 2) + (v.localService ? 0 : 1); }
    return all.sort(function (a, b) { return rank(a) - rank(b) || a.name.localeCompare(b.name); });
  }
  var asked = 0, held = null;
  function sayOne(text, l, rate, done) {
    var me = ++asked, v = chosen(l) || voices(l)[0] || null, u = held = new SpeechSynthesisUtterance(String(text));
    syn.cancel();
    if (v) { u.voice = v; u.lang = v.lang; } else u.lang = l + '-CA';
    u.rate = rate || 1;
    u.onend = function () { if (me === asked) done('done'); };
    u.onerror = function (e) { if (me === asked) done(e.error === 'interrupted' || e.error === 'canceled' ? 'done' : 'failed'); };
    syn.speak(u);
  }
  function pickVoice() {
    var vs = syn ? syn.getVoices().filter(function (v) { return /^en/i.test(v.lang); }) : [], own = chosen('en');
    if (own) return own;
    function find(re, local) { return vs.find(function (v) { return re.test(v.lang) && (!local || v.localService); }); }
    return find(/^en[-_]CA/i, true) || find(/^en[-_](US|GB)/i, true) || find(/^en/i, true) || find(/^en[-_]CA/i) || vs[0] || null;
  }
  function player(json, onState) {
    var cards = JSON.parse(json), i = 0, phase = 'paused', run = 0, timer = 0, gap = 6, rate = 1, lock = null, live = null;
    function say(p, s) { phase = p; onState(p, i, s || 0); }
    function awake(on) {
      if (!on) { if (lock) lock.release().catch(function () {}); lock = null; return; }
      if (navigator.wakeLock && !lock) navigator.wakeLock.request('screen').then(function (l) { if (phase === 'paused' || phase === 'done') l.release(); else { lock = l; l.addEventListener('release', function () { lock = null; }); } }).catch(function () {});
    }
    function halt() { run++; clearTimeout(timer); if (syn) syn.cancel(); }
    function speak(text, next) {
      var me = run, v = pickVoice(), u = live = new SpeechSynthesisUtterance(String(text).replace(/\bCAF\b/g, 'C A F').replace(/\bDND\b/g, 'D N D'));
      if (v) { u.voice = v; u.lang = v.lang; } else u.lang = 'en-CA';
      u.rate = rate;
      u.onend = function () { if (me === run) next(); };
      u.onerror = function (e) { if (me === run && e.error !== 'interrupted' && e.error !== 'canceled') { halt(); awake(false); say('failed'); } };
      syn.speak(u);
    }
    function card() {
      if (i >= cards.length) { awake(false); i = cards.length - 1; say('done'); return; }
      say('question'); speak(cards[i].q, function () { wait(gap); });
    }
    function wait(s) {
      var me = run; say('wait', s);
      timer = setTimeout(function () { if (me !== run) return; if (s > 1) wait(s - 1); else { say('answer'); speak(cards[i].a, function () { timer = setTimeout(function () { if (me === run) { i++; card(); } }, 1400); }); } }, 1000);
    }
    function back() { if (document.visibilityState === 'visible' && phase !== 'paused' && phase !== 'done' && phase !== 'failed') awake(true); }
    document.addEventListener('visibilitychange', back);
    return {
      play: function () { if (!syn) { say('failed'); return; } halt(); if (phase === 'done') i = 0; card(); awake(true); },
      pause: function () { halt(); awake(false); say('paused'); },
      go: function (n) { var on = phase !== 'paused' && phase !== 'done' && phase !== 'failed'; halt(); i = Math.max(0, Math.min(cards.length - 1, n)); if (on) card(); else say('paused'); },
      set: function (o) { if (o.gap) gap = o.gap; if (o.rate) rate = o.rate; },
      voice: function () { var v = pickVoice(); return v ? v.name + (v.localService ? '' : ' (online)') : ''; },
      stop: function () { halt(); awake(false); document.removeEventListener('visibilitychange', back); onState = function () {}; }
    };
  }
  if (syn) syn.getVoices();   // some browsers load the list only after the first call
  var L = window.CGListen = { ok: !!(syn && window.SpeechSynthesisUtterance), player: player, onVoices: null, say: sayOne,
    hush: function () { asked++; if (syn) syn.cancel(); },
    voices: function (l) { return JSON.stringify(voices(l).map(function (v) { return { id: v.voiceURI, name: v.name, lang: v.lang, local: !!v.localService }; })); } };
  if (syn && syn.addEventListener) syn.addEventListener('voiceschanged', function () { if (L.onVoices) L.onVoices(); });
})();
