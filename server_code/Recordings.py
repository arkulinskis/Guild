"""The recorded lessons: who may listen, and the signed links that play them (one shared file, APP_MAKER/new-dawn/kit/voice).

The mp3 files sit in a PRIVATE Cloudflare bucket behind a Worker that refuses every request without a link signed here
(APP_MAKER/media/voice). What this app has: recordings_data.py (made by voice_rollout.py, never edited by hand).

    THE PAYWALL IS ALWAYS UP. Other paid features are free until the Stripe key is set (Lifetime.gate_on); recordings are not:
    without a purchase only the free samples play, and until the key is set the page says they go on sale soon.
    Who may listen: admins, people whose lifetime purchase is active (also "Give free" in Admin, Lifetime sales), and whoever
    recordings_data.also(user) names (a partner, a kitchen, a team seat). Only Admin's own "keep the app free" switch, with a
    Stripe key in place, opens them to every signed-in person.

App Secret `voice_key` = https://<key>@yourupskill-voice.<subdomain>.workers.dev (the same value in every course app; it is in
~/.yourupskill/voice_key.txt on the PC). Without it nothing plays, and the pages say so to admins.
"""
import hashlib
import hmac
import re
import time

import anvil.server
import anvil.users
from anvil.tables import app_tables

from . import Lifetime
from . import recordings_data as D

LINK_HOURS = 6   # long enough for a paused lesson; the player asks for a new link when one runs out
FIELDS = ("id", "file", "group", "title", "lang", "secs", "free", "page")
ROWS: list = [dict(zip(FIELDS, t)) for t in D.TRACKS]
AT: dict = {r["id"]: i for i, r in enumerate(ROWS)}


def _key():
    """(address of the Worker, signing key), or None while the App Secret is missing or malformed."""
    m = re.match(r"^https://([0-9a-f]{64})@([\w.-]+)/?$", Lifetime._secret("voice_key"))
    return ("https://" + m.group(2), m.group(1)) if m else None


def sign(key, path, exp):
    return hmac.new(key.encode("utf-8"), "\n".join(["GET", path, str(exp)]).encode("utf-8"), hashlib.sha256).hexdigest()


def may_listen(user):
    """Everything, or only the samples? Never True just because payments are not set up yet."""
    if user is None:
        return False
    if Lifetime.C.is_admin(user):
        return True
    s = Lifetime.settings()
    if s["off"] and Lifetime.stripe_key():
        return True
    if any(Lifetime._active(r, s) for r in app_tables.lifetime_purchases.search(user=user)):
        return True
    return bool(D.also(user))


def _public(r, access):
    return {"id": r["id"], "title": r["title"], "group": D.GROUPS[r["group"]], "lang": r["lang"], "secs": r["secs"],
            "free": bool(r["free"]), "open": bool(access or r["free"])}


def _frame(user, access):
    """What every page needs around the rows: is it for sale, at what price, how much there is."""
    s = Lifetime.settings()
    return {"access": access, "sale": Lifetime.gate_on(s), "price": s["price"], "currency": s["currency"].upper(),
            "ready": _key() is not None, "admin": Lifetime.C.is_admin(user), "count": len(ROWS),
            "minutes": int(round(sum(r["secs"] for r in ROWS) / 60.0))}


@anvil.server.callable
def recordings_page(page):
    """The recordings that belong to one page of the app: its address without the #, or the name the page gave itself."""
    user = anvil.users.get_user()
    page, rows = str(page or "")[:200], []
    parts = page.split("/")
    for want in dict.fromkeys([page, "/".join(parts[:2]), parts[0]]):   # "playbook/laer", else what "playbook" itself has
        rows = [r for r in ROWS if want and r["page"] == want]
        if rows:
            break
    if not rows:
        return {"rows": []}
    access = may_listen(user)
    return dict(_frame(user, access), rows=[_public(r, access) for r in rows])


@anvil.server.callable
def recordings_all():
    user = anvil.users.get_user()
    access = may_listen(user)
    return dict(_frame(user, access), rows=[_public(r, access) for r in ROWS], groups=list(D.GROUPS))


@anvil.server.callable
def recording_link(rec_id):
    """A link that plays one recording for a few hours, and what comes before and after it in the same part of the course."""
    i = AT.get(str(rec_id or "")[:200])
    if i is None:
        return Lifetime.C.fail("That recording isn't here any more. Reload the page.")
    r = ROWS[i]
    access = may_listen(anvil.users.get_user())
    if not (access or r["free"]):
        return dict(Lifetime.C.fail("This recording comes with lifetime access."), locked=True)
    k = _key()
    if k is None:
        print("Recordings: the App Secret voice_key is missing or not in the form https://<key>@<worker address>")
        return Lifetime.C.fail("The recordings aren't switched on yet.")
    path, exp = "%s/%s.mp3" % (D.COURSE, r["file"]), int(time.time()) + LINK_HOURS * 3600

    def beside(j):   # playing on stops at the end of a group, and before anything the listener can't open
        return ROWS[j]["id"] if 0 <= j < len(ROWS) and ROWS[j]["group"] == r["group"] and (access or ROWS[j]["free"]) else None
    return Lifetime.C.ok(url="%s/%s?exp=%d&sig=%s" % (k[0], path, exp, sign(k[1], path, exp)), id=r["id"], title=r["title"],
                         group=D.GROUPS[r["group"]], lang=r["lang"], secs=r["secs"], free=bool(r["free"]),
                         next=beside(i + 1), prev=beside(i - 1))
