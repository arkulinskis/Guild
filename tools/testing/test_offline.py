"""Round 2 on the strict mock: offline answers that merge exactly, the plan's sums, partner links, reports, French, tips.

    python tools/testing/test_offline.py          -> ends with ALL OK
"""
import os, pathlib, random, shutil, sys, tempfile
HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
_tmp = pathlib.Path(tempfile.mkdtemp())
shutil.copytree(PROJECT / "server_code", _tmp / "app")
for _m in ("boxes.py", "tipcheck.py"):  # shared with the browser
    shutil.copy(PROJECT / "client_code" / _m, _tmp / "app")
(_tmp / "app" / "__init__.py").write_text("")
os.environ["ANVIL_APP_YAML"] = str(PROJECT / "anvil.yaml")
sys.path[:0] = [str(HERE / "mock"), str(_tmp)]
import json, datetime as dt
import anvil.server, anvil.users, anvil.secrets
anvil.secrets.SECRETS["admin_emails"] = "admin@example.com"
from anvil.tables import app_tables as T
from app import QuizService as S, StarterModule as M, Offline as O, Partner as P, CardCare as C, boxes as B, tipcheck

NOW = dt.datetime.now(dt.timezone.utc)
UTC = NOW.date()
D = lambda n: (UTC + dt.timedelta(days=n)).isoformat()
at = lambda days, mins=0: (NOW + dt.timedelta(days=days, minutes=mins)).isoformat()
day_of = lambda iso: iso[:10]
mk = lambda name: T.users.add_row(email=name + "@example.com", signed_up=NOW)
me = lambda who: anvil.users.CURRENT.__setitem__(0, who)
admin = mk("admin"); me(admin); S.get_me(D(0)); M.add_starter_module()
cards = [q.get_id() for q in T.questions.search()]
state = lambda who, c: (lambda r: r and S._vec(r)[:4])(T.card_state.get(user=who, question=T.questions.get_by_id(c)))
full = lambda who: sorted((r["question"].get_id(), json.dumps(S._vec(r))) for r in T.card_state.search(user=who))
seqs = {}


def ev(dev, k, when, **kw):
    seqs[dev] = seqs.get(dev, 0) + 1
    return dict(kw, seq=seqs[dev], k=k, at=when, day=day_of(when))


rid = lambda: "r%012x" % random.getrandbits(48)
send = lambda dev, evs, **kw: O.offline_sync(dev, evs, dt.datetime.now(dt.timezone.utc).isoformat(), D(0), **kw)

# ---- the same answers in any order, from any number of devices, in any batches, with repeats: the same result
random.seed(7)
truth = None
for trial in range(25):
    u = mk("mix%d" % trial); me(u)
    seqs.clear()
    random.seed(3)
    events = []
    for i in range(60):
        c = cards[i % 7]
        events.append((["phone1", "tablet", "laptop"][random.randrange(3)], at(-20 + i * 0.3), c, random.random() < 0.7, "id%05d" % i))
    per = {}
    for dev, when, c, knew, r in events:
        per.setdefault(dev, []).append(ev(dev, "rate", when, card=c, knew=knew, due=True, id=r))
    random.seed(trial)
    while any(per.values()):
        dev = random.choice([d for d in per if per[d]])
        n = random.randrange(1, 9)
        batch = per[dev][:n]
        res = send(dev, batch); assert res["ok"] and res["done"] >= batch[-1]["seq"]
        if random.random() < 0.4:   # the answer got lost: the device sends it all again
            assert send(dev, batch)["done"] >= batch[-1]["seq"]
        else:
            per[dev] = per[dev][n:]
    got = [json.loads(x[1]) for x in full(u)]
    truth = truth or got
    assert got == truth, "order of arrival must not matter"
    assert sum(g[2] for g in got) == 60, "every answer counts once"
# ... and equal to giving them in order on one device
ref = {}
for dev, when, c, knew, r in events:
    ref[c] = B.step(ref.get(c), [S._stamp(dt.datetime.fromisoformat(when)), day_of(when), knew, True, r])
assert sorted(json.dumps(v) for v in ref.values()) == sorted(json.dumps(g) for g in truth)
print("merge: 25 arrival orders, 3 devices, repeats: identical")

# ---- an entry nobody can read is skipped; the answers around it arrive
u = mk("odd"); me(u); S.get_me(D(0)); seqs.clear()
real, C.report = C.report, lambda *a: {}["broken"]
try:
    res = send("odd-one1", [ev("odd-one1", "rate", at(0, -3), card=cards[0], knew=True, due=True, id=rid()), ev("odd-one1", "report", at(0, -2), card=cards[0], reason=["x"], lang=7),
                         dict(ev("odd-one1", "rate", at(0, -2), card=cards[1], knew=True, due=True, id=rid()), day=None),
                         ev("odd-one1", "session", at(0, -1), id=rid(), ratings="nonsense", quiz_id=5), ev("odd-one1", "rate", at(0, -1), card=cards[2], knew=True, due=True, id=rid())])
finally:
    C.report = real
assert res["ok"] and res["done"] == 5 and res["gone"] == 1 and all(state(u, cards[i])[0] == 1 for i in range(3)), res

# ---- a learner from before (no history): box, streak and counts stay, new answers go on top
old = mk("old"); me(old); S.get_me(D(0))
q0 = T.questions.get_by_id(cards[0])
T.card_state.add_row(user=old, question=q0, quiz=q0["quiz"], box=4, due=UTC - dt.timedelta(days=1), reviews=9, lapses=2, last_reviewed=NOW - dt.timedelta(days=17))
r = S.rate_card(cards[0], True, D(0), "abcdef1"); assert (r["box"], r["due"]) == (5, D(35)) and state(old, cards[0])[2:] == [10, 2]
assert S.rate_card(cards[0], True, D(0), "abcdef1")["box"] == 5 and state(old, cards[0])[2] == 10, "a retry changes nothing"
assert S.undo_rating(cards[0], "abcdef1")["ok"] and state(old, cards[0]) == [4, D(-1), 9, 2]
send("ph-one1", [ev("ph-one1", "rate", at(-19), card=cards[0], knew=False, due=True, id=rid())])
assert state(old, cards[0]) == [4, D(-1), 10, 3], "older than all we know: counted, the box stays"
# both devices rate the same due card once: two reviews, one step
a, b = "ph-one1", "ta-two2"
send(a, [ev(a, "rate", at(0, -9), card=cards[0], knew=True, due=True, id=rid())])
send(b, [ev(b, "rate", at(0, -8), card=cards[0], knew=True, due=True, id=rid())])
assert state(old, cards[0]) == [5, D(35), 12, 3]
# undo of an answer already saved, sent with the next batch
x = rid()
send(a, [ev(a, "rate", at(0, -7), card=cards[1], knew=True, due=True, id=x)]); assert state(old, cards[1])
send(a, [ev(a, "undo", at(0, -6), card=cards[1], id=x)]); assert state(old, cards[1]) is None

# ---- streaks: days without a signal count on their own day, in any order, and never cost anything
T.sessions.add_row(user=old, finished=NOW - dt.timedelta(days=5), reviewed=1, got=1, again=0, xp=0, ratings=[])
old.update(streak=1, last_active=UTC - dt.timedelta(days=5), xp=100, shields=0)
ses = lambda dev, d, sid: ev(dev, "session", at(d), id=sid, quiz_id=None, ratings=[{"question_id": cards[2], "knew": True, "first": True}])
s_today = ses(b, 0, "sid-today"); send(b, [s_today]); assert old["streak"] == 1 and old["last_active"] == UTC
send(a, [ses(a, -4, "sid-m4"), ses(a, -3, "sid-m3"), ses(a, -1, "sid-m1")]); assert old["streak"] == 2, old["streak"]
xp = old["xp"]; r = send(a, [ses(a, -2, "sid-m2")]); assert old["streak"] == 6 and old["xp"] == xp + S.XP_PER_REVIEW + S.XP_PER_GOT_IT, (old["streak"], old["xp"] - xp)
n = len(T.sessions.search(user=old)); seqs[a] += 5
assert send(a, [ses(a, -2, "sid-m2")])["sessions"]["sid-m2"]["xp_gained"] == 0 and len(T.sessions.search(user=old)) == n and old["streak"] == 6
sh = mk("shield"); me(sh); S.get_me(D(0))   # a shield covered yesterday; the phone then shows that yesterday was studied
sh.update(streak=3, last_active=UTC - dt.timedelta(days=2), shields=1)
for k in (2, 3, 4): T.sessions.add_row(user=sh, finished=NOW - dt.timedelta(days=k), day=UTC - dt.timedelta(days=k), reviewed=1, got=1, again=0, xp=0, ratings=[])
S.finish_session(None, [{"question_id": cards[0], "knew": True}], D(0), sid="online1"); assert (sh["streak"], sh["shields"]) == (4, 0)
send("ph-shi1", [ses("ph-shi1", -1, "sid-y")]); assert (sh["streak"], sh["shields"]) == (5, 1), (sh["streak"], sh["shields"])

# ---- junk and limits, a wrong clock, strangers
me(old); before = full(old)
for bad in (None, "x", {}, [None, 3, {"seq": "1"}, {"seq": -1}, {"seq": True}, {"seq": 2 ** 41}, {"seq": float("nan")}]):
    r = O.offline_sync(a, bad, "junk", "junk"); assert isinstance(r, dict)
j = 900
for e in ({"k": "rate"}, {"k": "rate", "card": 5, "id": "x"}, {"k": "rate", "card": cards[3], "id": "a b"}, {"k": "nope", "card": cards[3]},
          {"k": "session", "ratings": "x"}, {"k": "undo", "card": cards[3], "id": "zzzzzzz"}):
    j += 1; assert O.offline_sync(a, [dict(e, seq=j)], None, None)["ok"]
assert full(old) == before
assert not O.offline_sync("bad id!", [], None, None)["ok"]
clock = NOW + dt.timedelta(days=3)   # this phone thinks it is three days later
O.offline_sync("ph-late1", [{"seq": 1, "k": "rate", "at": clock.isoformat(), "day": clock.date().isoformat(), "card": cards[4], "knew": True, "due": True, "id": "clock01"}],
               (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=3)).isoformat(), D(0))
assert state(old, cards[4]) == [1, D(1), 1, 0], state(old, cards[4])
assert len(O.offline_index(D(0))["states"]) == len(before) + 1
m = O.offline_index(D(0))["modules"][0]; mod = O.offline_module(m["id"]); json.dumps(mod)
assert sum(len(p["cards"]) for p in mod["parts"]) == m["cards"] and O.offline_module(m["id"], mod["stamp"])["same"]
me(None); anvil.server.session.clear() if hasattr(anvil.server.session, "clear") else None
for fn, args in ((O.offline_sync, (a, [])), (O.offline_index, ()), (O.offline_module, (m["id"],)), (O.offline_forget, (a,)), (P.partner_menu, ()),
                 (P.partner_create, ("Al",)), (C.report_card, (cards[0],)), (C.tip_suggest, ("x" * 50, "study")), (C.guest_report_card, (cards[0],)),
                 (C.admin_care, ()), (C.admin_reports, ()), (C.admin_french, ()), (C.admin_french_save, (cards[0], {})), (C.admin_tips, ()),
                 (C.admin_tip_set, ("1", "approved")), (C.admin_french_import, ("[]",)), (C.admin_french_export, (m["id"],)),
                 (C.admin_french_unapprove, (cards[0],)), (C.admin_report_close, ("x", "kept"))):
    try:
        fn(*args); raise SystemExit("a stranger got into " + fn.__name__)
    except (anvil.users.AuthenticationFailed, PermissionError):
        pass
me(old)
for fn, args in ((C.admin_care, ()), (C.admin_reports, ()), (C.admin_french, ()), (C.admin_tips, ()), (C.admin_french_save, (cards[0], {})), (C.admin_french_import, ("[]",))):
    try:
        fn(*args); raise SystemExit("a learner got into " + fn.__name__)
    except PermissionError:
        pass

# ---- the plan's sums
assert B.daily(300, 300, 0, 0, 37, 20) == dict(B.daily(300, 300, 0, 0, 37, 20), new=10, per_day=10, study_days=30, fits=True, reach=300)
p = B.daily(1000, 1000, 0, 5, 37, 20); assert (p["new"], p["fits"], p["reach"], p["need"], p["size"]) == (20, False, 600, 34, 25)
assert B.daily(300, 295, 5, 0, 37, 20)["new"] == 5 and B.daily(300, 290, 10, 0, 37, 20)["new"] == 0, "today's part shrinks as it is done"
assert B.daily(300, 300, 0, 0, 27, 20)["new"] == 15, "ten days off: spread over the days left"
assert B.daily(10, 0, 0, 0, 5, 20)["new"] == 0 and B.daily(10, 10, 0, 0, 1, 20)["new"] == 10
left, done = 137, 0
for days in range(29, 0, -1):
    n = B.daily(137, left, 0, 0, days, 40)["new"]; left -= n
assert left == 0, "following it daily starts every card in time"
assert S.save_plan("all", D(30), S.PLAN_LABELS[0], D(0), 10)["ok"]; h = S.get_home(D(0)); json.dumps(h); t = h["plan"]["today"]
st = S.get_study(None, "today", D(0)); assert len([c for c in st["cards"] if c["is_new"]]) == t["new"], (t, len(st["cards"]))
assert not S.save_plan("all", D(30), None, D(0), 11)["ok"]
w = S.get_study(None, "weak", D(0)); assert all(T.card_state.get(user=old, question=T.questions.get_by_id(c["id"]))["lapses"] for c in w["cards"])
S.finish_session(None, [{"question_id": cards[0], "knew": True}], D(0), None, "weak", "weak-01"); assert S.get_home(D(0))["weak"]["done"]

# ---- a partner link: seats, turns, the answer stays with the asker, closing wipes it
c = P.partner_create("Al", None, 6); code, sa = c["code"], c["seat"]
assert not P.partner_create("al@x.ca")["ok"] and not P.partner_create("Sgt Al Bertson")["ok"] and not P.partner_create("Al", None, 7)["ok"]
me(None)
v = P.partner_open(code); assert v["status"] == "open" and "card" not in v and v["marks"] == []
j = P.partner_join(code, "Bo"); sb = j["token"]; assert not P.partner_join(code, "Cy")["ok"]
va, vb = P.partner_open(code, sa), P.partner_open(code, sb); assert va["card"]["answer"] and "answer" not in vb["card"] and va["asker"] == "a"
assert P.partner_mark(code, sb, 0, 2)["pos"] == 0 and not P.partner_mark(code, "junk", 0, 2)["ok"]
assert P.partner_mark(code, sa, 0, 1)["pos"] == 1 and P.partner_mark(code, sa, 0, 2)["pos"] == 1 and P.partner_open(code, sb)["marks"] == [1]
for i in range(1, 6): v = P.partner_mark(code, sa if i % 2 == 0 else sb, i, 0)
assert v["status"] == "done" and len(P.partner_open(code, sb)["missed"]) == 3 and P.partner_open(code, sa, v["version"])["same"]
assert not P.partner_close(code)["ok"] and P.partner_close(code, sb)["ok"] and P.partner_open(code, sa)["gone"]
row = T.partner_links.get(code=code); assert row["name_a"] is None and row["name_b"] is None and row["marks"] == []
me(old); c = P.partner_create("Al", None, 6); T.partner_links.get(code=c["code"]).update(expires=NOW - dt.timedelta(minutes=1))
assert P.partner_open(c["code"], c["seat"])["gone"] and P.partner_menu()["links"] == [] and len(T.partner_links.search()) == 0

# ---- reports, French, tips
assert C.report_card(cards[0])["ok"] and C.report_card(cards[0], "old")["ok"] and len(T.card_reports.search()) == 1
me(admin); rs = C.admin_reports()["reports"]; json.dumps(rs); assert rs[0]["count"] == 1 and rs[0]["reasons"] == {"It has changed since": 1}
assert C.admin_report_close(rs[0]["key"], "fixed")["closed"] == 1 and C.admin_reports()["reports"] == []
assert C.parity(["In 1,000 days", "2.5 km by the CAF", ""], ["En 1 000 jours", "2,5 km par les FAC", ""]) == []
assert C.parity(["Letter A?", "Alfa", "Said: AL FAH."], ["Lettre A ?", "Alfa", "Se dit : AL FAH."]) == []
assert len(C.parity(["12 weeks", "BMQ at RCAF", ""], ["10 semaines", "QMB", ""])) == 2
q0 = T.questions.get_by_id(cards[0]); fr = {"text": "Q ?", "answer": "R.", "explanation": ""}
learner_sees = lambda: [c for p in O.offline_module(q0["quiz"]["collection"].get_id())["parts"] for c in p["cards"] if c.get("fr")]
ex = json.loads(C.admin_french_export(q0["quiz"]["collection"].get_id())["text"]); ex["cards"][0].update(fr_text="Q", fr_answer="R")
assert C.admin_french_import(json.dumps(ex), True)["saved"] == 1 and T.card_fr.search()[0]["origin"] == "machine" and learner_sees() == []
assert C.admin_french_save(cards[0], fr, False)["status"] == "draft" and learner_sees() == []
assert C.admin_french_save(cards[0], fr, True)["ok"] and [c["fr"]["text"] for c in learner_sees()] == ["Q ?"]
assert C.admin_french_import(json.dumps(ex), True)["saved"] == 0, "never over an approved one"
q0.update(answer=q0["answer"] + "."); assert learner_sees() == [], "the English changed: French waits for a new look"
f = C.admin_french(q0["quiz"]["collection"].get_id(), "stale"); json.dumps(f); assert len(f["cards"]) == 1
me(old); good = "Learn ten cards on the bus every morning, and say the answer out loud before you look."
assert tipcheck.problems(good) == []
for bad in ("Short", "At CFB Borden they always check your bed first thing in the morning, so do it.", "My sergeant Smith said Sgt Smith likes it when you say this out loud a lot.",
            "On 12 March bring a second pair of running shoes because the first gets wet.", "The password for the gate is the first thing they tell you, so listen well.",
            "Write to me at someone@example.com and I will send you my notes, promise.", "In 2 RCR everybody already knows how to iron a shirt before they start there."):
    assert not C.tip_suggest(bad, "study")["ok"], bad
assert C.tip_suggest(good, "study")["ok"] and not C.tip_suggest(good, "study")["ok"] and C.tips_page()["tips"] == []
me(admin); t = C.admin_tips()["tips"][0]; assert C.admin_tip_set(t["id"], "approved")["ok"] and C.tips_page()["tips"] == [{"text": good, "category": "study"}]
print("ALL OK")
