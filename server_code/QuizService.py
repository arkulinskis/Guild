# QuizService — Server Module (Anvil IDE: Server Code → + Add Server Module → "QuizService").
# All Data Table access happens here, so every table can stay "No access" for client code.
#
# Active recall with spaced repetition (Leitner boxes):
#   every card a user has seen has a row in card_state with a box number and a due date.
#   "Got it"         → box + 1, due again after BOX_INTERVALS[box] days
#   "Still learning" → box 0, due today (stays in circulation)
import hashlib
import json
import math
import re
import secrets
from datetime import date, datetime, timedelta, timezone

import anvil.server
import anvil.users
import anvil.tables as tables
from anvil.tables import app_tables, TransactionConflict

from . import boxes
from .DemoData import DEMO_QUIZZES

# Navy, Canada red, army olive, air force blue, khaki, slate, sea green, maroon
AVATAR_COLORS = ["#2e4a70", "#c8102e", "#556b2f", "#3b6ea5", "#8a7a4f", "#5c6470", "#2f7a78", "#7a2e3b"]
COLLECTION_COLORS = ["#2e4a70", "#556b2f", "#c8102e", "#3b6ea5", "#8a7a4f", "#5c6470"]
BOX_INTERVALS = boxes.INTERVALS          # days until due again, by box after "Got it" (shared with the browser: boxes.py)
MASTERED_BOX = 4                          # survived a 7-day gap → counts as mastered
SESSION_LIMIT = 50                        # most cards in one study session
XP_PER_REVIEW = 2
XP_PER_GOT_IT = 3
HISTORY_LIMIT = 30
SHIELD_MAX = 2                            # streak shields held at most (Comeback kit)
SHIELD_EVERY = 7                          # a shield for every 7 days in a row
GUEST_CARD_CAP = 3000                     # most guest cards claim_guest moves into an account
GUEST_SESSION_CAP = 30                    # most guest sessions it moves

# Mission plan tracks: module numbers (collections.position) in study order; missing numbers are skipped.
TRACKS = [
    {"key": "basics", "title": "First week basics",
     "who": "A short start: the phonetic alphabet, the 24-hour clock, the ethos, who leads the CAF, then the ranks.",
     "modules": [39, 16]},
    {"key": "joining", "title": "Joining soon",
     "who": "Applicants and new recruits: joining and BMQ, ranks, abbreviations, the services, the ethos, military law and slang before the interview and BMQ.",
     "modules": [31, 16, 10, 1, 33, 34, 35, 36, 8, 32, 17, 37, 38, 4, 5, 7, 20]},
    {"key": "officer", "title": "Officer & planning",
     "who": "Officer candidates and serving members: doctrine, the planning process, military justice, operations and how the Army thinks.",
     "modules": [8, 13, 9, 14, 32, 37, 11, 2, 15, 33, 34, 25, 26]},
    {"key": "policy", "title": "Defence policy & news",
     "who": "People who follow defence: policy, budgets, current operations, NATO in Latvia, reviews and reports.",
     "modules": [4, 37, 3, 12, 5, 20, 35, 19, 7, 18, 30, 28, 29, 27]},
    {"key": "history", "title": "History & reading",
     "who": "Readers: Canada's wars and missions, Afghanistan, the reading lists and the Army's journals.",
     "modules": [38, 23, 24, 21, 22, 26, 25]},
    {"key": "all", "title": "Everything, in order",
     "who": "The whole guide, module by module, from the start.", "modules": None},
]
TRACK_KEYS = [t["key"] for t in TRACKS]
PLAN_LABELS = ["BMQ start", "Recruiting interview", "Course", "Exam", "Own goal"]
PLAN_MAX_DAYS = 730
PLAN_NEW = (10, 20, 30, 40)               # the most new cards a day a learner can choose for the plan
PLAN_NEW_DEFAULT = 20
TOUGH_LAPSES = 3                          # missed this often and still below box 3: a "tough card" with its own drill
TOUGH_BOX = 3
# How well a card holds, by box, for the rack on Home (0-1). A card overdue by more than its own gap counts one box lower.
BOX_HOLD = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0, 1.0]
LAST_RATE = "last_rate"                   # anvil.server.session: the card before its latest rating, for "Undo"


# ---------------------------------------------------------------- helpers
def _iso(value):
    return value.isoformat() if value else None


def _now():
    return datetime.now(timezone.utc)


def _client_today(value):
    """Trust the browser's local date for streaks and due dates, but only within a day of UTC."""
    utc_today = _now().date()
    try:
        d = date.fromisoformat(str(value))
        if abs((d - utc_today).days) <= 1:
            return d
    except (TypeError, ValueError):
        pass
    return utc_today


def _default_name(email):
    local = (email or "learner").split("@")[0]
    return re.sub(r"[._\-]+", " ", local).strip().title() or "Learner"


def _col(row, name):
    """A column that may not exist yet (the user accepts the Schema Mismatch later): None when it is missing."""
    try:
        return row[name]
    except TransactionConflict:
        raise  # Anvil runs the whole call again: never swallow it, or one of two simultaneous saves is lost
    except Exception:
        return None


_COLUMNS: dict = {}


def _has(table, column=None):
    """Does the live database have this table (or column) yet? The user accepts a Schema Mismatch after publishing; until
    then the features that need it stay away and everything else works as before."""
    key = (table, column)
    if not _COLUMNS.get(key):
        try:
            cols = {c["name"] for c in getattr(app_tables, table).list_columns()}
            _COLUMNS[key] = column is None or column in cols
        except TransactionConflict:
            raise
        except Exception:
            return False
    return _COLUMNS[key]


def _lock(user):
    """Inside a transaction: saves of one learner go one after the other, also from two devices. The users row always
    exists, so writing it makes the later call start again (a row made on first use would not protect the first two)."""
    user.update(last_active=user["last_active"])


def _shields(user):
    """Streak shields held. None = the users.shields column isn't there yet, so the old streak rules apply."""
    if _is_guest(user):
        return int(user.data.get("shields") or 0)
    try:
        return int(user["shields"] or 0)
    except TransactionConflict:
        raise
    except Exception:
        return None


def _set_shields(user, n):
    """Written on its own and guarded, so a missing column never breaks finishing a session."""
    if _is_guest(user):
        user.data["shields"] = n
        user.save()
        return
    try:
        user.update(shields=n)
    except TransactionConflict:
        raise
    except Exception as e:  # missing column (schema not applied) or a real write error: keep it traceable
        print("_set_shields failed: %r" % (e,))


def _current_streak(user, today):
    """The streak is alive after yesterday's session, or when the shields held can cover every missed day."""
    last = user["last_active"]
    if not last:
        return 0
    gap = (today - last).days
    if gap > 1 and not (_shields(user) and gap - 1 <= _shields(user)):
        return 0
    return user["streak"] or 0


def _ensure_defaults(user):
    """Fill in profile columns for new users. The very first user becomes the admin."""
    changes = {}
    if not user["display_name"]:
        changes["display_name"] = _default_name(user["email"])
    if not user["avatar_color"]:
        changes["avatar_color"] = AVATAR_COLORS[sum(map(ord, user["email"] or "")) % len(AVATAR_COLORS)]
    if user["xp"] is None:
        changes["xp"] = 0
    if user["streak"] is None:
        changes["streak"] = 0
    if user["is_admin"] is None:
        changes["is_admin"] = len(app_tables.users.search(is_admin=True)) == 0
    if changes:
        user.update(**changes)


def _uid(user):
    """A made-up name for the account, so the copy kept on a device never mixes two people's answers."""
    return hashlib.sha256(("cg-offline:" + user.get_id()).encode("utf-8")).hexdigest()[:16]


def _offline_ready():
    """Offline answers need the three additions of the schema; without them the app saves each rating as before."""
    return _has("card_state", "history") and _has("sessions", "sid") and _has("offline_devices")


def _me_dict(user, today):
    return {
        "email": user["email"],
        "display_name": user["display_name"],
        "default_name": user["display_name"] == _default_name(user["email"]),
        "bio": user["bio"] or "",
        "avatar_color": user["avatar_color"],
        "xp": user["xp"] or 0,
        "streak": _current_streak(user, today),
        "is_admin": bool(user["is_admin"]),
        "signed_up": _iso(user["signed_up"]),
        "guest": _is_guest(user),
        "uid": None if _is_guest(user) else _uid(user),
        "offline": not _is_guest(user) and _offline_ready(),
        "shields": _shields(user) or 0,
        "shields_on": _shields(user) is not None,
    }


def _user():
    user = anvil.users.get_user()
    if user is None:
        raise anvil.users.AuthenticationFailed("Please sign in again.")
    _ensure_defaults(user)
    return user


# ---------------------------------------------------------------- guest mode
# "Try without signing in": progress lives only in anvil.server.session (this browser session),
# never in the data tables. The guest_* callables run the same logic as the signed-in ones,
# with a _Guest standing in for the users row and its card states / sessions.
GUEST_KEY = "guest"


class _Ref(object):
    """Stands in for a row link where only get_id() is needed."""
    def __init__(self, row_id):
        self._id = row_id

    def get_id(self):
        return self._id


class _GuestState(object):
    """A card_state-like view of one guest card: [quiz_id, box, due, reviews, lapses, last_reviewed]."""
    def __init__(self, qid, v):
        self._qid, self._v = qid, v

    def __getitem__(self, key):
        v = self._v
        if key == "box":
            return v[1]
        if key == "due":
            return date.fromisoformat(v[2]) if v[2] else None
        if key == "reviews":
            return v[3]
        if key == "lapses":
            return v[4]
        if key == "last_reviewed":
            return datetime.fromisoformat(v[5]) if v[5] else None
        if key == "quiz":
            return _Ref(v[0])
        if key == "question":
            return app_tables.questions.get_by_id(self._qid)
        raise KeyError(key)


class _GuestSession(object):
    """A sessions-row-like view of one finished guest session."""
    def __init__(self, d):
        self._d = d

    def __getitem__(self, key):
        d = self._d
        if key == "quiz":
            return app_tables.quizzes.get_by_id(d["quiz_id"]) if d.get("quiz_id") else None
        if key == "ratings":
            if d.get("kind"):
                return dict(d.get("extra") or {}, kind=d["kind"])
            return {"module": d["module"]} if d.get("module") else []
        if key == "finished":
            return datetime.fromisoformat(d["finished"])
        return d.get(key)


class _Guest(object):
    """A users-row-like guest whose data is a dict in anvil.server.session."""
    def __init__(self, data):
        self.data = data

    def __getitem__(self, key):
        d = self.data
        if key == "last_active":
            return date.fromisoformat(d["last_active"]) if d.get("last_active") else None
        if key in ("email", "signed_up"):
            return None
        if key == "is_admin":
            return False
        return d.get(key)

    def update(self, **changes):
        for k, v in changes.items():
            self.data[k] = v.isoformat() if isinstance(v, date) else v
        self.save()

    def save(self):
        anvil.server.session[GUEST_KEY] = self.data  # reassign so Anvil stores the change


def _keep(key, value):
    """Remember something small for this browser session (anvil.server.session)."""
    anvil.server.session[key] = value


def _new_guest():
    return {"id": secrets.token_hex(8), "display_name": "Guest", "bio": "", "avatar_color": AVATAR_COLORS[0],
            "xp": 0, "streak": 0, "shields": 0, "last_active": None, "cards": {}, "sessions": [], "plan": None}


def _guest():
    data = anvil.server.session.get(GUEST_KEY)
    if data is None:
        raise anvil.users.AuthenticationFailed("Your guest session has ended. Start a new one from the sign-in page.")
    return _Guest(data)


def _is_guest(user):
    return isinstance(user, _Guest)


def _sessions(user):
    """This learner's finished sessions, newest first."""
    if _is_guest(user):
        return [_GuestSession(d) for d in reversed(user.data["sessions"])]
    return list(app_tables.sessions.search(tables.order_by("finished", ascending=False), user=user))


@anvil.server.callable
def start_guest(today=None):
    """Begin (or resume, in the same browser session) trying the app without an account."""
    if anvil.server.session.get(GUEST_KEY) is None:
        anvil.server.session[GUEST_KEY] = _new_guest()
    return _me_dict(_guest(), _client_today(today))


@anvil.server.callable
def end_guest():
    anvil.server.session[GUEST_KEY] = None  # the session object has no pop(); None means "no guest"


@anvil.server.callable
def guest_export():
    """This browser session's own guest progress (plain values), kept by the browser when the guest goes to sign up,
    in case the server session doesn't survive signing in. Only ever the caller's own session."""
    data = anvil.server.session.get(GUEST_KEY)
    return dict(data) if isinstance(data, dict) else None


def _iso_date(value, lo, hi):
    d = date.fromisoformat(str(value)[:10])
    return d.isoformat() if lo <= d <= hi else None


def _clean_kept(kept, today):
    """The browser's copy of guest progress (guest_export): checked like any input. Question ids must be real
    (checked when merging), boxes 0-6, dates sensible, numbers capped."""
    if not isinstance(kept, dict):
        return None
    now = _now()
    cards = {}
    raw = kept.get("cards")
    for qid, v in (list(raw.items())[:GUEST_CARD_CAP] if isinstance(raw, dict) else []):
        try:
            box = int(v[1])
            if not 0 <= box < len(BOX_INTERVALS):
                continue
            due = _iso_date(v[2], today - timedelta(days=3650), today + timedelta(days=BOX_INTERVALS[-1])) if v[2] else None
            last = datetime.fromisoformat(str(v[5])) if v[5] else None
            if last is not None and (last.tzinfo is None or last > now):
                last = now
            cards[str(qid)] = [None, box, due, min(max(0, int(v[3] or 0)), 1000), min(max(0, int(v[4] or 0)), 1000),
                               last.isoformat() if last else None]
        except Exception:
            continue
    sessions = []
    raw_s = kept.get("sessions")
    for d in (raw_s[-GUEST_SESSION_CAP:] if isinstance(raw_s, list) else []):
        try:
            fin = datetime.fromisoformat(str(d["finished"]))
            if fin.tzinfo is None or fin > now:
                fin = now
            sessions.append({"quiz_id": str(d["quiz_id"]) if d.get("quiz_id") else None,
                             "module": str(d["module"]) if d.get("module") else None, "finished": fin.isoformat(),
                             "kind": d.get("kind") if d.get("kind") in SESSION_KINDS else None,
                             "reviewed": min(max(0, int(d.get("reviewed") or 0)), 500),
                             "got": min(max(0, int(d.get("got") or 0)), 500),
                             "again": min(max(0, int(d.get("again") or 0)), 500)})
        except Exception:
            continue
    reviews = sum(v[3] for v in cards.values())
    try:
        last_active = _iso_date(kept.get("last_active"), today - timedelta(days=60), today) if kept.get("last_active") else None
        xp = min(max(0, int(kept.get("xp") or 0)), (XP_PER_REVIEW + XP_PER_GOT_IT) * reviews)
        streak = min(max(0, int(kept.get("streak") or 0)), 60) if last_active else 0
        shields = min(max(0, int(kept.get("shields") or 0)), SHIELD_MAX)
    except Exception:
        last_active, xp, streak, shields = None, 0, 0, 0
    plan = kept.get("plan") if isinstance(kept.get("plan"), dict) else None
    return {"id": str(kept.get("id") or "")[:32] or None, "cards": cards, "sessions": sessions, "xp": xp,
            "streak": streak, "shields": shields, "last_active": last_active, "plan": plan}


def _merge_streak(a_last, a_n, b_last, b_n):
    """Two day streaks (last day, length) as one: joined when they touch or overlap, else the later one."""
    runs = sorted([(last - timedelta(days=n - 1), last) for last, n in ((a_last, a_n), (b_last, b_n)) if last and n],
                  key=lambda r: r[1])
    if not runs:
        return None, 0
    start, end = runs[-1]
    if len(runs) == 2 and runs[0][1] >= start - timedelta(days=1):
        start = min(start, runs[0][0])
    return end, (end - start).days + 1


def _claimed_before(user, gid):
    if not gid:
        return False
    for row in app_tables.sessions.search(user=user):
        r = row["ratings"]
        if isinstance(r, dict) and r.get("from_guest") and r.get("guest_id") == gid:
            return True
    return False


def _claim(user, data, today):
    """Move guest progress into this account. Cards: added when the account has none for that question, else the
    newer review wins (a newer box is never lowered); sessions are added; XP adds up; the streaks join."""
    gid = data.get("id")
    if _claimed_before(user, gid):
        return {"ok": True, "cards": 0, "sessions": 0, "xp": 0, "streak": _current_streak(user, today)}
    mine = {s["question"].get_id(): s for s in app_tables.card_state.search(user=user) if s["question"] is not None}
    fresh = {"history": None} if _has("card_state", "history") else {}  # a merged card starts a new history
    n_cards = 0
    for qid, v in list((data.get("cards") or {}).items())[:GUEST_CARD_CAP]:
        try:
            q = app_tables.questions.get_by_id(qid)
        except Exception:
            q = None
        if q is None:
            continue  # deleted (or never real)
        n_cards += 1
        due = date.fromisoformat(v[2]) if v[2] else today
        last = datetime.fromisoformat(v[5]) if v[5] else None
        row = mine.get(q.get_id())
        if row is None:
            app_tables.card_state.add_row(user=user, question=q, quiz=q["quiz"], box=int(v[1] or 0), due=due,
                                          reviews=int(v[3] or 0), lapses=int(v[4] or 0), last_reviewed=last)
        elif last is not None and (row["last_reviewed"] is None or last > row["last_reviewed"]):
            row.update(box=int(v[1] or 0), due=due, last_reviewed=last,
                       reviews=(row["reviews"] or 0) + int(v[3] or 0), lapses=(row["lapses"] or 0) + int(v[4] or 0),
                       **fresh)
    n_sessions = 0
    for d in (data.get("sessions") or [])[-GUEST_SESSION_CAP:]:
        try:
            qz = app_tables.quizzes.get_by_id(d["quiz_id"]) if d.get("quiz_id") else None
        except Exception:
            qz = None
        app_tables.sessions.add_row(user=user, quiz=qz, finished=datetime.fromisoformat(d["finished"]),
                                    reviewed=int(d.get("reviewed") or 0), got=int(d.get("got") or 0),
                                    again=int(d.get("again") or 0), xp=0,
                                    ratings=dict(d.get("extra") or {}, module=d.get("module"), kind=d.get("kind"),
                                                 from_guest=True, guest_id=gid))
        n_sessions += 1
    g_last = date.fromisoformat(data["last_active"]) if data.get("last_active") else None
    last, streak = _merge_streak(user["last_active"], user["streak"] or 0, g_last, int(data.get("streak") or 0))
    changes: dict = {"xp": (user["xp"] or 0) + int(data.get("xp") or 0)}
    if last is not None:
        changes.update(last_active=last, streak=streak)
    user.update(**changes)
    held = _shields(user)
    if held is not None and int(data.get("shields") or 0) > held:
        _set_shields(user, min(SHIELD_MAX, int(data.get("shields") or 0)))
    plan = data.get("plan")
    if isinstance(plan, dict) and plan.get("track") and _plan(user) == (None, True):  # never over a plan we couldn't read
        _save_plan(user, plan.get("track"), plan.get("target_date"), plan.get("label"), today)
    return {"ok": True, "cards": n_cards, "sessions": n_sessions, "xp": int(data.get("xp") or 0),
            "streak": _current_streak(user, today)}


@anvil.server.callable(require_user=True)
def claim_guest(today=None, kept=None):
    """Right after signing in or up: the guest progress from this browser session joins the account.
    The server session's copy is trusted; the browser's copy (kept, from guest_export) is only used when the session
    lost it, and is checked first. Does nothing when there is nothing to claim; a second claim adds nothing."""
    user = _user()
    today = _client_today(today)
    data = anvil.server.session.get(GUEST_KEY)
    if not isinstance(data, dict):
        data = _clean_kept(kept, today)
    if not data or not (data.get("cards") or data.get("sessions") or data.get("plan")):
        anvil.server.session[GUEST_KEY] = None
        return {"ok": True, "cards": 0, "sessions": 0, "xp": 0, "streak": _current_streak(user, today)}
    result = _claim(user, data, today)
    anvil.server.session[GUEST_KEY] = None
    return result


def _require_admin():
    user = _user()
    if not user["is_admin"]:
        raise PermissionError("Only admins can do this.")
    return user


def _published_quizzes():
    """Published quizzes in published collections, in learning order (module, then part)."""
    rows = [q for q in app_tables.quizzes.search(published=True)
            if q["collection"] is not None and q["collection"]["published"]]
    return sorted(rows, key=lambda q: (q["collection"]["position"] or 0, q["position"] or 0))


def _source_url(quizzes):
    """The source link of a module, taken from its parts (when it is a web address)."""
    for q in quizzes:
        if str(q["source"] or "").startswith("http"):
            return q["source"]
    return ""


def _states(user):
    """{question_id: card_state_row} for this user."""
    if _is_guest(user):
        return {qid: _GuestState(qid, v) for qid, v in user.data["cards"].items()}
    return {s["question"].get_id(): s for s in app_tables.card_state.search(user=user) if s["question"] is not None}


def _hold(s, today):
    """How well one card holds, 0 to 1 (see BOX_HOLD)."""
    box = min(max(int(s["box"] or 0), 0), len(BOX_HOLD) - 1)
    if box and s["due"] is not None and (today - s["due"]).days > BOX_INTERVALS[box]:
        box -= 1
    return BOX_HOLD[box]


def _is_tough(s):
    return (s["lapses"] or 0) >= TOUGH_LAPSES and (s["box"] or 0) < TOUGH_BOX


def _stamp(dt):
    """One spelling for every time in a card's history, so they sort as text."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f+00:00")


def _vec(s):
    """A card state as the list boxes.py works with."""
    if s is None:
        return None
    return [int(s["box"] or 0), _iso(s["due"]), int(s["reviews"] or 0), int(s["lapses"] or 0),
            _stamp(s["last_reviewed"]) if s["last_reviewed"] else None]


def _weak_ids(states, live):
    """Today's weak spots: the cards missed most that don't hold yet, worst first."""
    return boxes.pick_weak({i: _vec(s) for i, s in states.items()
                            if (s["lapses"] or 0) and s["quiz"] is not None and s["quiz"].get_id() in live})


def _weak_done(sessions, today):
    """Was the weak-spot deck finished today?"""
    for row in sessions[:20]:
        r = row["ratings"]
        if isinstance(r, dict) and r.get("kind") == "weak" and abs((row["finished"].date() - today).days) <= 1:
            if (r.get("day") or row["finished"].date().isoformat()) == today.isoformat():
                return True
    return False


def _quiz_counts(quizzes, states, today):
    """Per quiz: total cards, learned (last rating "Got it"), due now, new (never seen), mastered."""
    counts = {q.get_id(): {"total": q["card_count"] or 0, "seen": 0, "learned": 0, "due": 0, "mastered": 0,
                           "ready": 0, "hold": 0.0, "tough": 0, "next_due": None, "last": None} for q in quizzes}
    for s in states.values():
        c = counts.get(s["quiz"].get_id()) if s["quiz"] is not None else None
        if c is None:
            continue
        c["seen"] += 1
        if (s["box"] or 0) >= 1:
            c["learned"] += 1
        if (s["box"] or 0) >= MASTERED_BOX:
            c["mastered"] += 1
        if (s["box"] or 0) >= 2:
            c["ready"] += 1
        c["hold"] += _hold(s, today)
        if _is_tough(s):
            c["tough"] += 1
        if s["due"] is None or s["due"] <= today:
            c["due"] += 1
        elif c["next_due"] is None or s["due"] < c["next_due"]:
            c["next_due"] = s["due"]
        if s["last_reviewed"] and (c["last"] is None or s["last_reviewed"] > c["last"]):
            c["last"] = s["last_reviewed"]
    for c in counts.values():
        c["new"] = max(0, c["total"] - c["seen"])
    return counts


def _collection_summaries(quizzes, counts):
    by_col = {}
    for qz in quizzes:
        by_col.setdefault(qz["collection"].get_id(), []).append(qz)
    out = []
    for col in app_tables.collections.search(tables.order_by("position"), published=True):
        items = by_col.get(col.get_id(), [])
        if not items:
            continue
        cs = [counts[q.get_id()] for q in items]
        total = sum(c["total"] for c in cs)
        learned = sum(c["learned"] for c in cs)
        out.append({
            "id": col.get_id(), "number": col["position"] or 0, "title": col["title"],
            "description": col["description"] or "",
            "kind": col["kind"] or "Collection", "color": col["color"] or COLLECTION_COLORS[0],
            "quiz_count": len(items), "card_count": total,
            "learned": learned, "due": sum(c["due"] for c in cs), "mastered": sum(c["mastered"] for c in cs),
            "new": sum(c["new"] for c in cs), "started": any(c["seen"] for c in cs),
            "complete": total > 0 and learned >= total, "source": _source_url(items),
            "ready": sum(c["ready"] for c in cs), "tough": sum(c["tough"] for c in cs),
            "hold": int(round(100.0 * sum(c["hold"] for c in cs) / total)) if total else 0,
        })
    return out


SESSION_KINDS = {"tough": "Tough cards", "rehearsal": "Rehearsal", "weak": "Weak spots", "today": "Today's set"}  # sessions.ratings = {"kind": ...}
STUDY_KINDS = ("tough", "weak", "today")  # the kinds a study session may give itself


def _session_dict(row):
    quiz = row["quiz"]
    col = quiz["collection"] if quiz else None
    title = quiz["title"] if quiz else "Daily review"
    module = row["ratings"].get("module") if isinstance(row["ratings"], dict) else None
    removed = row["ratings"].get("removed") if isinstance(row["ratings"], dict) else None
    col_title = None
    kind = row["ratings"].get("kind") if isinstance(row["ratings"], dict) else None
    if quiz is None and kind in SESSION_KINDS:
        title = SESSION_KINDS[kind]
    if quiz is None and module:
        col = app_tables.collections.get_by_id(module)
        title = "Whole module" if col else title
        if col is None:
            title, col_title = "Whole module", "Removed module"
    if quiz is None and removed:  # its part was deleted by an admin
        title, col_title = removed.get("title") or "Removed part", removed.get("module") or "Removed module"
    return {
        "quiz_id": quiz.get_id() if quiz else None, "kind": kind,
        "collection_id": col.get_id() if (col and module) else None,
        "title": title,
        "collection_title": col_title or (col["title"] if col else "All collections"),
        "finished": _iso(row["finished"]),
        "reviewed": row["reviewed"] or 0, "got": row["got"] or 0, "again": row["again"] or 0,
    }


def _card_dict(q, state, quiz_titles=None, today=None):
    d = {"id": q.get_id(), "text": q["text"], "answer": q["answer"] or "", "explanation": q["explanation"] or "",
         "concept": q["concept"] or "", "box": (state["box"] or 0) if state else 0, "is_new": state is None,
         "due": state is None or today is None or state["due"] is None or state["due"] <= today}
    if quiz_titles is not None:
        d["quiz_title"] = quiz_titles.get(q["quiz"].get_id(), "")
    return d


# ---------------------------------------------------------------- profile
def _update_profile(user, display_name=None, bio=None, avatar_color=None):
    changes = {}
    if display_name is not None:
        name = " ".join(str(display_name).split())[:60]
        if not name:
            return {"ok": False, "error": "Please enter a display name."}
        changes["display_name"] = name
    if bio is not None:
        changes["bio"] = str(bio).strip()[:400]
    if avatar_color is not None:
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(avatar_color)):
            return {"ok": False, "error": "That colour isn't valid."}
        changes["avatar_color"] = avatar_color
    if changes:
        user.update(**changes)
    return {"ok": True, "me": _me_dict(user, _now().date())}


# ---------------------------------------------------------------- mission plan
def _track(key):
    for t in TRACKS:
        if t["key"] == key:
            return t
    return TRACKS[-1]


def _plan(user):
    """(plan dict or None, ready). ready is False while the plans table doesn't exist yet (schema not accepted):
    the Home card then stays hidden instead of failing."""
    if _is_guest(user):
        p = user.data.get("plan")
        return (dict(p) if isinstance(p, dict) and p.get("track") in TRACK_KEYS else None), True
    try:
        row = app_tables.plans.get(user=user)
    except TransactionConflict:
        raise
    except Exception as e:  # plans table not created yet, or a real error
        print("_plan failed: %r" % (e,))
        return None, False
    if row is None or row["track"] not in TRACK_KEYS:
        return None, True
    return {"track": row["track"], "target_date": _iso(row["target_date"]), "label": row["label"] or None,
            "max_new": int(_col(row, "max_new") or PLAN_NEW_DEFAULT)}, True


def _save_plan(user, track, target_date=None, label=None, today=None, max_new=None):
    today = _client_today(today)
    if max_new is not None and max_new not in PLAN_NEW:
        return {"ok": False, "error": "Please choose how many new cards a day you can do."}
    if track not in TRACK_KEYS:
        return {"ok": False, "error": "Please choose one of the tracks."}
    when = None
    if target_date:
        try:
            when = date.fromisoformat(str(target_date)[:10])
        except ValueError:
            return {"ok": False, "error": "That date isn't valid."}
        if when <= today:
            return {"ok": False, "error": "Pick a date from tomorrow on."}
        if when > today + timedelta(days=PLAN_MAX_DAYS):
            return {"ok": False, "error": "Pick a date within the next two years."}
    if label and label not in PLAN_LABELS:
        return {"ok": False, "error": "Please choose what the date is for."}
    label = (label or "Own goal") if when else None
    if _is_guest(user):
        user.data["plan"] = {"track": track, "target_date": when.isoformat() if when else None, "label": label,
                             "max_new": max_new or PLAN_NEW_DEFAULT}
        user.save()
        return {"ok": True}
    try:
        row = app_tables.plans.get(user=user)
        if row is None:
            app_tables.plans.add_row(user=user, track=track, target_date=when, label=label, updated=_now())
        else:
            row.update(track=track, target_date=when, label=label, updated=_now())
        if max_new and _has("plans", "max_new"):
            app_tables.plans.get(user=user).update(max_new=max_new)
    except TransactionConflict:
        raise
    except Exception:
        return {"ok": False, "error": "Study plans are still being set up. Please try again later."}
    return {"ok": True}


def _track_quizzes(quizzes, key):
    """The track's parts in its module order (parts in their own order within a module)."""
    mods = _track(key)["modules"]
    if not mods:
        return list(quizzes)
    rank = {m: i for i, m in enumerate(mods)}
    return sorted([q for q in quizzes if (q["collection"]["position"] or 0) in rank],
                  key=lambda q: (rank[q["collection"]["position"] or 0], q["position"] or 0))


def _started_today(user, states, today, ids=None):
    """Cards studied for the first time today (their history knows the first day; without that column: 0)."""
    day = today.isoformat()
    if _is_guest(user):
        return sum(1 for v in user.data["cards"].values() if len(v) > 6 and v[6] == day and (ids is None or v[0] in ids))
    if not _has("card_state", "history"):
        return 0
    return sum(1 for s in states.values() if (_col(s, "history") or {}).get("f") == day
               and (ids is None or (s["quiz"] is not None and s["quiz"].get_id() in ids)))


def _daily_set(info, due, started, today):
    """Today's set for a plan with a date: every due review and the new cards that make the whole track fit. Worked out again
    each day from what is left, so days off spread themselves over the days that remain. When the learner's own limit is
    too low, it says how far they get instead of pretending."""
    return boxes.daily(info["total"], info["not_started"], started, due, info["days_left"], info["max_new"])


def _plan_info(plan, quizzes, counts, today):
    """Readiness over the track (Ready = box 2+, Shaky = seen but box 0-1, Not started) and the daily pace."""
    t = _track(plan["track"])
    tq = _track_quizzes(quizzes, t["key"])
    cs = [counts[q.get_id()] for q in tq]
    total = sum(c["total"] for c in cs)
    seen = sum(min(c["seen"], c["total"]) for c in cs)
    ready = sum(min(c["ready"], c["total"]) for c in cs)
    not_started = max(0, total - seen)
    info = {"track": t["key"], "title": t["title"], "label": plan.get("label"), "target_date": plan.get("target_date"),
            "total": total, "ready": ready, "shaky": max(0, seen - ready), "not_started": not_started,
            "days_left": None, "new_per_day": None, "buffer": 0, "max_new": plan.get("max_new") or PLAN_NEW_DEFAULT,
            "modules": sorted({q["collection"]["position"] or 0 for q in tq},
                              key=lambda m: (t["modules"] or []).index(m) if t["modules"] and m in t["modules"] else m)}
    if plan.get("target_date"):
        days = (date.fromisoformat(plan["target_date"]) - today).days
        info["days_left"] = days
        if days > 0:
            buffer = boxes.buffer(days)  # a week to spare for reviews when there's time for it
            info["buffer"] = buffer
            info["new_per_day"] = int(math.ceil(not_started / float(max(1, days - buffer)))) if not_started else 0
    return info


def _tracks_menu(quizzes):
    """The tracks for the plan dialog, with the cards and modules each holds in this app right now. "First week basics"
    appears once its own module (39) has been added."""
    out = []
    for t in TRACKS:
        tq = _track_quizzes(quizzes, t["key"])
        if t["key"] == "basics" and not any(q["collection"]["position"] == 39 for q in tq):
            continue
        out.append({"key": t["key"], "title": t["title"], "who": t["who"],
                    "cards": sum(q["card_count"] or 0 for q in tq),
                    "modules": len({q["collection"].get_id() for q in tq})})
    return out


def _suggest(collections, plan):
    """The module to pull next, and why: most cards due; else a started one that holds worst; else the next new one
    (in the track's order when there is a plan). {"id", "why"} or None."""
    order = _track(plan["track"])["modules"] if plan else None
    ranked = sorted([c for c in collections if not order or c["number"] in order],
                    key=lambda c: order.index(c["number"]) if order else 0) or collections
    due = [c for c in collections if c["due"]]
    if due:
        c = max(due, key=lambda c: c["due"])
        return {"id": c["id"], "why": "due"}
    open_ = [c for c in ranked if c["started"] and c["new"]]
    if open_:
        return {"id": open_[0]["id"], "why": "started"}
    fresh = [c for c in ranked if not c["started"]]
    if fresh:
        return {"id": fresh[0]["id"], "why": "new"}
    if collections:
        c = min(collections, key=lambda c: c["hold"])
        return {"id": c["id"], "why": "weakest"}
    return None


# ---------------------------------------------------------------- pages
def _get_home(user, today=None):
    today = _client_today(today)
    quizzes = _published_quizzes()
    states = _states(user)
    counts = _quiz_counts(quizzes, states, today)
    collections = _collection_summaries(quizzes, counts)
    live = {q.get_id() for q in quizzes}
    due = sum(c["due"] for c in counts.values())

    plan, plan_ready = _plan(user)
    order = _track_quizzes(quizzes, plan["track"]) if plan else quizzes
    info = _plan_info(plan, quizzes, counts, today) if plan else None
    if info and info["days_left"] is not None and info["days_left"] > 0:
        info["today"] = _daily_set(info, due, _started_today(user, states, today, {q.get_id() for q in order}), today)

    # "Continue": due reviews first, else the next quiz that still has new cards (in the track's order, then the rest).
    cont = None
    if due:
        cont = {"kind": "review", "due": due, "title": "Review %d due card%s" % (due, "" if due == 1 else "s"),
                "subtitle": "Cards from all your modules that are due today"}
    else:
        in_track = {q.get_id() for q in order}
        for qz in order + [q for q in quizzes if q.get_id() not in in_track]:
            c = counts[qz.get_id()]
            if c["new"]:
                cont = {"kind": "quiz", "quiz_id": qz.get_id(), "title": qz["title"],
                        "module": qz["collection"]["position"] or 0,
                        "subtitle": "%s · %d new card%s" % (qz["collection"]["title"], c["new"], "" if c["new"] == 1 else "s"),
                        "started": bool(c["seen"]), "track": bool(plan) and qz.get_id() in in_track}
                break
    next_due = min((c["next_due"] for c in counts.values() if c["next_due"]), default=None)

    sessions = _sessions(user)
    recent = [_session_dict(r) for r in sessions[:5]]
    weak = _weak_ids(states, live)
    week = [0] * 7  # reviews waiting today (overdue ones included) and coming up on the next six days
    for s in states.values():
        if s["quiz"] is not None and s["quiz"].get_id() in live:
            days = (s["due"] - today).days if s["due"] is not None else 0
            if days < 7:
                week[max(0, days)] += 1
    return {
        "week": week, "suggest": _suggest(collections, plan),
        "me": _me_dict(user, today),
        "stats": {
            "learned": sum(c["learned"] for c in counts.values()),
            "total_cards": sum(c["total"] for c in counts.values()),
            "due": due, "next_due": _iso(next_due),
            "mastered": sum(c["mastered"] for c in counts.values()),
            "modules_total": len(collections), "modules_complete": sum(1 for c in collections if c["complete"]),
            "modules_started": sum(1 for c in collections if c["started"]),
            "tough": sum(c["tough"] for c in counts.values()),
            "xp": user["xp"] or 0, "streak": _current_streak(user, today),
        },
        "continue": cont,
        "plan": info,
        "plan_ready": plan_ready,
        "tracks": _tracks_menu(quizzes) if plan_ready else [],
        "plan_labels": PLAN_LABELS, "plan_new": list(PLAN_NEW),
        "weak": {"cards": len(weak), "done": _weak_done(sessions, today)},
        "away_days": (today - user["last_active"]).days if user["last_active"] else None,
        "collections": collections,
        "recent": [r for r in recent if r["quiz_id"] is None or r["quiz_id"] in live],
    }


def _get_collection(user, collection_id, today=None):
    today = _client_today(today)
    col = app_tables.collections.get_by_id(collection_id) if collection_id else None
    if col is None or not col["published"]:
        raise ValueError("That collection was not found.")
    quizzes = list(app_tables.quizzes.search(tables.order_by("position"), collection=col, published=True))
    counts = _quiz_counts(quizzes, _states(user), today)
    all_modules = [c for c in app_tables.collections.search(tables.order_by("position"), published=True)]
    return {
        "collection": {"id": col.get_id(), "number": col["position"] or 0, "title": col["title"],
                       "description": col["description"] or "", "modules_total": len(all_modules),
                       "kind": col["kind"] or "Collection", "color": col["color"] or COLLECTION_COLORS[0],
                       "source": _source_url(quizzes)},
        "quizzes": [dict(id=q.get_id(), title=q["title"], description=q["description"] or "",
                         difficulty=q["difficulty"] or "", card_count=counts[q.get_id()]["total"],
                         learned=counts[q.get_id()]["learned"], due=counts[q.get_id()]["due"],
                         new=counts[q.get_id()]["new"], last_studied=_iso(counts[q.get_id()]["last"]))
                    for q in quizzes],
    }


def _get_study(user, quiz_id=None, scope="due", today=None, collection_id=None):
    """Cards for one study session.

    quiz_id given:       that quiz (part). scope "due" = due + new cards, "all" = every card (study ahead).
    collection_id given: every part of that module, in order.
    neither:             daily review = due cards from every published quiz (no new cards);
                         scope "tough" = the cards missed most often, due or not (worst first);
                         scope "weak" = the daily deck of weak spots; scope "today" = the plan's set for today.
    """
    today = _client_today(today)
    states = _states(user)

    if collection_id and not quiz_id:
        col = app_tables.collections.get_by_id(collection_id)
        if col is None or not col["published"]:
            raise ValueError("That module was not found.")
        quizzes = list(app_tables.quizzes.search(tables.order_by("position"), collection=col, published=True))
        cards = []
        for qz in quizzes:
            cards += list(app_tables.questions.search(tables.order_by("position"), quiz=qz))
        info = {"id": None, "module_id": col.get_id(), "number": col["position"] or 0,
                "title": col["title"], "description": "Every part of this module, in order.",
                "collection_id": col.get_id(), "collection_title": col["title"], "source": _source_url(quizzes)}
    elif quiz_id:
        qz = app_tables.quizzes.get_by_id(quiz_id)
        if qz is None or not qz["published"]:
            raise ValueError("That quiz was not found.")
        quizzes = [qz]
        cards = list(app_tables.questions.search(tables.order_by("position"), quiz=qz))
        col = qz["collection"]
        info = {"id": qz.get_id(), "title": qz["title"], "description": qz["description"] or "",
                "collection_id": col.get_id() if col else None, "collection_title": col["title"] if col else "",
                "number": col["position"] if col else None,
                "source": qz["source"] if str(qz["source"] or "").startswith("http") else ""}
    else:
        quizzes = _published_quizzes()
        live = {q.get_id() for q in quizzes}
        cards = [s["question"] for s in states.values()
                 if s["quiz"] is not None and s["quiz"].get_id() in live
                 and (_is_tough(s) if scope == "tough" else True if scope == "weak" else (s["due"] is None or s["due"] <= today))]
        cards = [q for q in cards if q is not None]  # a guest's card may have been deleted by an admin
        info = {"id": None, "title": "Daily review", "description": "Due cards from all your modules.",
                "collection_id": None, "collection_title": "Home"}
        if scope == "tough":
            info.update(title="Tough cards", description="The cards you have missed %d times or more, worst first." % TOUGH_LAPSES)

        if scope == "weak":
            rank = {i: n for n, i in enumerate(_weak_ids(states, live))}
            cards = sorted([q for q in cards if q.get_id() in rank], key=lambda q: rank[q.get_id()])
            info.update(title="Weak spots", description="Today's deck: the cards you miss most, worst first. It makes itself every day.")
        if scope == "today":
            return _today_study(user, quizzes, states, cards, info, today)

    def is_due(q):
        s = states.get(q.get_id())
        return s is None or s["due"] is None or s["due"] <= today

    if scope not in ("all", "tough", "weak"):
        cards = [q for q in cards if is_due(q)]
    # Due reviews first (most overdue first), then new cards in their quiz order.
    far = date.max
    reviews = sorted((q for q in cards if q.get_id() in states), key=lambda q: states[q.get_id()]["due"] or far)
    if scope == "tough":
        reviews.sort(key=lambda q: -(states[q.get_id()]["lapses"] or 0))
    if scope == "weak":
        reviews = cards
    new = [q for q in cards if q.get_id() not in states]
    chosen = (reviews + new)[:SESSION_LIMIT]

    counts = _quiz_counts(quizzes, states, today)
    total = {k: sum(c[k] for c in counts.values()) for k in ("total", "learned", "due", "new")}
    next_due = min((c["next_due"] for c in counts.values() if c["next_due"]), default=None)
    titles = None if quiz_id else {q.get_id(): q["title"] for q in quizzes}
    if collection_id and not quiz_id and len(quizzes) == 1:
        titles = None
    return {
        "quiz": info, "scope": scope,
        "cards": _cards_out(chosen, states, quizzes, titles, today),
        "counts": dict(total, next_due=_iso(next_due), limit=SESSION_LIMIT),
    }


def _cards_out(chosen, states, quizzes, titles, today):
    """Cards for the study page: with the public page each was written from, and its French version once an admin approved it."""
    src = {q.get_id(): (q["source"] if str(q["source"] or "").startswith("http") else "") for q in quizzes}
    fr = _approved_french(chosen)
    out = []
    for q in chosen:
        d = _card_dict(q, states.get(q.get_id()), titles, today)
        d["src"] = src.get(q["quiz"].get_id()) or "" if q["quiz"] is not None else ""
        if d["id"] in fr:
            d["fr"] = fr[d["id"]]
        out.append(d)
    return out


def _approved_french(questions):
    """{card id: {text, answer, explanation}} for French versions an admin has approved. Drafts never leave the admin page."""
    if not questions or not _has("card_fr"):
        return {}
    ids = {x.get_id() for x in questions}
    return {r["question"].get_id(): {"text": r["text"] or "", "answer": r["answer"] or "", "explanation": r["explanation"] or ""}
            for r in app_tables.card_fr.search(status="approved")
            if r["question"] is not None and r["question"].get_id() in ids and r["en_stamp"] == en_stamp(r["question"])}


def en_stamp(q):
    """Changes when the English card changes, so an approved French version can't go stale unseen."""
    return hashlib.sha256("\n".join([q["text"] or "", q["answer"] or "", q["explanation"] or ""]).encode("utf-8")).hexdigest()[:16]


def _today_study(user, quizzes, states, due, info, today):
    """The plan's set: due reviews first (most overdue first), then today's new cards in the track's order."""
    plan, _ = _plan(user)
    order = _track_quizzes(quizzes, plan["track"]) if plan else []
    counts = _quiz_counts(quizzes, states, today)
    p = _plan_info(plan, quizzes, counts, today) if plan else None
    if not p or not p["days_left"] or p["days_left"] < 1:
        info.update(title="Today's set", description="Set a date in your study plan and each day gets its own set.")
        return {"quiz": info, "scope": "today", "cards": [], "counts": {"total": 0, "learned": 0, "due": 0, "new": 0, "next_due": None, "limit": SESSION_LIMIT}}
    all_due = sum(c["due"] for c in counts.values())
    t = _daily_set(p, all_due, _started_today(user, states, today, {q.get_id() for q in order}), today)
    far = date.max
    due = sorted(due, key=lambda q: states[q.get_id()]["due"] or far)
    room = min(t["new"], max(SESSION_LIMIT - len(due), SESSION_LIMIT // 2))
    new = []
    for qz in order:
        if len(new) >= room:
            break
        if counts[qz.get_id()]["new"]:
            new += [q for q in app_tables.questions.search(tables.order_by("position"), quiz=qz) if q.get_id() not in states]
    chosen = due[:SESSION_LIMIT - min(room, len(new))] + new[:room]
    info.update(title="Today's set", description="%s · %s left. Due reviews first, then the new cards for today." % (
        p["title"], "%d day%s" % (p["days_left"], "" if p["days_left"] == 1 else "s")))
    return {"quiz": info, "scope": "today", "cards": _cards_out(chosen, states, quizzes, {q.get_id(): q["title"] for q in quizzes}, today),
            "counts": {"total": p["total"], "learned": p["ready"], "due": all_due, "new": t["new"], "next_due": None, "limit": SESSION_LIMIT}}


def _rate_card(user, question_id, knew, today=None, rid=None, was_due=None):
    """Save one self-rating. Called after every card, so leaving mid-session loses nothing. rid = the browser's id for this
    rating: the same one a second time (the answer got lost on the way back) changes nothing."""
    today = _client_today(today)
    q = app_tables.questions.get_by_id(question_id) if question_id else None
    if q is None:
        raise ValueError("That card was not found.")
    if _is_guest(user):
        old = user.data["cards"].get(q.get_id())
        state = _GuestState(q.get_id(), old) if old else None
    else:
        _lock(user)
        state = app_tables.card_state.get(user=user, question=q)
        if _has("card_state", "history"):
            if was_due is None:
                was_due = state is None or state["due"] is None or state["due"] <= today
            rid = _rid(rid) or secrets.token_hex(6)
            vec, _ = _apply(user, q, state, [_stamp(_now()), today.isoformat(), bool(knew), was_due, rid])
            anvil.server.session[LAST_RATE] = {"who": user.get_id(), "card": q.get_id(), "rid": rid}
            return {"box": vec[0], "due": vec[1]}
    box = (state["box"] or 0) if state else 0
    if knew:
        box = min(box + 1, len(BOX_INTERVALS) - 1)
        due = today + timedelta(days=BOX_INTERVALS[box])
    else:
        box, due = 0, today
    fields = dict(box=box, due=due, last_reviewed=_now())
    _remember_rating(user, q.get_id(), old if _is_guest(user) else state)
    if _is_guest(user):
        reviews, lapses = (old[3], old[4]) if old else (0, 0)
        user.data["cards"][q.get_id()] = [q["quiz"].get_id() if q["quiz"] else None, box, due.isoformat(),
                                          reviews + 1, lapses + (0 if knew else 1), fields["last_reviewed"].isoformat(),
                                          (old[6] if len(old) > 6 else None) if old else today.isoformat()]
        user.save()
    elif state is None:
        app_tables.card_state.add_row(user=user, question=q, quiz=q["quiz"], reviews=1, lapses=0 if knew else 1, **fields)
    else:
        state.update(reviews=(state["reviews"] or 0) + 1,
                     lapses=(state["lapses"] or 0) + (0 if knew else 1), **fields)
    return {"box": box, "due": _iso(due)}


def _rid(value):
    """An id made by the browser: short and plain, else None."""
    return value if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{6,40}", value) else None


def _put(row, vec, history):
    row.update(box=vec[0], due=date.fromisoformat(vec[1]) if vec[1] else None, reviews=vec[2], lapses=vec[3],
               last_reviewed=datetime.fromisoformat(vec[4]) if vec[4] else None, history=history)


def _apply(user, q, row, event):
    """Put one review into a member's card (boxes.add) and save it: (state, was it new)."""
    history = row["history"] if row is not None else None
    vec, history, added = boxes.add(history, _vec(row), event)
    if not added:
        return _vec(row), False
    if row is None:
        row = app_tables.card_state.add_row(user=user, question=q, quiz=q["quiz"], box=0, reviews=0, lapses=0)
    _put(row, vec, history)
    return vec, True


def _remember_rating(user, question_id, before):
    """Keep the card as it was before this rating in the browser session, so one slip can be undone."""
    if before is not None and not _is_guest(user):
        before = [None, before["box"], _iso(before["due"]), before["reviews"], before["lapses"], _iso(before["last_reviewed"])]
    anvil.server.session[LAST_RATE] = {"who": user.data["id"] if _is_guest(user) else user.get_id(), "card": question_id,
                                       "before": before}


def _forget_rating():
    anvil.server.session[LAST_RATE] = None


def _undo_rating(user, question_id, rid=None):
    """Put the card back as it was before its latest rating of this browser session. A member's rating is taken out of the
    card's history by its id, so a review made meanwhile on another device stays."""
    last = anvil.server.session.get(LAST_RATE)
    who = user.data["id"] if _is_guest(user) else user.get_id()
    mine = isinstance(last, dict) and last.get("who") == who and last.get("card") == question_id
    gone = {"ok": False, "error": "That rating can no longer be undone."}
    if not _is_guest(user) and _has("card_state", "history") and (_rid(rid) or (mine and last.get("rid"))):
        _lock(user)
        q = app_tables.questions.get_by_id(question_id) if question_id else None
        row = app_tables.card_state.get(user=user, question=q) if q is not None else None
        history = _col(row, "history") if row is not None else None
        rid = _rid(rid) or last["rid"]
        out = boxes.remove(history, rid)
        if out is None:
            return gone
        vec, history = out
        if vec is None:
            row.delete()
        else:
            _put(row, vec, history)
        anvil.server.session[LAST_RATE] = None
        return {"ok": True, "box": vec[0] if vec else 0}
    if not mine:
        return gone
    before = last.get("before")
    if _is_guest(user):
        if before is None:
            user.data["cards"].pop(question_id, None)
        else:
            user.data["cards"][question_id] = before
        user.save()
    else:
        row = app_tables.card_state.get(user=user, question=app_tables.questions.get_by_id(question_id))
        if row is not None and before is None:
            row.delete()
        elif row is not None:
            row.update(box=before[1], due=date.fromisoformat(before[2]) if before[2] else None, reviews=before[3],
                       lapses=before[4], last_reviewed=datetime.fromisoformat(before[5]) if before[5] else None)
    anvil.server.session[LAST_RATE] = None
    return {"ok": True, "box": before[1] if before else 0}


def _late_day(user, day):
    """(streak, shields) once a day before the last study day turns out to have been studied too. Never lower than before.
    A shield that covered that day comes back; a run that started right after it now reaches further back."""
    streak, shields, last = user["streak"] or 0, _shields(user), user["last_active"]
    days = set()
    for row in app_tables.sessions.search(user=user):
        d = _col(row, "day") or (row["finished"].date() if row["finished"] else None)
        if d:
            days.add(d)
    if day in days or not streak:
        return streak, shields
    after = [d for d in days if day < d <= last] or [last]
    if streak > len(after):  # the run went on over this day, so a shield had covered it
        return streak + 1, shields if shields is None else min(SHIELD_MAX, shields + 1)
    if streak == len(after) and (last - day).days == len(after):  # the run began the day after
        n = 1
        while day - timedelta(days=n) in days:
            n += 1
        return streak + n, shields
    return streak, shields


def _finish_session(user, quiz_id, ratings, today=None, collection_id=None, kind=None, extra=None, sid=None, late=None):
    """Record a finished session (ratings were already saved one by one) and award XP + streak. sid = the browser's id for
    this session: a second time (its answer got lost on the way back) adds nothing. late = (day, time) for a session done
    without a signal, checked by Offline: it counts on its own day."""
    today = late[0] if late else _client_today(today)
    ratings = [r for r in (ratings if isinstance(ratings, (list, tuple)) else [])[:1000] if isinstance(r, dict) and r.get("question_id")]
    sid = _rid(sid) if not _is_guest(user) and _has("sessions", "sid") else None
    if not _is_guest(user):
        _lock(user)
    if sid and len(app_tables.sessions.search(user=user, sid=sid)):
        return {"xp_gained": 0, "streak": _current_streak(user, today), "me": _me_dict(user, today)}
    if not ratings:
        return {"xp_gained": 0, "streak": _current_streak(user, today), "me": _me_dict(user, today)}
    qz = app_tables.quizzes.get_by_id(quiz_id) if quiz_id else None
    day = today
    cards = {r["question_id"] for r in ratings}
    got = len({r["question_id"] for r in ratings if r.get("knew")})
    again = len({r["question_id"] for r in ratings if not r.get("knew")})
    xp = XP_PER_REVIEW * len(ratings) + XP_PER_GOT_IT * got

    last = user["last_active"]
    shields = _shields(user)  # None = no shields column yet: the old rules
    held, shield_used, shield_earned = shields, 0, False
    if late and last is not None and today < last:
        streak, shields = _late_day(user, today)
        today = last
    elif last is not None and today <= last:  # same day (or the device clock went back a day)
        streak, today = user["streak"] or 1, last
    elif last is not None and (today - last).days == 1:
        streak = (user["streak"] or 0) + 1
    elif last is not None and shields and 1 <= (today - last).days - 1 <= shields:
        shield_used = (today - last).days - 1  # a shield covers each missed day: the streak goes on
        shields -= shield_used
        streak = (user["streak"] or 0) + 1
    else:
        streak = 1
    if shields is not None and streak > (user["streak"] or 0) and streak % SHIELD_EVERY == 0 and shields < SHIELD_MAX:
        shields += 1
        shield_earned = True
    old_streak = user["streak"] or 0
    user.update(xp=(user["xp"] or 0) + xp, streak=streak, last_active=today)
    if shields is not None and shields != held:
        _set_shields(user, shields)
    if _is_guest(user):
        user.data["sessions"] = (user.data["sessions"] + [{
            "quiz_id": qz.get_id() if qz else None, "module": collection_id if (collection_id and not qz) else None,
            "finished": _now().isoformat(), "reviewed": len(cards), "got": got, "again": again,
            "kind": kind if kind in SESSION_KINDS else None, "extra": extra}])[-HISTORY_LIMIT:]
        user.save()
    else:
        stored = {"module": collection_id, "ratings": ratings[:500]} if (collection_id and not qz) else ratings[:500]
        if kind in SESSION_KINDS:
            stored = dict(extra or {}, kind=kind, day=day.isoformat(), ratings=ratings[:500])
        app_tables.sessions.add_row(user=user, quiz=qz, finished=late[1] if late else _now(), reviewed=len(cards), got=got,
                                    again=again, xp=xp, ratings=stored, **_session_marks(sid, day))

    # When does this learner next have something due?
    states = [s for s in _states(user).values() if s["due"] is not None]
    future = [s["due"] for s in states if s["due"] > today]
    return {"xp_gained": xp, "streak": streak, "next_due": _iso(min(future) if future else None),
            "shield_used": shield_used, "shield_earned": shield_earned, "saved_streak": old_streak + 1 if shield_used else 0,
            "shields": shields or 0,
            "due_tomorrow": sum(1 for s in states if s["due"] <= today + timedelta(days=1)),
            "me": _me_dict(user, today)}


def _session_marks(sid, day):
    """The optional columns of a session: the browser's id for it and the learner's own date."""
    out = {}
    if sid and _has("sessions", "sid"):
        out["sid"] = sid
    if _has("sessions", "day"):
        out["day"] = day
    return out


def _get_profile(user, today=None):
    today = _client_today(today)
    quizzes = _published_quizzes()
    states = _states(user)
    counts = _quiz_counts(quizzes, states, today)
    sessions = _sessions(user)
    return {
        "me": _me_dict(user, today),
        "stats": {
            "learned": sum(c["learned"] for c in counts.values()),
            "mastered": sum(c["mastered"] for c in counts.values()),
            "total_cards": sum(c["total"] for c in counts.values()),
            "reviews": sum(s["reviews"] or 0 for s in states.values()),
            "sessions": len(sessions),
            "due": sum(c["due"] for c in counts.values()),
        },
        "progress": [{"id": c["id"], "number": c["number"], "title": c["title"], "color": c["color"],
                      "learned": c["learned"], "total": c["card_count"], "due": c["due"], "complete": c["complete"]}
                     for c in _collection_summaries(quizzes, counts)],
        "history": [_session_dict(r) for r in sessions[:HISTORY_LIMIT]],
        "colors": AVATAR_COLORS,
    }


# ---------------------------------------------------------------- learner API
# Each call has a signed-in version and a guest_ version (guest progress stays in the browser session).
@anvil.server.callable(require_user=True)
def get_me(today=None):
    return _me_dict(_user(), _client_today(today))


@anvil.server.callable
def guest_get_me(today=None):
    return _me_dict(_guest(), _client_today(today))


@anvil.server.callable(require_user=True)
def update_profile(display_name=None, bio=None, avatar_color=None):
    return _update_profile(_user(), display_name, bio, avatar_color)


@anvil.server.callable
def guest_update_profile(display_name=None, bio=None, avatar_color=None):
    return _update_profile(_guest(), display_name, bio, avatar_color)


@anvil.server.callable(require_user=True)
def get_home(today=None):
    return _get_home(_user(), today)


@anvil.server.callable
def guest_get_home(today=None):
    return _get_home(_guest(), today)


@anvil.server.callable(require_user=True)
@tables.in_transaction
def save_plan(track, target_date=None, label=None, today=None, max_new=None):
    user = _user()
    _lock(user)
    return _save_plan(user, track, target_date, label, today, max_new)


@anvil.server.callable
def guest_save_plan(track, target_date=None, label=None, today=None, max_new=None):
    return _save_plan(_guest(), track, target_date, label, today, max_new)


@anvil.server.callable(require_user=True)
def get_collection(collection_id, today=None):
    return _get_collection(_user(), collection_id, today)


@anvil.server.callable
def guest_get_collection(collection_id, today=None):
    return _get_collection(_guest(), collection_id, today)


@anvil.server.callable(require_user=True)
def get_study(quiz_id=None, scope="due", today=None, collection_id=None):
    return _get_study(_user(), quiz_id, scope, today, collection_id)


@anvil.server.callable
def guest_get_study(quiz_id=None, scope="due", today=None, collection_id=None):
    return _get_study(_guest(), quiz_id, scope, today, collection_id)


@anvil.server.callable(require_user=True)
@tables.in_transaction
def rate_card(question_id, knew, today=None, rid=None, was_due=None):
    return _rate_card(_user(), question_id, knew, today, rid, None if was_due is None else bool(was_due))


@anvil.server.callable
def guest_rate_card(question_id, knew, today=None):
    return _rate_card(_guest(), question_id, knew, today)


@anvil.server.callable(require_user=True)
@tables.in_transaction
def finish_session(quiz_id, ratings, today=None, collection_id=None, kind=None, sid=None):
    return _finish_session(_user(), quiz_id, ratings, today, collection_id, kind if kind in STUDY_KINDS else None, sid=sid)


@anvil.server.callable
def guest_finish_session(quiz_id, ratings, today=None, collection_id=None, kind=None):
    return _finish_session(_guest(), quiz_id, ratings, today, collection_id, kind if kind in STUDY_KINDS else None)


@anvil.server.callable(require_user=True)
@tables.in_transaction
def undo_rating(question_id, rid=None):
    return _undo_rating(_user(), question_id, rid)


@anvil.server.callable
def guest_undo_rating(question_id):
    return _undo_rating(_guest(), question_id)


@anvil.server.callable(require_user=True)
def get_profile(today=None):
    return _get_profile(_user(), today)


@anvil.server.callable
def guest_get_profile(today=None):
    return _get_profile(_guest(), today)


# ---------------------------------------------------------------- admin: importing cards
def _clean_card(q, n):
    """Accepts a flashcard {question, answer} or a multiple-choice question (its right option becomes the answer)."""
    if not isinstance(q, dict):
        raise ValueError("card %d is not an object" % n)
    text = str(q.get("question") or q.get("text") or q.get("front") or "").strip()
    answer = str(q.get("answer") or q.get("back") or "").strip()
    options = [str(o).strip() for o in (q.get("options") or []) if str(o).strip()]
    ci = q.get("correctIndex", q.get("correct_index"))
    if isinstance(ci, str) and ci.isdigit():
        ci = int(ci)
    if not answer and isinstance(ci, int) and 0 <= ci < len(options):
        answer = options[ci]
    if not text or not answer:
        raise ValueError("card %d needs a question and an answer" % n)
    return {"text": text, "answer": answer,
            "explanation": str(q.get("explanation") or "").strip(), "concept": str(q.get("concept") or "").strip()}


def _import_one(item):
    """Create or update one quiz. Accepts the Quizbook 'quizbook-quiz/1' format or the simple format."""
    col_title = str(item.get("collection") or item.get("book") or "General").strip()
    title = str(item.get("title") or item.get("chapterTitle") or "").strip()
    if not title:
        raise ValueError("a quiz has no title (use \"title\" or \"chapterTitle\")")
    cards = [_clean_card(q, i + 1) for i, q in enumerate(item.get("questions") or item.get("cards") or [])]
    if not cards:
        raise ValueError('"%s" has no cards' % title)

    col = app_tables.collections.get(title=col_title)
    col_fields = {}
    if item.get("collection_description"):
        col_fields["description"] = str(item["collection_description"])
    if item.get("kind"):
        col_fields["kind"] = str(item["kind"])
    if re.fullmatch(r"#[0-9a-fA-F]{6}", str(item.get("color") or "")):
        col_fields["color"] = item["color"]
    if isinstance(item.get("collection_position"), (int, float)):
        col_fields["position"] = item["collection_position"]
    if col is None:
        n = len(app_tables.collections.search())
        base = dict(description="", kind="Collection", color=COLLECTION_COLORS[n % len(COLLECTION_COLORS)], position=n + 1)
        base.update(col_fields)
        col = app_tables.collections.add_row(title=col_title, published=True, created=_now(), **base)
    elif col_fields:
        col.update(**col_fields)

    qz = app_tables.quizzes.get(collection=col, title=title)
    replaced = qz is not None
    fields = dict(description=str(item.get("description") or ""), difficulty=str(item.get("difficulty") or ""),
                  card_count=len(cards), published=True,
                  source=str(item.get("source") or item.get("format") or "import"))
    if isinstance(item.get("position"), (int, float)):
        fields["position"] = item["position"]
    if qz is None:
        fields.setdefault("position", len(app_tables.quizzes.search(collection=col)) + 1)
        qz = app_tables.quizzes.add_row(collection=col, title=title, created=_now(), **fields)
        existing = []
    else:
        qz.update(**fields)
        existing = list(app_tables.questions.search(tables.order_by("position"), quiz=qz))

    # Re-importing: cards with the same question text are updated in place, so learners keep their progress.
    by_text = {}
    for row in existing:
        by_text.setdefault(row["text"], row)
    keep, new_rows = set(), []
    for i, c in enumerate(cards):
        row = by_text.pop(c["text"], None)
        if row is None:
            new_rows.append(dict(quiz=qz, position=i + 1, **c))
        else:
            row.update(position=i + 1, **c)
            keep.add(row.get_id())
    add_rows = getattr(app_tables.questions, "add_rows", None)
    if add_rows and new_rows:
        add_rows(new_rows)
    else:
        for r in new_rows:
            app_tables.questions.add_row(**r)
    for row in existing:
        if row.get_id() not in keep:
            for s in app_tables.card_state.search(question=row):
                s.delete()
            row.delete()
    return replaced, len(cards)


@tables.in_transaction
def _import_items(items):
    added = updated = n = 0
    for item in items:
        was_replaced, count = _import_one(item)
        updated += was_replaced
        added += not was_replaced
        n += count
    return "Imported %d new quiz%s and updated %d (%d cards)." % (added, "" if added == 1 else "zes", updated, n)


@anvil.server.callable(require_user=True)
def import_quiz_json(text):
    _require_admin()
    try:
        data = json.loads(str(text or "").lstrip("﻿"))
    except ValueError as e:
        return {"ok": False, "error": "That isn't valid JSON: %s" % e}
    items = data if isinstance(data, list) else data.get("quizzes", [data]) if isinstance(data, dict) else []
    if not items:
        return {"ok": False, "error": "No quizzes found in that JSON."}
    try:
        return {"ok": True, "message": _import_items(items)}
    except ValueError as e:
        return {"ok": False, "error": "Nothing was imported: %s." % e}


@anvil.server.callable(require_user=True)
def seed_demo():
    _require_admin()
    return {"ok": True, "message": _import_items(DEMO_QUIZZES)}


# ---------------------------------------------------------------- admin: managing the curriculum
# Profile → Manage curriculum (admins only): browse every module (hidden ones too), preview its cards,
# edit or delete modules, parts and cards in place, and download modules as importable JSON.
# Edits keep the same rows, so learners keep their progress on edited cards.
def _num(value):
    """A position as an int when it is a whole number (Anvil may hand back 3.0)."""
    return int(value) if isinstance(value, float) and value.is_integer() else value


def _admin_part(qz):
    return {"id": qz.get_id(), "number": _num(qz["position"]) or 0, "title": qz["title"],
            "description": qz["description"] or "", "source": qz["source"] or "",
            "published": bool(qz["published"]), "card_count": qz["card_count"] or 0}


def _admin_module(col, parts):
    return {"id": col.get_id(), "number": _num(col["position"]) or 0, "title": col["title"],
            "description": col["description"] or "", "kind": col["kind"] or "",
            "color": col["color"] or COLLECTION_COLORS[0], "published": bool(col["published"]),
            "card_count": sum(p["card_count"] for p in parts), "parts": parts}


def _admin_card(q):
    return {"id": q.get_id(), "number": _num(q["position"]) or 0, "question": q["text"], "answer": q["answer"] or "",
            "explanation": q["explanation"] or "", "concept": q["concept"] or ""}


def _module_parts(col):
    return list(app_tables.quizzes.search(tables.order_by("position"), collection=col))


def _field(fields, key, label, limit, required=False):
    value = str(fields.get(key) or "").strip()
    if required and not value:
        raise ValueError("%s can't be empty." % label)
    if len(value) > limit:
        raise ValueError("%s is too long (%d characters at most)." % (label, limit))
    return value


def _position(fields, label):
    try:
        n = int(str(fields.get("number")).strip())
    except (TypeError, ValueError):
        raise ValueError("%s number must be a whole number." % label)
    if not 0 <= n <= 9999:
        raise ValueError("%s number must be between 0 and 9999." % label)
    return n


def _admin_call(fn, *args):
    _require_admin()
    try:
        return dict(fn(*args), ok=True)
    except ValueError as e:
        return {"ok": False, "error": str(e)}


def _delete_all(rows):
    """Delete every row of a search (one call on Anvil, row by row elsewhere)."""
    delete_all = getattr(rows, "delete_all_rows", None)
    if delete_all:
        delete_all()
    else:
        for r in list(rows):
            r.delete()


def _recount(qz):
    n = len(app_tables.questions.search(quiz=qz))
    qz.update(card_count=n)
    return n


@anvil.server.callable(require_user=True)
def admin_curriculum():
    """Every module with its parts (no cards, to keep it light), hidden ones included."""
    _require_admin()
    by_col = {}
    for qz in app_tables.quizzes.search(tables.order_by("position")):
        if qz["collection"] is not None:
            by_col.setdefault(qz["collection"].get_id(), []).append(_admin_part(qz))
    return {"modules": [_admin_module(col, by_col.get(col.get_id(), []))
                        for col in app_tables.collections.search(tables.order_by("position"))],
            "colors": COLLECTION_COLORS}


def _part_cards(quiz_id):
    qz = app_tables.quizzes.get_by_id(quiz_id) if quiz_id else None
    if qz is None:
        raise ValueError("That part was not found. It may have been deleted.")
    return {"cards": [_admin_card(q) for q in app_tables.questions.search(tables.order_by("position"), quiz=qz)]}


@anvil.server.callable(require_user=True)
def admin_part_cards(quiz_id):
    return _admin_call(_part_cards, quiz_id)


def _save_module(collection_id, fields):
    col = app_tables.collections.get_by_id(collection_id) if collection_id else None
    if col is None:
        raise ValueError("That module was not found. It may have been deleted.")
    title = _field(fields, "title", "The module title", 200, required=True)
    if any(c != col for c in app_tables.collections.search(title=title)):
        raise ValueError("Another module is already called that. Module titles must be unique, "
                         "because importing a file matches modules by title.")
    color = str(fields.get("color") or "").strip()
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        raise ValueError("The colour must look like #2e4a70.")
    number = _position(fields, "The module")
    changes = dict(title=title, description=_field(fields, "description", "The description", 2000),
                   color=color, position=number, published=bool(fields.get("published")))
    if re.fullmatch(r"Module \d+", col["kind"] or ""):  # keep the "Module N" label in step with the number
        changes["kind"] = "Module %d" % number
    col.update(**changes)
    return {"module": _admin_module(col, [_admin_part(q) for q in _module_parts(col)])}


@anvil.server.callable(require_user=True)
def admin_save_module(collection_id, fields):
    return _admin_call(_save_module, collection_id, fields or {})


def _save_part(quiz_id, fields):
    qz = app_tables.quizzes.get_by_id(quiz_id) if quiz_id else None
    if qz is None:
        raise ValueError("That part was not found. It may have been deleted.")
    title = _field(fields, "title", "The part title", 200, required=True)
    if any(q != qz for q in app_tables.quizzes.search(collection=qz["collection"], title=title)):
        raise ValueError("This module already has a part called that. Part titles must be unique within a module.")
    source = _field(fields, "source", "The source link", 1000)
    qz.update(title=title, description=_field(fields, "description", "The description", 2000),
              source=source or "import", position=_position(fields, "The part"),
              published=bool(fields.get("published")))
    return {"part": _admin_part(qz)}


@anvil.server.callable(require_user=True)
def admin_save_part(quiz_id, fields):
    return _admin_call(_save_part, quiz_id, fields or {})


def _save_card(quiz_id, card_id, fields):
    """Edit a card (card_id given) or add one to the end of a part."""
    qz = app_tables.quizzes.get_by_id(quiz_id) if quiz_id else None
    if qz is None:
        raise ValueError("That part was not found. It may have been deleted.")
    card = app_tables.questions.get_by_id(card_id) if card_id else None
    if card_id and (card is None or card["quiz"] != qz):
        raise ValueError("That card was not found. It may have been deleted.")
    values = dict(text=_field(fields, "question", "The question", 2000, required=True),
                  answer=_field(fields, "answer", "The answer", 2000, required=True),
                  explanation=_field(fields, "explanation", "The explanation", 4000),
                  concept=_field(fields, "concept", "The concept", 200))
    if any(q != card for q in app_tables.questions.search(quiz=qz, text=values["text"])):
        raise ValueError("This part already has a card with exactly that question.")
    if card is None:
        last = max([q["position"] or 0 for q in app_tables.questions.search(quiz=qz)] or [0])
        card = app_tables.questions.add_row(quiz=qz, position=_num(last) + 1, **values)
    else:
        card.update(**values)
    return {"card": _admin_card(card), "card_count": _recount(qz)}


@anvil.server.callable(require_user=True)
def admin_save_card(quiz_id, card_id, fields):
    return _admin_call(_save_card, quiz_id, card_id, fields or {})


def _delete_part_rows(qz):
    """Remove a part, its cards and everyone's progress on them. Study history stays, labelled by title."""
    col = qz["collection"]
    removed = {"title": qz["title"], "module": col["title"] if col else ""}
    for s in app_tables.sessions.search(quiz=qz):
        old = s["ratings"]
        s.update(quiz=None, ratings={"removed": removed, "ratings": old if isinstance(old, list) else []})
    _delete_all(app_tables.card_state.search(quiz=qz))
    _delete_all(app_tables.questions.search(quiz=qz))
    qz.delete()


@tables.in_transaction
def _delete(kind, item_id):
    if kind == "card":
        card = app_tables.questions.get_by_id(item_id) if item_id else None
        if card is None:
            raise ValueError("That card was not found. It may already be deleted.")
        qz = card["quiz"]
        _delete_all(app_tables.card_state.search(question=card))
        card.delete()
        return {"message": "Card deleted.", "card_count": _recount(qz) if qz else 0}
    if kind == "part":
        qz = app_tables.quizzes.get_by_id(item_id) if item_id else None
        if qz is None:
            raise ValueError("That part was not found. It may already be deleted.")
        title = qz["title"]
        _delete_part_rows(qz)
        return {"message": 'Deleted the part "%s".' % title}
    if kind == "module":
        col = app_tables.collections.get_by_id(item_id) if item_id else None
        if col is None:
            raise ValueError("That module was not found. It may already be deleted.")
        title = col["title"]
        for qz in _module_parts(col):
            _delete_part_rows(qz)
        col.delete()
        return {"message": 'Deleted the module "%s".' % title}
    raise ValueError("Unknown kind of item: %s" % kind)


@anvil.server.callable(require_user=True)
def admin_delete(kind, item_id):
    return _admin_call(_delete, kind, item_id)


def _export_part(col, qz, cards):
    item = {"collection": col["title"], "collection_description": col["description"] or "",
            "collection_position": _num(col["position"]), "kind": col["kind"] or "", "color": col["color"] or "",
            "title": qz["title"], "description": qz["description"] or "", "position": _num(qz["position"]),
            "source": qz["source"] or ""}
    if qz["difficulty"]:
        item["difficulty"] = qz["difficulty"]
    item["questions"] = [{"question": q["text"], "answer": q["answer"] or "", "explanation": q["explanation"] or "",
                          "concept": q["concept"] or ""}
                         for q in sorted(cards, key=lambda q: q["position"] or 0)]
    return item


def _export(collection_id=None):
    """Modules as the same JSON as modules/*.json, so the file can be imported again."""
    if collection_id:
        col = app_tables.collections.get_by_id(collection_id)
        if col is None:
            raise ValueError("That module was not found. It may have been deleted.")
        items = [_export_part(col, qz, list(app_tables.questions.search(quiz=qz))) for qz in _module_parts(col)]
        slug = re.sub(r"[^A-Za-z0-9]+", "-", col["title"]).strip("-") or "module"
        return {"items": items, "filename": "%02d-%s.json" % (_num(col["position"]) or 0, slug)}
    by_quiz = {}
    for q in app_tables.questions.search():
        if q["quiz"] is not None:
            by_quiz.setdefault(q["quiz"].get_id(), []).append(q)
    items = []
    for col in app_tables.collections.search(tables.order_by("position")):
        items += [_export_part(col, qz, by_quiz.get(qz.get_id(), [])) for qz in _module_parts(col)]
    return {"items": items, "filename": "caf-guide-curriculum-%s.json" % _now().date().isoformat()}


@anvil.server.callable(require_user=True)
def admin_export(collection_id=None):
    return _admin_call(_export, collection_id)
