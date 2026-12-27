# Partner: two people quiz each other with the same small deck, out loud, side by side or on the phone. A member makes a
# link; whoever opens it first takes the second seat (no account needed). They take turns: one sees the answer and marks
# what the other one said. Only first names or initials, no messages, nothing about where, which unit or when.
# A link lives for a week, closes with one tap, and closing or running out wipes the names and marks.
import hashlib
import random
import re
import secrets
from datetime import timedelta

import anvil.server
import anvil.tables as tables
import anvil.users
from anvil.tables import app_tables

from . import QuizService as Q
from . import StudyExtras

DAYS, OPEN_MAX, SIZES = 7, 5, (6, 10, 20)
NAME = re.compile(r"[^\W\d_][^\W\d_ .'-]{0,11}(?: [^\W\d_]\.?)?")
GONE = {"ok": False, "gone": True, "error": "This link has ended. Ask your partner for a new one, or make one yourself."}
SETTING_UP = {"ok": False, "error": "Study partner links are still being set up. Please try again later."}


def _hash(token):
    return hashlib.sha256(str(token)[:80].encode("utf-8")).hexdigest()


def _name(value):
    v = " ".join(str(value or "")[:40].split())
    return v if len(v) <= 12 and NAME.fullmatch(v) else None


def _wipe(row, status):
    row.update(status=status, name_a=None, name_b=None, marks=[], seat_a=None, seat_b=None, version=(row["version"] or 0) + 1)


def _live(code):
    """The link's row while it is open. One that ran out is wiped here (there is no job in the background)."""
    if not isinstance(code, str) or not re.fullmatch(r"[A-Za-z0-9]{12}", code) or not Q._has("partner_links"):
        return None
    row = app_tables.partner_links.get(code=code)
    if row is None or row["status"] == "closed":
        return None
    if row["expires"] <= Q._now():
        _wipe(row, "closed")
        return None
    return row


def _seat(row, token):
    """"a", "b" or None. The account that made the link always has seat a."""
    if token:
        h = _hash(token)
        for s in ("a", "b"):
            if row["seat_" + s] and secrets.compare_digest(row["seat_" + s], h):
                return s
    user = anvil.users.get_user()
    return "a" if user is not None and row["owner"] == user else None


def _view(row, seat, since=None):
    version = row["version"] or 0
    if since is not None and since == version:
        return {"ok": True, "same": True}
    cards, marks, pos = row["cards"] or [], row["marks"] or [], row["pos"] or 0
    out = {"ok": True, "version": version, "seat": seat, "title": row["title"], "size": len(cards), "pos": pos,
           "name_a": row["name_a"], "name_b": row["name_b"], "expires": Q._iso(row["expires"]), "marks": marks if seat else []}
    if not seat:
        out["status"] = "full" if row["seat_b"] else "open"
        return out
    if not row["seat_b"]:
        out["status"] = "waiting"
        return out
    ids = cards[:pos + 1] if pos < len(cards) else cards
    asker = "a" if pos % 2 == 0 else "b"
    out["status"] = "playing" if pos < len(cards) else "done"
    if out["status"] == "playing":
        out["asker"] = asker
        card = app_tables.questions.get_by_id(ids[-1])
        if card is not None:
            out["card"] = {"id": card.get_id(), "text": card["text"]}
            if seat == asker:  # the one who answers never gets the answer before it was marked
                out["card"].update(answer=card["answer"] or "", explanation=card["explanation"] or "")
        else:
            out["card"] = {"id": ids[-1], "text": "This card was removed. Mark it as known to go on.", "answer": ""}
    if pos:
        before = app_tables.questions.get_by_id(cards[pos - 1])
        out["last"] = {"text": before["text"], "answer": before["answer"] or "", "mark": marks[pos - 1]} if before is not None else None
    if out["status"] == "done":
        out["missed"] = []
        for i, c in enumerate(cards):
            answered_by = "b" if i % 2 == 0 else "a"
            if answered_by == seat and marks[i] < 2:
                row_c = app_tables.questions.get_by_id(c)
                if row_c is not None:
                    out["missed"].append({"id": c, "text": row_c["text"], "answer": row_c["answer"] or "", "mark": marks[i]})
    return out


@anvil.server.callable(require_user=True)
def partner_menu():
    """This member's open links, and what a deck can be made from."""
    user = Q._user()
    if not Q._has("partner_links"):
        return {"ok": True, "ready": False, "links": [], "modules": []}
    now, links = Q._now(), []
    for n, row in enumerate(app_tables.partner_links.search(tables.order_by("expires"))):  # anybody's links that ran out go now
        if n >= 20 or row["expires"] > now:
            break
        try:
            row.delete()
        except Exception as e:  # someone else's visit was a moment faster
            print("partner_menu: %r" % (e,))
    for row in app_tables.partner_links.search(tables.order_by("created", ascending=False), owner=user):
        if row["status"] == "closed" or row["expires"] <= now:
            row.delete()  # ended: nothing of it is kept
        else:
            links.append({"code": row["code"], "title": row["title"], "name_b": row["name_b"], "pos": row["pos"] or 0,
                          "size": len(row["cards"] or []), "expires": Q._iso(row["expires"])})
    mods = [{"id": c.get_id(), "number": c["position"] or 0, "title": c["title"]}
            for c in app_tables.collections.search(tables.order_by("position"), published=True)]
    return {"ok": True, "ready": True, "links": links, "modules": mods, "sizes": list(SIZES)}


@tables.in_transaction
def _create(user, name, title, ids):
    Q._lock(user)
    if sum(1 for r in app_tables.partner_links.search(owner=user) if r["status"] != "closed" and r["expires"] > Q._now()) >= OPEN_MAX:
        return {"ok": False, "error": "You have %d open links. Close one first." % OPEN_MAX}
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"
    code, token = "".join(secrets.choice(alphabet) for _ in range(12)), secrets.token_urlsafe(18)
    now = Q._now()
    app_tables.partner_links.add_row(code=code, owner=user, title=title[:120], cards=ids, pos=0, marks=[], name_a=name, seat_a=_hash(token),
                                     status="open", created=now, expires=now + timedelta(days=DAYS), version=1)
    return {"ok": True, "code": code, "seat": token}


@anvil.server.callable(require_user=True)
def partner_create(name, module=None, size=10):
    """A new link: a small random deck from one module, or from the learner's own track."""
    user = Q._user()
    if not Q._has("partner_links"):
        return SETTING_UP
    name = _name(name)
    if not name:
        return {"ok": False, "error": "Use a first name or initials: letters only, up to 12."}
    if size not in SIZES:
        return {"ok": False, "error": "Please choose how many cards."}
    try:
        title, cards, _ = StudyExtras._pick(user, module if isinstance(module, str) and module else None, size, False)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    ids = [c["id"] for c in cards]
    random.shuffle(ids)
    ids = ids[:len(ids) // 2 * 2]  # as many questions for each
    if len(ids) < 2:
        return {"ok": False, "error": "There aren't enough cards here yet."}
    return _create(user, name, title, ids)


@anvil.server.callable
@tables.in_transaction
def partner_open(code, seat=None, since=None):
    """What this seat may see right now. Somebody without a seat only sees the deck's title and the first name."""
    row = _live(code)
    return _view(row, _seat(row, seat), since) if row is not None else GONE


@anvil.server.callable
@tables.in_transaction
def partner_join(code, name):
    row = _live(code)
    if row is None:
        return GONE
    if row["seat_b"]:
        return {"ok": False, "error": "Two people are already using this link."}
    name = _name(name)
    if not name:
        return {"ok": False, "error": "Use a first name or initials: letters only, up to 12."}
    token = secrets.token_urlsafe(18)
    row.update(seat_b=_hash(token), name_b=name, version=(row["version"] or 0) + 1)
    return dict(_view(row, "b"), token=token)


@anvil.server.callable
@tables.in_transaction
def partner_mark(code, seat, pos, mark):
    """The one who asks marks what was said: 0 missed, 1 partly, 2 knew it. A second tap for the same card changes nothing."""
    row = _live(code)
    if row is None:
        return GONE
    who = _seat(row, seat)
    if who is None:
        return {"ok": False, "error": "This link belongs to two other people."}
    now = row["pos"] or 0
    cards = row["cards"] or []
    if type(pos) is int and pos == now and pos < len(cards) and row["seat_b"] and mark in (0, 1, 2) and type(mark) is int \
            and who == ("a" if pos % 2 == 0 else "b"):
        row.update(pos=now + 1, marks=list(row["marks"] or []) + [mark], version=(row["version"] or 0) + 1)
    return _view(row, who)


@anvil.server.callable
@tables.in_transaction
def partner_close(code, seat=None):
    """Either of the two can end it. Names and marks are wiped at once."""
    row = _live(code)
    if row is None:
        return {"ok": True}
    if _seat(row, seat) is None:
        return {"ok": False, "error": "This link belongs to two other people."}
    _wipe(row, "closed")
    return {"ok": True}
