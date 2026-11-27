/* Item sales (local App Server, no Stripe key = gate off): signs in as the local admin, opens Manage curriculum
   (#admin) -> "Item sales", checks it says the gate is off, closes it. Kit file (tools/payments_rollout.py), changed
   for CAF Guide: sign-in uses GL.asAdmin() from tools/ui/_lib.js (ui_test.py puts it in front), the same admin as
   admin.js. Also checks that, with the gate off, the Profile page shows no "Support this app" card.
   Resolves to {ok, log}. */
(async function () {
  const log = [];
  const { until, $, $$, vis, page } = GL;
  const ok = (c, m) => { if (!c) throw new Error('FAILED: ' + m); log.push('ok   ' + m); };
  try {
    await GL.asAdmin();
    ok(true, 'signed in as the local admin');
    await page('#profile', () => $('.qb-prof'));
    ok(!$$('.qb-prof h2').some((h) => /Support this app/.test(h.textContent) && vis(h)), 'gate off: no Support card on the Profile');
    await page('#admin', () => $$('button').some((b) => /Item sales/.test(b.textContent) && vis(b)));
    const btn = $$('button').find((b) => /Item sales/.test(b.textContent) && vis(b));
    ok(!!btn, 'Manage curriculum has the Item sales button');
    btn.click();
    await until(() => $('.item-sales') && /Gate off/.test($('.item-sales').textContent), 'Item sales dialog', 30000);
    ok(/No purchases yet|to review/.test($('.item-sales').textContent), 'Item sales: gate off, list drawn');
    $$('.item-sales button').find((b) => /Close/.test(b.textContent)).click();
    await until(() => !$('.item-sales'), 'dialog closes');
    ok(true, 'Item sales closes');
    log.push('PASSED');
    return { ok: true, log };
  } catch (e) {
    log.push(String(e && e.message || e));
    return { ok: false, log };
  }
})();
