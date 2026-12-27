/* CAF Guide: what a member keeps on this device (IndexedDB "cafguide"), used by client_code/offline.py.
   "kv"     key -> JSON text:  meta:<uid>, states:<uid>, mod:<module id>, last
   "queue"  answers that still have to reach the account; the key counts up by itself and is the answer's number.
   Every call returns a promise; Python waits for it. ready() is false when the browser has no storage (some private
   windows): the app then saves each answer straight to the account, as it always did. */
(function () {
  'use strict';
  if (window.CGStore) return;
  var opening = null;
  function open() {
    if (opening) return opening;
    opening = new Promise(function (res, rej) {
      try {
        var r = indexedDB.open('cafguide', 1);
        r.onupgradeneeded = function () { r.result.createObjectStore('kv'); r.result.createObjectStore('queue', { autoIncrement: true }); };
        r.onsuccess = function () { r.result.onversionchange = function () { r.result.close(); opening = null; }; res(r.result); };
        r.onerror = function () { rej(r.error); };
        r.onblocked = function () { rej(new Error('blocked')); };
      } catch (e) { rej(e); }
    });
    opening.catch(function () { opening = null; });
    return opening;
  }
  // fn(store, done): done(value) sets the result, given out only once the whole transaction is safely on the disk
  function run(name, mode, fn) {
    return open().then(function (db) {
      return new Promise(function (res, rej) {
        var out = null, t = db.transaction(name, mode, mode === 'readwrite' ? { durability: 'strict' } : undefined);
        fn(t.objectStore(name), function (v) { out = v; });
        t.oncomplete = function () { res(out); };
        t.onerror = t.onabort = function () { rej(t.error || new Error('storage')); };
      });
    });
  }
  function each(store, f, end) {
    var r = store.openCursor();
    r.onsuccess = function () { var c = r.result; if (!c) { end(); return; } if (f(c.key, c.value) === false) { end(); return; } c.continue(); };
  }
  var S = window.CGStore = {
    ready: function () {
      return run('kv', 'readwrite', function (s, done) { s.put('1', 'probe'); done(true); }).catch(function () { return false; });
    },
    get: function (key) { return run('kv', 'readonly', function (s, done) { var r = s.get(key); r.onsuccess = function () { done(r.result === undefined ? null : r.result); }; }).catch(function () { return null; }); },
    set: function (key, text) { return run('kv', 'readwrite', function (s, done) { s.put(text, key); done(true); }); },
    remove: function (key) { return run('kv', 'readwrite', function (s, done) { s.delete(key); done(true); }); },
    // Change some entries of a stored object: null removes one. Done inside one transaction, so two tabs can't lose a change.
    patch: function (key, json) {
      return run('kv', 'readwrite', function (s, done) {
        var r = s.get(key);
        r.onsuccess = function () {
          if (r.result === undefined) { done(false); return; }
          var o = JSON.parse(r.result), c = JSON.parse(json);
          Object.keys(c).forEach(function (k) { if (c[k] === null) delete o[k]; else o[k] = c[k]; });
          s.put(JSON.stringify(o), key); done(true);
        };
      });
    },
    // ---- the queue
    push: function (json) { return run('queue', 'readwrite', function (s, done) { var r = s.add(json); r.onsuccess = function () { done(r.result); }; }); },
    queued: function (uid, limit) {
      return run('queue', 'readonly', function (s, done) {
        var out = [];
        each(s, function (k, v) { var e = JSON.parse(v); if (e.uid === uid) { e.seq = k; out.push(e); } return out.length < limit; }, function () { done(JSON.stringify(out)); });
      });
    },
    counts: function () {
      return run('queue', 'readonly', function (s, done) {
        var out = {};
        each(s, function (k, v) { var e = JSON.parse(v); if (e.k === 'rate' || e.k === 'session') { out[e.uid] = out[e.uid] || { rate: 0, session: 0 }; out[e.uid][e.k]++; } }, function () { done(JSON.stringify(out)); });
      });
    },
    // The next ones to send, marked as tried in the same step: from now on they may have arrived, so an undo must be sent too.
    take: function (uid, limit) {
      return run('queue', 'readwrite', function (s, done) {
        var out = [], r = s.openCursor();
        r.onsuccess = function () {
          var c = r.result;
          if (!c || out.length >= limit) { done(JSON.stringify(out)); return; }
          var e = JSON.parse(c.value);
          if (e.uid === uid) { if (!e.tried) { e.tried = 1; c.update(JSON.stringify(e)); } e.seq = c.key; out.push(e); }
          c.continue();
        };
      });
    },
    drop: function (uid, upto) {
      return run('queue', 'readwrite', function (s, done) {
        each(s, function (k, v) { if (k > upto) return false; if (JSON.parse(v).uid === uid) s.delete(k); }, function () { done(true); });
      });
    },
    // Take an answer back that was never sent: true when it was still here untouched.
    unpush: function (id) {
      return run('queue', 'readwrite', function (s, done) {
        var hit = false;
        each(s, function (k, v) { var e = JSON.parse(v); if (e.id === id && e.k === 'rate' && !e.tried) { s.delete(k); hit = true; return false; } }, function () { done(hit); });
      });
    },
    // ---- the saved modules
    index: function () {   // every saved module without its texts: enough to work out what is due
      return run('kv', 'readonly', function (s, done) {
        var out = [], r = s.openCursor(IDBKeyRange.bound('mod:', 'mod:\uffff'));
        r.onsuccess = function () {
          var c = r.result;
          if (!c) { out.sort(function (a, b) { return a.number - b.number; }); done(JSON.stringify(out)); return; }
          var m = JSON.parse(c.value);
          out.push({ id: m.id, number: m.number, title: m.title, stamp: m.stamp, size: c.value.length, parts: m.parts.map(function (p) {
            return { id: p.id, title: p.title, description: p.description, source: p.source, ids: p.cards.map(function (x) { return x.id; }) }; }) });
          c.continue();
        };
      });
    },
    cards: function (idsJson) {
      var want = {}; JSON.parse(idsJson).forEach(function (i) { want[i] = 1; });
      return run('kv', 'readonly', function (s, done) {
        var out = {}, r = s.openCursor(IDBKeyRange.bound('mod:', 'mod:\uffff'));
        r.onsuccess = function () {
          var c = r.result;
          if (!c) { done(JSON.stringify(out)); return; }
          JSON.parse(c.value).parts.forEach(function (p) { p.cards.forEach(function (x) { if (want[x.id]) { x.quiz_title = p.title; x.src = p.source; out[x.id] = x; } }); });
          c.continue();
        };
      });
    },
    // ---- clearing
    clear: function (uid) {   // everything of this account, and the cards
      return run('kv', 'readwrite', function (s, done) { s.clear(); done(true); }).then(function () {
        return run('queue', 'readwrite', function (s, done) { each(s, function (k, v) { if (!uid || JSON.parse(v).uid === uid) s.delete(k); }, function () { done(true); }); });
      });
    },
    keep: function () { try { return navigator.storage && navigator.storage.persist ? navigator.storage.persist().catch(function () { return false; }) : Promise.resolve(false); } catch (e) { return Promise.resolve(false); } },
    pause: function (ms) { return new Promise(function (res) { setTimeout(res, ms); }); },
    onNet: null
  };
  function net(on) { if (S.onNet) S.onNet(on); }
  window.addEventListener('online', function () { net(true); });
  window.addEventListener('offline', function () { net(false); });
})();
