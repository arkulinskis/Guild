"""New Dawn features on the strict mock: tough cards, undo, rehearsals, listening, print, starter module, public pages.

    python tools/testing/test_newdawn.py          -> ends with ALL OK
"""
import os, pathlib, shutil, sys, tempfile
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
import anvil.users, anvil.secrets
anvil.secrets.SECRETS["admin_emails"] = "admin@example.com"
from anvil.tables import app_tables as T
from app import QuizService as S, StudyExtras as X, StarterModule as M, learn_pages as P, seo_routes, Lifetime

UTC = dt.datetime.now(dt.timezone.utc).date()
D = lambda n: (UTC + dt.timedelta(days=n)).isoformat()
now = dt.datetime.now(dt.timezone.utc)
admin, u = T.users.add_row(email="admin@example.com", signed_up=now), T.users.add_row(email="learner@example.com", signed_up=now)
me = lambda who: anvil.users.CURRENT.__setitem__(0, who)
snap = lambda who: sorted((r["question"].get_id(), r["box"], str(r["due"]), r["reviews"], r["lapses"]) for r in T.card_state.search(user=who))

me(admin); S.get_me(D(0))   # the first account becomes the admin
me(u)
try:
    M.add_starter_module(); raise AssertionError("only admins add the starter module")
except PermissionError:
    pass
me(admin)
print(M.add_starter_module()["message"])
items = M.parts()
qs = [q for p in items for q in p["questions"]]
assert len({q["question"] for q in qs}) == len(qs), "no question twice"
assert all(q["question"] and q["answer"] for q in qs) and not any("—" in json.dumps(q, ensure_ascii=False) for q in qs)
assert sum(q["concept"] == "Phonetic alphabet" for q in qs) == 26
n = len(T.questions.rows); M.add_starter_module(); assert len(T.questions.rows) == n, "adding again adds nothing"
print("starter cards:", n)

me(u)
Lifetime.unlocked = lambda user: False   # payments on, not bought
h = S.get_home(D(0)); json.dumps(h)
mod = h["collections"][0]; assert mod["number"] == 39 if "number" in mod else True
study = S.get_study(None, "all", D(0), mod["id"])
c1, c2, c3 = study["cards"][:3]

# undo puts the card and the XP back exactly
before, xp = snap(u), u["xp"] or 0
S.rate_card(c1["id"], True, D(0)); assert snap(u) != before
r = S.undo_rating(c1["id"]); json.dumps(r)
assert r["ok"] and snap(u) == before and (u["xp"] or 0) == xp, r
assert not S.undo_rating(c1["id"])["ok"], "only the last rating, once"
S.rate_card(c1["id"], True, D(0)); mid = snap(u)
S.rate_card(c1["id"], False, D(0)); assert S.undo_rating(c1["id"])["ok"] and snap(u) == mid

# tough cards: three lapses, worst first
for i in range(4):
    S.rate_card(c2["id"], True, D(0)); S.rate_card(c2["id"], False, D(0))
tough = S.get_study(None, "tough", D(0)); assert [c["id"] for c in tough["cards"]] == [c2["id"]], tough["cards"]
assert S.get_home(D(0))["stats"]["tough"] == 1

# rehearsals: size limits on the server, boxes untouched, own history only
full = snap(u)
m = X.rehearsal_menu(); json.dumps(m); assert m["free_size"] == 5 and not m["paid"] and m["past"] == []
assert X.rehearsal_start(10)["locked"] and not X.rehearsal_start(7)["ok"]
s = X.rehearsal_start(5); json.dumps(s); assert s["ok"] and len(s["cards"]) == 5 and len({c["id"] for c in s["cards"]}) == 5
seen = X.rehearsal_start(5, None, True); assert {c["id"] for c in seen["cards"]} == {c1["id"], c2["id"]}
res = X.rehearsal_finish([{"question_id": c["id"], "mark": i % 3} for i, c in enumerate(s["cards"])] + [{"question_id": "nope", "mark": 2}], s["name"], 200, D(0))
json.dumps(res); assert res["ok"] and snap(u) == full, "a rehearsal never moves a card"
assert not X.rehearsal_finish([], "x", 1, D(0))["ok"]
past = X.rehearsal_menu()["past"]; assert len(past) == 1 and past[0]["asked"] == 5 and past[0]["knew"] == 1 and past[0]["partly"] == 2, past
json.dumps(S.get_home(D(0))); json.dumps(S.get_profile(D(0)))
assert X.rehearsal_repeat([c3["id"]], D(0))["cards"] == 1 and snap(u) != full
Lifetime.unlocked = lambda user: user is not None
assert len(X.rehearsal_start(20)["cards"]) == 20
Lifetime.unlocked = lambda user: False

# listening and printing: free sizes, then all
l = X.listen_cards(None, D(0)); json.dumps(l); assert len(l["cards"]) == 5 and not l["paid"]
p = X.print_cards(mod["id"]); json.dumps(p); assert len(p["cards"]) == 8 and p["total"] == n
Lifetime.unlocked = lambda user: user is not None
assert len(X.listen_cards(None, D(0))["cards"]) == 40 and len(X.print_cards(mod["id"])["cards"]) == n
assert X.module_id("39") == mod["id"] and X.module_id("x") is None and X.module_id(12345) is None

# a guest gets the same, kept in the session only
S.start_guest(D(0)); rows = len(T.card_state.rows), len(T.sessions.rows)
gs = X.guest_rehearsal_start(5); assert gs["ok"] and X.guest_rehearsal_start(10)["locked"]
assert X.guest_rehearsal_finish([{"question_id": gs["cards"][0]["id"], "mark": 2}], "x", 30, D(0))["ok"]
assert len(X.guest_rehearsal_menu()["past"]) == 1
S.guest_rate_card(c1["id"], True, D(0)); assert S.guest_undo_rating(c1["id"])["ok"]
json.dumps(S.guest_get_home(D(0))); assert X.guest_listen_cards()["ok"] and X.guest_print_cards(mod["id"])["ok"]
assert (len(T.card_state.rows), len(T.sessions.rows)) == rows, "nothing of a guest is stored"
S.end_guest()

# public pages
o = "https://example.com"
idx = P.index_html(o); col = T.collections.get(position=39); page = P.module_html(o, col)
assert "/learn/39-first-week-basics" in idx and page.count("<details>") == 5 and "#try/39" in page and "unofficial" in page.lower()
assert "/learn/39-first-week-basics" in seo_routes.sitemap_xml(o)
assert P._find("39-anything") is col and P._find("2-x") is None and P._find("../x") is None
print("ALL OK")
