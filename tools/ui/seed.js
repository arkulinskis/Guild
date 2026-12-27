/* For screenshots of member pages: the local admin, the sample cards, the starter module and one finished session with
   misses, so Home, the rack, the review and the profile have something to show. Works on its own (new-dawn/nd.py check
   runs it without _lib.js) and with tools/ui/_lib.js in front. Resolves to window.SEED = {pages: [...], col, module ...}. */
(async function () {
  const $ = (s) => document.querySelector(s), $$ = (s) => Array.from(document.querySelectorAll(s)), vis = (e) => !!(e && e.getClientRects().length);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  async function until(fn, what, ms) { const end = Date.now() + (ms || 40000); while (Date.now() < end) { try { const v = fn(); if (v) return v; } catch (e) {} await sleep(150); } throw new Error('timed out: ' + what); }
  const type = (i, v) => { i.focus(); i.value = v; i.dispatchEvent(new Event('input', { bubbles: true })); i.dispatchEvent(new Event('change', { bubbles: true })); };
  const go = async (h, ready) => { if (location.hash !== h) window.UI_READY = false; location.hash = h; await until(() => window.UI_READY && (!ready || ready()), h); await sleep(250); };
  const button = (re) => $$('button').filter(vis).find((b) => re.test(b.textContent));
  const inputs = () => $$('.au-card input[type=text], .au-card input[type=email], .au-card input[type=password]').filter(vis);
  const A = { name: 'Local Admin', email: 'admin@caf-guide.test', password: 'Gd-local-admin-Kq7-2026x' };
  const failed = () => vis($('.au-card .anvil-role-msg-error'));
  const signIn = async () => {
    await go('#auth', () => inputs().length === 2);
    type(inputs()[0], A.email); type(inputs()[1], A.password);
    $$('.au-card .anvil-role-btn-primary button').find(vis).click();
    await until(() => location.hash === '#home' || failed(), 'sign in');
    return location.hash === '#home';
  };
  let second = false;
  try {
    await until(() => window.UI_READY, 'start');
    if (!vis($('.qb-header'))) {
      if (!await signIn()) {
        await go('#auth/signup', () => inputs().length >= 3);
        const i = inputs(); type(i[0], A.name); type(i[1], A.email); type(i[2], A.password);
        const tick = $('.au-card input[type=checkbox]'); if (tick && !tick.checked) tick.click();
        $$('.au-card .anvil-role-btn-primary button').find(vis).click();
        await until(() => (!location.hash.startsWith('#auth') && window.UI_READY) || failed(), 'signed up');
        // nd.py check fills a desktop and a phone at the same time: the other one just made this account
        if (location.hash.startsWith('#auth')) { second = true; await sleep(1500); if (!await signIn()) throw new Error('no sign-in after sign-up'); }
      }
    }
    await go('#home', () => $('.qb-home'));
    for (let k = 0; second && k < 15 && $$('.qb-home .mod').length < 3; k++) { await sleep(2000); await go('#profile', () => $('.qb-prof')); await go('#home', () => $('.qb-home')); }
    if (!$$('.qb-home .mod').length) {
      await go('#profile', () => $('.qb-prof'));
      $$('.qb-prof details summary').find(vis).click(); await sleep(200);
      const done = () => /Imported/.test(($('.qb-prof .anvil-role-msg-note') || {}).textContent || '');
      button(/Load 27 sample cards/).click(); await until(done, 'sample cards');
      button(/Add the starter module/).click(); await sleep(400); await until(done, 'starter module');
    }
    await go('#home', () => $$('.qb-home .mod').length);
    if (!$$('.qb-home .recent .sess').length) {
      const m = $$('.qb-home .mod').pop().getAttribute('href');
      await go(m.replace('#collection/', '#module/'), () => vis($('.qb-study .intro-card')));
      button(/^\s*Start/).click();
      for (let k = 0; k < 12 && !vis($('.qb-study .summary-card')); k++) {
        await until(() => vis($('.qb-study .reveal')) || vis($('.qb-study .summary-card')), 'card'); if (vis($('.qb-study .summary-card'))) break; $('.qb-study .reveal button').click();
        await until(() => vis($('.qb-study .back')), 'answer'); $(k % 4 === 1 ? '.qb-study .again' : '.qb-study .got').click(); await sleep(60);
      }
      if (button(/Finish/)) button(/Finish/).click();
      await until(() => /XP/.test(($('.qb-study .summary-card') || {}).textContent || ''), 'session saved');
    }
    await go('#home', () => $$('.qb-home .mod').length);
    const col = $$('.qb-home .mod').pop().getAttribute('href'), id = col.replace('#collection/', '');
    // a date in the plan (today's set), and a partner link for its page
    if (!/Today's set/.test($('.qb-home .continue').textContent) && button(/Choose a track/)) {
      button(/Choose a track/).click(); await until(() => vis($('.plan-dlg')), 'plan'); $('.plan-track[data-track=all]').click();
      const d = new Date(Date.now() + 45 * 864e5).toISOString().slice(0, 10), box = $('.plan-dlg input[type=date]'); type(box, d);
      button(/Save my plan/).click(); await until(() => !$('.plan-dlg'), 'plan saved');
    }
    window.SEED = { pages: ['#home', col, '#module/' + id, '#review', '#rehearse', '#listen', '#print/' + id, '#profile', '#curriculum', '#today', '#weak', '#ways', '#offline', '#partner', '#care'],
      col: col, module: '#module/' + id, print: '#print/' + id };
    return window.SEED;
  } catch (e) { return { error: String(e && e.message || e) }; }
})();
