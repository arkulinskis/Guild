/* Lifetime gate (local App Server, no Stripe key = gate off): signs in as the local admin, opens
   Profile -> "Lifetime sales", checks it says the gate is off, closes it. Resolves to {ok, log}. */
(async function () {
  const log = [];
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  async function until(fn, what, ms) {
    const end = Date.now() + (ms || 30000);
    while (Date.now() < end) { try { const v = fn(); if (v) return v; } catch (e) {} await sleep(150); }
    throw new Error('timed out waiting for: ' + what);
  }
  const $ = (s) => document.querySelector(s), $$ = (s) => Array.from(document.querySelectorAll(s));
  const ok = (c, m) => { if (!c) throw new Error('FAILED: ' + m); log.push('ok   ' + m); };
  try {
    await GL.asAdmin();   // this app's admin is the first account (tools/ui/_lib.js), not an address in App Secrets
    window.UI_READY = false; location.hash = '#profile';
    const btn = await until(() => $$('button').find((b) => /Lifetime sales/.test(b.textContent) && b.offsetParent), 'the Lifetime sales button on #profile', 40000);
    ok(true, 'admin has the Lifetime sales button');
    btn.click();
    await until(() => $('.lifetime-sales') && /Gate off/.test($('.lifetime-sales').textContent), 'Lifetime sales dialog', 30000);
    ok(/No purchases yet|to review/.test($('.lifetime-sales').textContent), 'Lifetime sales: gate off, list drawn');
    $$('.lifetime-sales button').find((b) => /Close/.test(b.textContent)).click();
    await until(() => !$('.lifetime-sales'), 'dialog closes');
    ok(true, 'Lifetime sales closes');
    log.push('PASSED');
    return { ok: true, log };
  } catch (e) {
    log.push(String(e && e.message || e));
    return { ok: false, log };
  }
})();
