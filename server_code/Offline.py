# Offline: the copy a member keeps on a device (cards, their own progress) and the answers that come back from it.
#
# Every answer of a signed-in learner is first written down on the device and then sent here, with or without a signal
# before that (client_code/offline.py). So there is one way in, offline_sync, and it has to be exact:
#   * The same answer sent twice counts once: each has an id (kept in the card's history) and a running number per device
#     (offline_devices.last_seq).
#   * Answers from two devices end up in the order they were given: boxes.add puts each at its own time and works the box
#     out again from there.
#   * A session done without a signal counts for the day it was done (QuizService._finish_session, late).
#   * Everything of one call happens in one transaction, and one learner's saves go one after another (Q._lock).
# Only for signed-in members and only for their own progress. Numbers and texts from the browser are capped before use.
import hashlib
from datetime import date, datetime, timedelta, timezone

import anvil.server
import anvil.tables as tables
from anvil.tables import app_tables

from . import CardCare
from . import QuizService as Q

BATCH = 60                  # answers taken in one call (the browser sends the next ones after it)
SESSION_CARDS = 300         # ratings kept from one finished session
OLDEST_DAYS = 400           # an answer older than this is taken as this old
MAX_SEQ = 2 ** 40
DEVICES = 20                # devices remembered per learner
CLOCK_SLACK = 120           # seconds a device's clock may be off before its times are corrected
WAITING = "Offline study is still being set up. Your answers are saved as usual while you have a signal."


def _when(value):
    """A time from the browser (ISO, UTC) or None."""
    try:
        d = datetime.fromisoformat(str(value)[:40].replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError, OverflowError):
        return None


def _times(e, offset, now):
    """(time, the learner's own date) of an answer, corrected when the device's clock is wrong and never in the future."""
    at = _when(e.get("at"))
    try:
        day = date.fromisoformat(str(e.get("day"))[:10])
    except ValueError:
        day = None
    try:
        at = min(max(at + offset, now - timedelta(days=OLDEST_DAYS)), now) if at else now
    except OverflowError:
        at = now
    if day is not None and abs(offset) > timedelta(hours=12):
        try:
            day += timedelta(days=int(round(offset.total_seconds() / 86400.0)))
        except OverflowError:
            day = None
    if day is None or abs((day - at.date()).days) > 1:
        day = at.date()
    return at, day


def _device(user, device):
    row = app_tables.offline_devices.get(user=user, device=device)
    if row is None:
        mine = sorted(app_tables.offline_devices.search(user=user), key=lambda r: r["synced"])
        for old in mine[:max(0, len(mine) - DEVICES + 1)]:
            old.delete()
        row = app_tables.offline_devices.add_row(user=user, device=device, last_seq=0, synced=Q._now(), created=Q._now())
    return row


def _question(card):
    if not isinstance(card, str) or len(card) > 60:
        return None
    try:
        return app_tables.questions.get_by_id(card)
    except tables.TransactionConflict:
        raise
    except Exception:  # not an id at all
        return None


def _state_out(row):
    return Q._vec(row) + [(Q._col(row, "history") or {}).get("f")]


def _take(user, e, at, day, out):
    """One thing the device wrote down: a rating, an undo, a finished session or an error report."""
    kind = e.get("k")
    if kind == "session":
        ratings = [{"question_id": r["question_id"], "knew": bool(r.get("knew")), "first": bool(r.get("first"))}
                   for r in (e.get("ratings") if isinstance(e.get("ratings"), list) else [])[:SESSION_CARDS]
                   if isinstance(r, dict) and isinstance(r.get("question_id"), str) and len(r["question_id"]) <= 60]
        quiz, module = e.get("quiz_id"), e.get("collection_id")
        try:
            quiz = quiz if quiz and app_tables.quizzes.get_by_id(quiz) is not None else None
            module = module if module and app_tables.collections.get_by_id(module) is not None else None
        except tables.TransactionConflict:
            raise
        except Exception:
            quiz = module = None
        sid = Q._rid(e.get("id"))
        res = Q._finish_session(user, quiz, ratings, None, module,
                                e.get("kind") if e.get("kind") in Q.STUDY_KINDS else None, sid=sid, late=(day, at))
        if sid:
            out["sessions"][sid] = res
        return
    q = _question(e.get("card"))
    if q is None:  # an admin removed the card meanwhile: nothing left to save it on
        out["gone"] += 1
        return
    row = app_tables.card_state.get(user=user, question=q)
    rid = Q._rid(e.get("id"))
    if kind == "rate" and rid:
        Q._apply(user, q, row, [Q._stamp(at), day.isoformat(), e.get("knew") is True, e.get("due") is not False, rid])
    elif kind == "undo" and rid and row is not None:
        res = Q.boxes.remove(Q._col(row, "history"), rid)
        if res is not None and res[0] is None:
            row.delete()
        elif res is not None:
            Q._put(row, *res)
    elif kind == "report":
        CardCare.report(user, q, e.get("reason"), e.get("lang"))
        return
    out["touched"].add(q.get_id())


@tables.in_transaction
def _sync(user, device, events, offset, now, today):
    Q._lock(user)
    dev = _device(user, device)
    last = dev["last_seq"] or 0
    out = {"touched": set(), "sessions": {}, "gone": 0}
    for e in events:
        if e["seq"] <= last:
            continue  # came through before; only the answer to it got lost
        at, day = _times(e, offset, now)
        try:
            _take(user, e, at, day, out)
        except (TypeError, ValueError, KeyError, AttributeError, IndexError) as x:
            # One entry that makes no sense must not hold back every answer behind it for ever. Anything else (no database,
            # two saves at once) still stops the whole call, and the device sends it all again.
            print("offline_sync skipped %r: %r" % (e.get("k"), x))
            out["gone"] += 1
        last = e["seq"]
    dev.update(last_seq=last, synced=now)
    states = {}
    for card in out["touched"]:
        row = app_tables.card_state.get(user=user, question=app_tables.questions.get_by_id(card))
        states[card] = _state_out(row) if row is not None else None
    return {"ok": True, "done": last, "states": states, "sessions": out["sessions"], "gone": out["gone"],
            "me": Q._me_dict(user, today)}


@anvil.server.callable(require_user=True)
def offline_sync(device, events, clock=None, today=None):
    """Answers written down on a device, oldest first: [{seq, k, id, at, day, ...}]. done = the last number taken: the device
    may forget everything up to there. clock = the device's own time now, to correct a wrong clock."""
    user = Q._user()
    if not Q._offline_ready():
        return {"ok": False, "waiting": True, "error": WAITING}
    if Q._rid(device) is None or not isinstance(events, list):
        return {"ok": False, "error": "That didn't look like answers from this app."}
    clean = [e for e in events[:BATCH] if isinstance(e, dict) and type(e.get("seq")) in (int, float)
             and 0 < e["seq"] < MAX_SEQ]
    clean.sort(key=lambda e: e["seq"])
    now, theirs = Q._now(), _when(clock)
    offset = (now - theirs) if theirs else timedelta(0)
    if abs(offset) <= timedelta(seconds=CLOCK_SLACK):
        offset = timedelta(0)
    return _sync(user, device, clean, offset, now, Q._client_today(today))


@anvil.server.callable(require_user=True)
def offline_index(today=None):
    """What a device needs besides the cards: the list of modules, this learner's own card states, plan and header."""
    user, today = Q._user(), Q._client_today(today)
    if not Q._offline_ready():
        return {"ok": False, "waiting": True, "error": WAITING}
    quizzes = Q._published_quizzes()
    states = Q._states(user)
    plan, _ = Q._plan(user)
    order = [q.get_id() for q in Q._track_quizzes(quizzes, plan["track"])] if plan else []
    mods, seen = [], {}
    for q in quizzes:
        col = q["collection"]
        m = seen.get(col.get_id())
        if m is None:
            m = seen[col.get_id()] = {"id": col.get_id(), "number": col["position"] or 0, "title": col["title"], "cards": 0}
            mods.append(m)
        m["cards"] += q["card_count"] or 0
    return {"ok": True, "me": Q._me_dict(user, today), "modules": mods,
            "states": {i: _state_out(s) for i, s in states.items()},
            "plan": dict(plan, title=Q._track(plan["track"])["title"], order=order) if plan else None}


@anvil.server.callable(require_user=True)
def offline_module(module, stamp=None):
    """Every card of one module, unless the device already has it like this (stamp)."""
    Q._user()
    col = app_tables.collections.get_by_id(module) if isinstance(module, str) and len(module) <= 60 else None
    if col is None or not col["published"]:
        return {"ok": True, "gone": True}
    parts, sig = [], [col["title"], str(col["position"])]
    for qz in app_tables.quizzes.search(tables.order_by("position"), collection=col, published=True):
        rows = list(app_tables.questions.search(tables.order_by("position"), quiz=qz))
        cards = [{k: c[k] for k in ("id", "text", "answer", "explanation", "concept", "fr") if k in c}
                 for c in Q._cards_out(rows, {}, [qz], None, Q._now().date())]
        parts.append({"id": qz.get_id(), "title": qz["title"], "description": qz["description"] or "",
                      "source": qz["source"] if str(qz["source"] or "").startswith("http") else "", "cards": cards})
        sig.append(repr(parts[-1]))
    now = hashlib.sha256("\n".join(sig).encode("utf-8")).hexdigest()[:16]
    if stamp == now:
        return {"ok": True, "same": True, "stamp": now}
    return {"ok": True, "stamp": now, "id": col.get_id(), "number": col["position"] or 0, "title": col["title"], "parts": parts}


@anvil.server.callable(require_user=True)
def offline_forget(device):
    """This device's copy was cleared (sign-out): its running number isn't needed any more."""
    user = Q._user()
    if Q._offline_ready() and Q._rid(device):
        row = app_tables.offline_devices.get(user=user, device=device)
        if row is not None:
            row.delete()
    return {"ok": True}
