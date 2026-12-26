# StudyExtras: rehearsals (open questions against the clock), listening and printable cards, for learners and guests.
# Everyone can use each of them in a small size; the full size belongs to the one-time unlock, checked here on the server.
# None of these change a card's box or due date. After a rehearsal the learner may choose to send the missed cards back
# into the daily review (rehearsal_repeat), which is an ordinary "Still learning" rating.
import random

import anvil.server
import anvil.tables as tables
from anvil.tables import app_tables

from . import Lifetime
from . import QuizService as Q

FREE_REHEARSAL, REHEARSAL_SIZES = 5, (5, 10, 20)
SECONDS_PER_QUESTION = 45
FREE_LISTEN, LISTEN_MAX = 5, 40
FREE_PRINT, PRINT_MAX = 8, 400
MARKS = ("missed", "partly", "knew")


def _paid(user):
    return Lifetime.unlocked(None if Q._is_guest(user) else user)


def _pool(user, module_id=None):
    """(name, quizzes): one module, or the learner's track, or every module."""
    quizzes = Q._published_quizzes()
    if module_id:
        rows = [q for q in quizzes if q["collection"].get_id() == module_id]
        if not rows:
            raise ValueError("That module was not found.")
        return rows[0]["collection"]["title"], rows
    plan, _ = Q._plan(user)
    if plan:
        return Q._track(plan["track"])["title"], Q._track_quizzes(quizzes, plan["track"])
    return "Every module", quizzes


def _card(q, state, qz):
    d = Q._card_dict(q, state)
    col = qz["collection"]
    d.update(module_id=col.get_id(), module=col["title"], number=col["position"] or 0)
    return d


def _pick(user, module_id, size, seen_only):
    """size random cards of the pool: seen ones, or any. Cards are read part by part, so big pools stay quick."""
    name, quizzes = _pool(user, module_id)
    states = Q._states(user)
    by_quiz = {q.get_id(): q for q in quizzes}
    seen = [(qid, s) for qid, s in states.items() if s["quiz"] is not None and s["quiz"].get_id() in by_quiz]
    if seen_only:
        random.shuffle(seen)
        out = []
        for qid, s in seen[:size]:
            row = app_tables.questions.get_by_id(qid)
            if row is not None:
                out.append(_card(row, s, by_quiz[s["quiz"].get_id()]))
        return name, out, len(seen)
    parts = [q for q in quizzes if q["card_count"]]
    random.shuffle(parts)
    out, used = [], set()
    while parts and len(out) < size:
        for qz in list(parts):
            rows = [r for r in app_tables.questions.search(quiz=qz) if r.get_id() not in used]
            if not rows:
                parts.remove(qz)
                continue
            r = random.choice(rows)
            used.add(r.get_id())
            out.append(_card(r, states.get(r.get_id()), qz))
            if len(out) >= size:
                break
    return name, out, len(seen)


def _rehearsal_menu(user, module_id=None):
    name, quizzes = _pool(user, module_id)
    states = Q._states(user)
    ids = {q.get_id() for q in quizzes}
    seen = sum(1 for s in states.values() if s["quiz"] is not None and s["quiz"].get_id() in ids)
    past = []
    for row in Q._sessions(user):
        r = row["ratings"]
        if isinstance(r, dict) and r.get("kind") == "rehearsal":
            past.append({"finished": Q._iso(row["finished"]), "asked": row["reviewed"] or 0, "knew": row["got"] or 0,
                         "partly": int(r.get("partly") or 0), "source": r.get("source") or "", "seconds": r.get("seconds")})
            if len(past) >= 10:
                break
    return {"name": name, "seen": seen, "total": sum(q["card_count"] or 0 for q in quizzes), "past": past,
            "free_size": FREE_REHEARSAL, "sizes": list(REHEARSAL_SIZES), "seconds": SECONDS_PER_QUESTION, "paid": _paid(user)}


def _rehearsal_start(user, size, module_id=None, seen_only=False):
    size = int(size)
    if size not in REHEARSAL_SIZES:
        return {"ok": False, "error": "Please choose 5, 10 or 20 questions."}
    if size > FREE_REHEARSAL and not _paid(user):
        return {"ok": False, "locked": True, "error": "Longer rehearsals are part of lifetime access."}
    name, cards, seen = _pick(user, module_id, size, bool(seen_only))
    if not cards:
        return {"ok": False, "error": "You haven't studied any cards here yet. Include new cards, or study a part first."
                if seen_only else "There are no cards here yet."}
    return {"ok": True, "name": name, "cards": cards, "seconds": SECONDS_PER_QUESTION}


def _rehearsal_finish(user, results, source, seconds, today):
    """results = [{question_id, mark}] with mark 0 missed, 1 partly, 2 knew it."""
    clean, seen = [], set()
    for r in (results or [])[:max(REHEARSAL_SIZES)]:
        qid, mark = (r or {}).get("question_id"), (r or {}).get("mark")
        if qid and qid not in seen and mark in (0, 1, 2) and app_tables.questions.get_by_id(qid) is not None:
            seen.add(qid)
            clean.append({"question_id": qid, "knew": mark == 2, "mark": mark})
    if not clean:
        return {"ok": False, "error": "There is nothing to save yet."}
    extra = {"source": str(source or "")[:120], "partly": sum(1 for r in clean if r["mark"] == 1),
             "seconds": min(max(0, int(seconds or 0)), 36000)}
    res = Q._finish_session(user, None, clean, today, None, "rehearsal", extra)
    return dict(res, ok=True)


def _rehearsal_repeat(user, question_ids, today):
    n = 0
    for qid in list(dict.fromkeys(question_ids or []))[:max(REHEARSAL_SIZES)]:
        if app_tables.questions.get_by_id(qid) is not None:
            Q._rate_card(user, qid, False, today)
            n += 1
    Q._forget_rating()
    return {"ok": True, "cards": n}


def _listen_cards(user, module_id=None, today=None):
    """Cards to hear: the due ones first, then seen ones that hold worst, then new ones (module given: that module)."""
    today = Q._client_today(today)
    name, quizzes = _pool(user, module_id)
    states = Q._states(user)
    by_quiz = {q.get_id(): q for q in quizzes}
    paid = _paid(user)
    limit = LISTEN_MAX if paid else FREE_LISTEN
    seen = [(qid, s) for qid, s in states.items() if s["quiz"] is not None and s["quiz"].get_id() in by_quiz]
    seen.sort(key=lambda x: (not (x[1]["due"] is None or x[1]["due"] <= today), Q._hold(x[1], today)))
    out = []
    for qid, s in seen[:limit]:
        row = app_tables.questions.get_by_id(qid)
        if row is not None:
            out.append(_card(row, s, by_quiz[s["quiz"].get_id()]))
    for qz in quizzes:
        if len(out) >= limit:
            break
        for row in app_tables.questions.search(tables.order_by("position"), quiz=qz):
            if row.get_id() not in states:
                out.append(_card(row, None, qz))
                if len(out) >= limit:
                    break
    return {"ok": True, "name": name, "cards": out, "paid": paid, "free": FREE_LISTEN, "max": LISTEN_MAX}


def _print_cards(user, module_id):
    name, quizzes = _pool(user, module_id)
    paid = _paid(user)
    limit = PRINT_MAX if paid else FREE_PRINT
    out, total = [], sum(q["card_count"] or 0 for q in quizzes)
    for qz in quizzes:
        if len(out) >= limit:
            break
        for row in app_tables.questions.search(tables.order_by("position"), quiz=qz):
            out.append({"text": row["text"], "answer": row["answer"] or "", "part": qz["title"]})
            if len(out) >= limit:
                break
    col = quizzes[0]["collection"]
    return {"ok": True, "id": col.get_id(), "name": name, "number": col["position"] or 0, "cards": out, "total": total,
            "paid": paid, "source": Q._source_url(quizzes)}


def _module_by_number(number):
    try:
        row = app_tables.collections.get(position=int(number), published=True)
    except (TypeError, ValueError, tables.TableError):
        row = None
    return row.get_id() if row is not None else None


@anvil.server.callable
def module_id(number):
    """The id behind a public address like #try/16 (module numbers are public)."""
    return _module_by_number(number)


# ---- the same calls for members and for guests (state.learn picks one)
@anvil.server.callable(require_user=True)
def rehearsal_menu(module=None):
    return _rehearsal_menu(Q._user(), module)


@anvil.server.callable
def guest_rehearsal_menu(module=None):
    return _rehearsal_menu(Q._guest(), module)


@anvil.server.callable(require_user=True)
def rehearsal_start(size, module=None, seen_only=False):
    return _rehearsal_start(Q._user(), size, module, seen_only)


@anvil.server.callable
def guest_rehearsal_start(size, module=None, seen_only=False):
    return _rehearsal_start(Q._guest(), size, module, seen_only)


@anvil.server.callable(require_user=True)
@tables.in_transaction
def rehearsal_finish(results, source=None, seconds=None, today=None):
    return _rehearsal_finish(Q._user(), results, source, seconds, today)


@anvil.server.callable
def guest_rehearsal_finish(results, source=None, seconds=None, today=None):
    return _rehearsal_finish(Q._guest(), results, source, seconds, today)


@anvil.server.callable(require_user=True)
@tables.in_transaction
def rehearsal_repeat(question_ids, today=None):
    return _rehearsal_repeat(Q._user(), question_ids, today)


@anvil.server.callable
def guest_rehearsal_repeat(question_ids, today=None):
    return _rehearsal_repeat(Q._guest(), question_ids, today)


@anvil.server.callable(require_user=True)
def listen_cards(module=None, today=None):
    return _listen_cards(Q._user(), module, today)


@anvil.server.callable
def guest_listen_cards(module=None, today=None):
    return _listen_cards(Q._guest(), module, today)


@anvil.server.callable(require_user=True)
def print_cards(module):
    return _print_cards(Q._user(), module)


@anvil.server.callable
def guest_print_cards(module):
    return _print_cards(Q._guest(), module)
