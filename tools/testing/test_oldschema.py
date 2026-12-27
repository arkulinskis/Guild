"""The time between publishing and accepting Anvil's Schema Mismatch: the new code on a database without its new tables and
columns. Everything learners had must work, and what is new must say politely that it isn't there yet.

    python tools/testing/test_oldschema.py          -> ends with ALL OK
"""
import datetime as dt
import os, pathlib, shutil, sys, tempfile

import yaml

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
NEW_TABLES = {"app_settings", "lifetime_purchases", "offline_devices", "card_reports", "card_fr", "partner_links", "tips"}
NEW_COLUMNS = {"card_state": {"history"}, "plans": {"max_new"}, "sessions": {"sid", "day"}}

_tmp = pathlib.Path(tempfile.mkdtemp())
shutil.copytree(PROJECT / "server_code", _tmp / "app")
for _m in ("boxes.py", "tipcheck.py"):
    shutil.copy(PROJECT / "client_code" / _m, _tmp / "app")
(_tmp / "app" / "__init__.py").write_text("")
conf = yaml.safe_load((PROJECT / "anvil.yaml").read_text(encoding="utf-8"))
schema = conf["db_schema"]
for name in NEW_TABLES:
    del schema[name]
for name, cols in NEW_COLUMNS.items():
    schema[name]["columns"] = [c for c in schema[name]["columns"] if c["name"] not in cols]
(_tmp / "anvil.yaml").write_text(yaml.safe_dump(conf, allow_unicode=True), encoding="utf-8")
os.environ["ANVIL_APP_YAML"] = str(_tmp / "anvil.yaml")
sys.path[:0] = [str(HERE / "mock"), str(_tmp)]
import anvil.secrets, anvil.server, anvil.users
anvil.secrets.SECRETS["admin_emails"] = "admin@example.com"
from anvil.tables import app_tables as T
from app import QuizService as S, Offline as O, Partner as P, CardCare as C, StarterModule as M

UTC = dt.datetime.now(dt.timezone.utc).date()
D = lambda n: (UTC + dt.timedelta(days=n)).isoformat()
now = dt.datetime.now(dt.timezone.utc)
mk = lambda name: T.users.add_row(email=name + "@example.com", signed_up=now)
me = lambda who: anvil.users.CURRENT.__setitem__(0, who)
assert not hasattr(T, "tips") or not S._has("tips"), "the old database has no new tables"

admin = mk("admin"); me(admin)
S.get_me(D(0)); S.seed_demo(); M.add_starter_module()
u = mk("old"); me(u)
m = S.get_me(D(0))
assert not m.get("offline"), "answers go the plain way until the tables are there"
q = T.questions.search()[0]
T.card_state.add_row(user=u, question=q, quiz=q["quiz"], box=4, due=UTC, reviews=9, lapses=1, last_reviewed=now - dt.timedelta(days=16))
u.update(xp=300, streak=6, last_active=UTC - dt.timedelta(days=1))
h = S.get_home(D(0)); assert h["collections"], sorted(h)
S.save_plan("joining", D(40), None, D(0), 30)
h = S.get_home(D(0)); assert h["plan"]
r = S.rate_card(q.get_id(), True, D(0), "abcdef1", True); assert (r["box"], r["due"]) == (5, D(35)), r
S.undo_rating(q.get_id(), "abcdef1")
row = T.card_state.get(user=u, question=q); assert (row["box"], row["reviews"], row["lapses"]) == (4, 9, 1), "undo puts it back"
S.rate_card(q.get_id(), True, D(0), "abcdef2", True)
f = S.finish_session(q["quiz"].get_id(), [{"question_id": q.get_id(), "knew": True}], D(0), None, None, "sabcdef1"); assert f.get("ok", True) and u["streak"] == 7, f
for mode in ("due", "all", "tough", "weak", "today"):
    S.get_study(None, mode, D(0))
S.get_study(q["quiz"].get_id(), "due", D(0)); S.get_collection(q["quiz"]["collection"].get_id(), D(0)); S.get_profile(D(0))
res = O.offline_sync("dabc", [], None, D(0)); assert not res["ok"], res
assert not O.offline_index(D(0))["ok"]
assert P.partner_menu()["ready"] is False and not P.partner_create("Al", None, 6)["ok"]
assert P.partner_open("A" * 12)["ok"] is False or P.partner_open("A" * 12).get("gone")
assert C.tips_page() == {"tips": [], "open": False} or C.tips_page()["open"] is False
for call in (lambda: C.report_card(q.get_id(), "wrong", "en"), lambda: C.tip_suggest("Drink water with every meal and sleep early.", "fit")):
    x = call(); assert not x["ok"] and x["error"], x
me(admin)
C.admin_care()
for call in (C.admin_reports, C.admin_tips, lambda: C.admin_french(None, "all")):
    call()
me(None)
S.start_guest(D(0)); S.guest_get_home(D(0)); S.guest_rate_card(q.get_id(), True, D(0)); S.guest_finish_session(q["quiz"].get_id(), [{"question_id": q.get_id(), "knew": True}], D(0))
g = mk("fromguest"); me(g); S.get_me(D(0)); S.claim_guest(D(0)); assert T.card_state.get(user=g, question=q)["box"] == 1
print("ALL OK")
