"""The paywall of the recorded lessons (server_code/Recordings.py). Same file in every course app (new-dawn/kit/voice).

    python tools/testing/test_recordings.py      -> prints ALL OK, or the first failure
"""
import datetime as dt
import importlib
import os
import pathlib
import re
import shutil
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
_tmp = pathlib.Path(tempfile.mkdtemp())
shutil.copytree(PROJECT / "server_code", _tmp / "app")
(_tmp / "app" / "__init__.py").write_text("")
os.environ["ANVIL_APP_YAML"] = str(PROJECT / "anvil.yaml")
sys.path[:0] = [str(HERE / "mock"), str(_tmp)]
import anvil.server  # noqa: E402
import anvil.users  # noqa: E402
from anvil.tables import app_tables as T  # noqa: E402

R = importlib.import_module("app.Recordings")
L, D = R.Lifetime, R.D
SECRET: dict = {}
L._secret = lambda name: SECRET.get(name, "")
D.also = lambda user: False   # who else may listen is the app's own rule: tested on its own at the end
KEY = "ab" * 32
now = dt.datetime.now(dt.timezone.utc)


def as_user(row):
    anvil.users.CURRENT[0] = row
    if hasattr(anvil.server.session, "use"):
        anvil.server.session.use(row.get_id() if row is not None else None)


def person(email, **more):
    return T.users.add_row(email=email, signed_up=now, **more)


def buy(user, status):
    return T.lifetime_purchases.add_row(user=user, email=user["email"], status=status, amount=0, currency="", session=None,
                                        payment_intent=None, created=now, updated=now, note=None)


free = next(r for r in R.ROWS if r["free"])
paid = next(r for r in R.ROWS if not r["free"])


def plays(r):
    a = R.recording_link(r["id"])
    return bool(a["ok"] and a["url"])


def locked(who):
    assert plays(free), who + ": the sample plays"
    a = R.recording_link(paid["id"])
    assert not a["ok"] and a.get("locked") and "url" not in a, (who, a)
    d = R.recordings_all()
    assert not d["access"] and all(x["open"] == x["free"] for x in d["rows"]), who
    assert "file" not in d["rows"][0], "file names stay on the server"


# the data itself
assert len(R.AT) == len(R.ROWS) > 5 and all(re.fullmatch(r"[A-Za-z0-9_-]+-[0-9a-f]{8}", r["file"]) for r in R.ROWS)
assert 1 <= len([r for r in R.ROWS if r["free"]]) <= 2

# without the App Secret nothing plays, not even for an admin
admin, ann = person("admin@example.com", is_admin=True), person("ann@example.com")
as_user(admin)
assert not R.recording_link(paid["id"])["ok"] and not R.recordings_all()["ready"]
SECRET["voice_key"] = "https://%s@voice.example.workers.dev" % KEY

# before Stripe is connected: locked for everyone but admins (this is the point of the gate)
as_user(None)
locked("guest, no Stripe key")
as_user(ann)
locked("member, no Stripe key")
assert R.recordings_all()["sale"] is False
as_user(admin)
assert plays(paid)

# the link is signed the way the Worker checks it, for this file only, for a few hours
u = R.recording_link(paid["id"])["url"]
m = re.fullmatch(r"https://voice\.example\.workers\.dev/(\w+/[\w-]+\.mp3)\?exp=(\d+)&sig=([0-9a-f]{64})", u)
assert m and m[1] == "%s/%s.mp3" % (D.COURSE, paid["file"]) and m[3] == R.sign(KEY, m[1], m[2])
assert 0 < int(m[2]) - time.time() <= R.LINK_HOURS * 3600 + 5
assert not R.recording_link("nope")["ok"] and not R.recording_link(None)["ok"] and not R.recording_link({"a": 1})["ok"]

# with Stripe connected: a purchase opens them, a cancelled or refunded one doesn't
SECRET["stripe_secret_key"] = "sk_test_abc"
as_user(None)
locked("guest")
as_user(ann)
locked("member")
assert R.recordings_all()["sale"] is True
row = buy(ann, "held")
assert plays(paid), "bought, being checked"
for status, opens in (("paid", True), ("refunded", False), ("cancelled", False), ("granted", True), ("revoked", False)):
    row["status"] = status
    assert plays(paid) is opens, status
as_user(person("bob@example.com"))
locked("someone else")

# an account from before the payments keeps nothing here: the recordings were never free
SECRET["stripe_secret_key"] = "sk_live_abc"
as_user(T.users.add_row(email="old@example.com", signed_up=now - dt.timedelta(days=400)))
locked("old account")

# free access given before Stripe is connected works too
SECRET.pop("stripe_secret_key")
row["status"] = "granted"
as_user(ann)
assert plays(paid)
as_user(person("eve@example.com"))
D.also = lambda user: user is not None and user["email"] == "eve@example.com"
assert plays(paid), "the app's own rule (partner, kitchen, team)"
D.also = lambda user: False

# pages find their recordings; unknown pages find nothing
with_page = next((r for r in R.ROWS if r["page"]), None)
if with_page:
    assert with_page["id"] in [x["id"] for x in R.recordings_page(with_page["page"])["rows"]]
assert R.recordings_page("no-such-page/1") == {"rows": []} and R.recordings_page(None) == {"rows": []}
print("ALL OK")
