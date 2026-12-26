/* CAF Guide: the module rack (Home and the front page), drawn with nd-stage.js (three.js).
   CG.rack(el, json, onPick) -> { select(id), dispose() }
     json = {"mods": [{id, n, title, hold (0-100), due, started}], "pull": id}. One unit per module: its number and name,
     five lamps for how well its cards hold, and a square amber lamp with the count when cards are due.
     The picked unit slides out. onPick(id) runs on a click; the page keeps the same numbers and actions as real text and
     buttons next to it (Components/Rack), because a canvas can't be reached by keyboard or screen reader.
   Without WebGL the flat rack (.nd-still, drawn here as HTML) stays, and works the same. */
(function () {
  if (window.CG) return;
  function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return '&#' + c.charCodeAt(0) + ';'; }); }
  function lit(m) { return Math.min(5, Math.round((m.hold || 0) / 20) || (m.started ? 1 : 0)); }
  var GAP = 0.05, DEPTH = 1.3;

  function flat(el, mods, pull, cols) {
    var rows = Math.ceil(mods.length / cols), still = el.querySelector('.nd-still');
    if (!still) { still = document.createElement('div'); still.className = 'nd-still'; el.prepend(still); }
    still.setAttribute('aria-hidden', 'true');
    still.style.setProperty('--rows', rows); still.style.setProperty('--cols', cols);
    still.innerHTML = mods.map(function (m) {
      var l = ''; for (var i = 0; i < 5; i++) l += '<i' + (i < lit(m) ? ' class="on"' : '') + '></i>';
      return '<span class="u' + (m.id === pull ? ' out' : '') + '" data-id="' + esc(m.id) + '"><b>' + esc(('0' + m.n).slice(-2)) + '</b><em>' + esc(m.title) + '</em><s>' +
        (m.due ? esc(m.due) + ' due' : '') + '</s><span class="l">' + l + '</span></span>';
    }).join('');
    return still;
  }

  function rack(el, json, onPick) {
    var d = JSON.parse(json), mods = d.mods, sel = d.pull, scene = null, handle = null, dead = false;
    function cols() { return el.clientWidth < 900 ? 2 : 3; }
    function size() { el.style.setProperty('--rows', Math.ceil(mods.length / cols())); }   // few modules: a shorter stage (cg-nd.css)
    size();
    var still = flat(el, mods, sel, cols());
    function stillClick(e) { var u = e.target.closest('.u'); if (u) { select(u.getAttribute('data-id')); onPick(u.getAttribute('data-id')); } }
    still.addEventListener('click', stillClick);
    function select(id) {
      sel = id;
      still.querySelectorAll('.u').forEach(function (u) { u.classList.toggle('out', u.getAttribute('data-id') === id); });
      if (scene) scene.changed();
    }

    function build(ctx) {
      var T = ctx.THREE, S = ctx.scene, C = cols(), n = mods.length, H = el.clientWidth < 620 ? 0.72 : 0.5, rows = Math.ceil(n / C);
      var W = Math.max(4, Math.min(8, (el.clientWidth / el.clientHeight * (rows * (H + GAP) + 0.9) - (C + 1) * 0.26 - 0.5) / C));   // units as wide as the space allows
      ctx.renderer.outputColorSpace = T.SRGBColorSpace;
      var CH = el.clientWidth < 620 ? 96 : 92, CW = Math.round(CH * W / H);   // one label's pixels
      var AC = 2, AR = Math.ceil(n / AC), atlas = document.createElement('canvas'); atlas.width = CW * AC; atlas.height = CH * AR;
      var tex = new T.CanvasTexture(atlas); tex.colorSpace = T.SRGBColorSpace; tex.anisotropy = 8;
      var hemi = new T.HemisphereLight(0xffffff, 0x5a646b, 1.5), sun = new T.DirectionalLight(0xffffff, 2.2);
      sun.position.set(-5, 8, 9); S.add(hemi, sun);
      var root = new T.Group(); S.add(root);

      var mBody = new T.MeshStandardMaterial({ roughness: 0.55, metalness: 0.25 }), mFrame = new T.MeshStandardMaterial({ roughness: 0.6, metalness: 0.35 }),
        mBack = new T.MeshStandardMaterial({ roughness: 0.9 }), mFace = new T.MeshBasicMaterial({ map: tex }), mSel = new T.MeshBasicMaterial(),
        mLamp = new T.MeshBasicMaterial(), mHandle = new T.MeshStandardMaterial({ roughness: 0.35, metalness: 0.6 });
      var gBody = new T.BoxGeometry(W, H, DEPTH), units = [], M = new T.Matrix4(), P = new T.Vector3(), Q = new T.Quaternion(), ONE = new T.Vector3(1, 1, 1);
      var lamps = new T.InstancedMesh(new T.CylinderGeometry(H > 0.6 ? 0.056 : 0.07, H > 0.6 ? 0.056 : 0.07, 0.05, 18).rotateX(Math.PI / 2), mLamp, n * 5),
        dues = new T.InstancedMesh(new T.BoxGeometry(0.14, 0.14, 0.05), mLamp, n), grips = new T.InstancedMesh(new T.BoxGeometry(0.05, H * 0.62, 0.16), mHandle, n * 2);
      [lamps, dues, grips].forEach(function (m) { m.frustumCulled = false; root.add(m); });
      mods.forEach(function (m, i) {
        var g = new T.Group(), body = new T.Mesh(gBody, mBody), face = new T.PlaneGeometry(W, H), uv = face.attributes.uv, c = i % AC, r = Math.floor(i / AC);
        for (var k = 0; k < 4; k++) uv.setXY(k, (c + uv.getX(k)) / AC, 1 - (r + 1 - uv.getY(k)) / AR);
        var f = new T.Mesh(face, mFace); f.position.z = DEPTH / 2 + 0.004; body.userData.id = f.userData.id = m.id;
        g.add(body, f); root.add(g); ctx.pickables.push(body, f);
        units.push({ m: m, g: g, z: 0, goal: 0, x: 0, y: 0 });
      });
      var mark = new T.Mesh(new T.BoxGeometry(W + 0.12, H + 0.12, 0.06), mSel); root.add(mark);
      var frame = new T.Group(); root.add(frame);
      var RW, RH, LS = H > 0.6 ? 0.9 : 1;   // lamp spacing, closer on a phone
      function place() {   // the cabinet and every unit's spot, column by column
        var rail = 0.26; RW = C * W + (C + 1) * rail; RH = rows * (H + GAP) + 0.5;
        units.forEach(function (u, i) {
          var c = Math.floor(i / rows), r = i % rows;
          u.x = -RW / 2 + rail + W / 2 + c * (W + rail); u.y = RH / 2 - 0.25 - H / 2 - GAP / 2 - r * (H + GAP); u.g.position.set(u.x, u.y, u.z);
        });
        var add = function (w, h, dp, x, y, z, mat) { var b = new T.Mesh(new T.BoxGeometry(w, h, dp), mat); b.position.set(x, y, z); frame.add(b); };
        for (var c = 0; c <= C; c++) add(rail - 0.04, RH, DEPTH + 0.1, -RW / 2 + rail / 2 + c * (W + rail), 0, 0, mFrame);
        add(RW, 0.24, DEPTH + 0.16, 0, RH / 2, 0, mFrame); add(RW, 0.24, DEPTH + 0.16, 0, -RH / 2, 0, mFrame);
        add(RW, RH, 0.08, 0, 0, -DEPTH / 2 - 0.06, mBack);
      }
      var ink, muted, brand, amber, off, face, line;
      function hex(c) { return '#' + c.getHexString(T.SRGBColorSpace); }
      function tint() {
        ink = ctx.color('--c-ink'); muted = ctx.color('--c-muted'); brand = ctx.color('--c-brand'); amber = ctx.color('--c-accent');
        face = ctx.color('--c-surface'); line = ctx.color('--c-line');
        off = ctx.color('--c-well').lerp(line, 0.55);
        mBody.color.copy(face); mFrame.color.copy(line).lerp(face, 0.45); mBack.color.copy(ctx.color('--c-well')); mSel.color.copy(brand); mHandle.color.copy(line);
        units.forEach(function (u, i) {
          for (var k = 0; k < 5; k++) lamps.setColorAt(i * 5 + k, k < lit(u.m) ? brand : off);
          dues.setColorAt(i, u.m.due ? amber : off);
        });
        lamps.instanceColor.needsUpdate = dues.instanceColor.needsUpdate = true;
        labels();
      }
      function labels() {
        var g = atlas.getContext('2d'), F = '"Roboto Condensed","Arial Narrow",Arial,sans-serif', big = Math.round(CH * 0.62), mid = Math.round(CH * (H > 0.6 ? 0.42 : 0.54));
        g.fillStyle = hex(face); g.fillRect(0, 0, atlas.width, atlas.height); g.textBaseline = 'middle';
        units.forEach(function (u, i) {
          var x = (i % AC) * CW, y = Math.floor(i / AC) * CH, cy = y + CH * 0.53, m = u.m, right = CW - CH * (H > 0.6 ? 1.7 : 2.62);
          g.strokeStyle = hex(line); g.lineWidth = 3; g.strokeRect(x + 1.5, y + 1.5, CW - 3, CH - 3);
          g.font = '800 ' + big + 'px ' + F; g.fillStyle = hex(m.started ? ink : muted); g.fillText(('0' + m.n).slice(-2), x + CH * 0.36, cy);
          if (m.due && H < 0.6) { g.font = '700 ' + mid + 'px ' + F; g.fillStyle = hex(amber); g.textAlign = 'right'; var t = m.due + ' due'; g.fillText(t, x + right, cy); right -= g.measureText(t).width + 14; g.textAlign = 'left'; }
          g.font = '600 ' + mid + 'px ' + F; g.fillStyle = hex(m.started ? ink : muted);
          var s = m.title, x0 = CH * 1.12, room = right - x0;
          if (g.measureText(s).width > room) { while (s && g.measureText(s + '…').width > room) s = s.slice(0, -1); s = s.trim() + '…'; }
          g.fillText(s, x + x0, cy);
        });
        tex.needsUpdate = true;
      }
      function move() {
        units.forEach(function (u, i) {
          u.g.position.z = u.z; var z = u.z + DEPTH / 2;
          for (var k = 0; k < 5; k++) lamps.setMatrixAt(i * 5 + k, M.compose(P.set(u.x + W / 2 - 0.92 * LS + k * 0.17 * LS, u.y, z + 0.03), Q, ONE));
          dues.setMatrixAt(i, M.compose(P.set(u.x + W / 2 - 1.1 * LS, u.y, z + 0.03), Q, ONE));
          grips.setMatrixAt(i * 2, M.compose(P.set(u.x - W / 2 + 0.07, u.y, z + 0.08), Q, ONE));
          grips.setMatrixAt(i * 2 + 1, M.compose(P.set(u.x + W / 2 - 0.07, u.y, z + 0.08), Q, ONE));
          if (u.m.id === sel) mark.position.set(u.x, u.y, z - 0.06);
        });
        lamps.instanceMatrix.needsUpdate = dues.instanceMatrix.needsUpdate = grips.instanceMatrix.needsUpdate = true;
      }
      function goals() { units.forEach(function (u) { u.goal = u.m.id === sel ? 1.15 : 0; }); mark.visible = !!sel; }
      place(); tint(); goals();
      if (ctx.still) units.forEach(function (u) { u.z = u.goal; });
      move();
      if (document.fonts && document.fonts.load) Promise.all([document.fonts.load('800 40px "Roboto Condensed"'), document.fonts.load('600 40px "Roboto Condensed"')]).then(function () { if (!dead) { labels(); if (handle) handle.redraw(); } });
      var mo = new MutationObserver(function () { tint(); if (handle) handle.redraw(); });
      mo.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
      var px = 0, py = 0, tx = 0, ty = 0, busy = true;
      function point(e) { if (e.pointerType === 'mouse') { var b = el.getBoundingClientRect(); tx = ((e.clientX - b.left) / b.width - 0.5) * 2; ty = ((e.clientY - b.top) / b.height - 0.5) * 2; } }
      function leave() { tx = ty = 0; }
      el.addEventListener('pointermove', point); el.addEventListener('pointerleave', leave);
      var base = 10;
      function aim() { var a = 0.11 + px * 0.06, b = 0.07 - py * 0.04; ctx.camera.position.set(Math.sin(a) * base, Math.sin(b) * base, Math.cos(a) * base); ctx.camera.lookAt(0, 0, 0); }
      scene = { changed: function () { goals(); if (ctx.still) { units.forEach(function (u) { u.z = u.goal; }); move(); } busy = true; if (handle) handle.redraw(); } };
      return {
        frame: function (t, dt) {
          if (busy && !ctx.still) {
            var k = 1 - Math.exp(-dt * 9), going = false;
            units.forEach(function (u) { u.z += (u.goal - u.z) * k; if (Math.abs(u.goal - u.z) > 0.002) going = true; else u.z = u.goal; });
            move(); busy = going;
          }
          px += (tx - px) * Math.min(1, dt * 4); py += (ty - py) * Math.min(1, dt * 4); aim();
        },
        resize: function (w, h) {
          var v = Math.tan(ctx.camera.fov * Math.PI / 360);
          base = Math.max((RH / 2 + 0.2) / v, (RW / 2 + 0.25) / (v * w / h)) + DEPTH; aim();
        },
        pick: function (o) { var id = o.userData.id; if (id) { select(id); onPick(id); } },
        dispose: function () { mo.disconnect(); el.removeEventListener('pointermove', point); el.removeEventListener('pointerleave', leave); scene = null; }
      };
    }
    function start() { handle = window.ND ? window.ND.stage(el, { fov: 17, build: build }) : null; }
    start();
    var was = cols(), ro = new ResizeObserver(function () {   // a turned phone or a resized window: other number of columns
      if (dead || cols() === was) return; was = cols(); size();
      still.style.setProperty('--cols', was); still.style.setProperty('--rows', Math.ceil(mods.length / was));
      if (handle) { handle.dispose(); el.classList.remove('nd-on'); } start();
    });
    ro.observe(el);
    return { select: select, dispose: function () { dead = true; ro.disconnect(); still.removeEventListener('click', stillClick); if (handle) handle.dispose(); } };
  }
  window.CG = { rack: rack };
})();
