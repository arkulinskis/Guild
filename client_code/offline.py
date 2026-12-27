"""Study without a signal, and answers that are never lost on the way (server: Offline.py, storage: theme/assets/cg-store.js).

Every answer a member gives is written down on the device first, then sent; it is only forgotten here once the account has
it. That is on for every member. Keeping the cards themselves on the device is a choice (#offline).

    on()                  this member's answers go through here (guests and old databases: the plain calls)
    now()                 no signal right now
    rate(card, knew, due, new_id())    undo(card, id)    finish(...) -> the server's reply, or {"offline": True}
    flush()               send what is waiting; True when nothing is left
    refresh(tell)         fetch the cards and the learner's own progress to this device
    study(mode, id, scope), summary()          the same as get_study, and a small home page, from the saved copy
    open_saved()          at start-up without a signal: the member who used this device last
    sign_out()            sends what is waiting, then clears this device; False when the learner changed their mind
Times: the device's own time and date go with every answer. The server puts each answer where it belongs in time, so two
devices can be used without a signal and nothing is lost or counted twice."""
import datetime
import json
import random

import anvil.js
import anvil.server
from anvil.js import window

from . import boxes, state

PAGES = ("offline", "ways", "quick", "sounds", "packing", "wish", "quiz", "module", "review", "tough", "weak", "today")
BATCH = 60              # answers per call (server: Offline.BATCH)
LIMIT = 50              # cards in one session (server: QuizService.SESSION_LIMIT)
TOUGH = 3               # server: QuizService.TOUGH_LAPSES / TOUGH_BOX
STATES_AGE = 10 * 60    # seconds before the learner's progress is fetched again when Home opens
CARDS_AGE = 24 * 3600   # ... and the cards
_s: dict = {"store": None, "meta": None, "sending": False, "down": False, "results": {}, "changes": 0,
            "refreshing": False, "listen": None}


def _store():
    return getattr(window, "CGStore", None)


def _ready():
    """Can this browser keep things? Asked once."""
    if _s["store"] is None:
        st = _store()
        _s["store"] = bool(st and st.ready())
    return _s["store"]


def _utc():
    return str(anvil.js.new(window.Date).toISOString())


def _secs():
    return int(float(window.Date.now()) / 1000)


def _load(key):
    raw = _store().get(key)
    return json.loads(str(raw)) if raw else None


def _save_meta():
    m = _s["meta"]
    _store().set("meta:" + m["uid"], json.dumps(m))


def new_id():
    return "r" + "".join(random.choice("0123456789abcdefghijkmnpqrstuvwxyz") for _ in range(14))


# ---------------------------------------------------------------- signal
def now():
    if window.navigator.onLine is False:
        return True
    return _s["down"]


def lost():
    """A call found no signal. Look again every 20 seconds: a phone often says it is connected when it isn't, and back."""
    if not _s["down"]:
        _s["down"] = True
        window.setTimeout(anvil.js.report_exceptions(_look_again), 20000)


def back():
    _s["down"] = False


def probe():
    """Is there a signal after all? One tiny call."""
    if window.navigator.onLine is False:
        return False
    try:
        anvil.server.call_s("session_ping")
    except Exception as e:
        if is_offline_error(e):
            return False
        raise
    back()
    return True


def _look_again(*args):
    if not _s["down"]:
        return
    if probe():
        _net(True)
    else:
        window.setTimeout(anvil.js.report_exceptions(_look_again), 20000)


def is_offline_error(e):
    return isinstance(e, anvil.server.AppOfflineError) or type(e).__name__ in ("AppOfflineError", "RuntimeUnavailableError")


# ---------------------------------------------------------------- who
def on():
    me = state.me()
    return bool(me and me.get("offline") and me.get("uid") and _s["meta"])


def kept():
    """Are the cards on this device?"""
    return bool(_s["meta"] and _s["meta"].get("keep") and _s["meta"].get("saved_at"))


def meta():
    return _s["meta"] or {}


def start(me):
    """After the learner is known (start-up, sign-in): their record on this device, made on first use."""
    _s["meta"] = None
    if not me or me.get("guest") or not me.get("offline") or not me.get("uid"):
        return
    try:
        if not _ready():
            return
        m = _load("meta:" + me["uid"]) or {"uid": me["uid"], "device": "d" + new_id(), "keep": False}
        m["me"] = me
        _s["meta"] = m
        _save_meta()
        _store().set("last", json.dumps(me["uid"]))
    except Exception as e:  # storage full or blocked: answers go straight to the account
        print("offline.start: %r" % (e,))
        _s["meta"] = None


def open_saved():
    """Without a signal at start-up: the member who used this device last, if there is one."""
    try:
        if not _ready():
            return False
        uid = _load("last")
        m = _load("meta:" + uid) if uid else None
        if not m or not m.get("me"):
            return False
        _s["meta"] = m
        lost()
        state.set_me(m["me"])
        return True
    except Exception as e:
        print("offline.open_saved: %r" % (e,))
        return False


# ---------------------------------------------------------------- answers
def _event(what, **fields):
    m = _s["meta"]
    e = dict(fields, k=what, uid=m["uid"], at=_utc(), day=state.today())
    _store().push(json.dumps(e))
    _s["changes"] += 1


def rate(card, knew, due, rid):
    """Write one answer down. due = the card was due on this screen; rid = new_id(), made when the learner tapped."""
    _event("rate", id=rid, card=card, knew=bool(knew), due=bool(due))


def undo(card, rid):
    """Take an answer back: simply forget it when it was never sent, else tell the account too."""
    if not _store().unpush(rid):
        _event("undo", id=rid, card=card)
    _s["changes"] += 1


def report(card, reason, lang):
    _event("report", card=card, reason=reason, lang=lang)


def finish(quiz_id, ratings, collection_id, kind):
    """A finished session: the account's reply when there is a signal, else {"offline": True}."""
    sid = new_id()
    _event("session", id=sid, quiz_id=quiz_id, collection_id=collection_id, kind=kind, ratings=ratings)
    flush()
    return _s["results"].pop(sid, None) or {"offline": True}


def waiting():
    """{"rate": answers, "session": sessions} of this member still on the device, and how many belong to someone else."""
    if not _ready():
        return {"rate": 0, "session": 0, "others": 0}
    c = json.loads(str(_store().counts()))
    uid = meta().get("uid")
    mine = c.get(uid) or {}
    return {"rate": mine.get("rate") or 0, "session": mine.get("session") or 0,
            "others": sum(v["rate"] for k, v in c.items() if k != uid)}


def sending():
    """Is somebody sending right now? That run also takes what was written down meanwhile."""
    return _s["sending"]


def flush():
    """Send everything that is waiting, oldest first. Nothing is forgotten here before the account has confirmed it."""
    if not _s["meta"] or not state.me():
        return False
    if _s["sending"]:
        for _ in range(300):  # someone else is sending right now: wait for that, then look again
            _store().pause(100)
            if not _s["sending"]:
                break
        else:
            return False
    _s["sending"] = True
    try:
        while True:
            m, st = _s["meta"], _store()
            if not m or window.navigator.onLine is False:
                return False
            batch = json.loads(str(st.take(m["uid"], BATCH)))
            if not batch:
                return True
            res = anvil.server.call_s("offline_sync", m["device"], [{k: v for k, v in e.items() if k not in ("uid", "tried")} for e in batch],
                                      _utc(), state.today())
            back()
            if not res.get("ok"):
                print("offline_sync: %s" % res.get("error"))
                return False
            if kept():
                st.patch("states:" + m["uid"], json.dumps(res["states"]))
            st.drop(m["uid"], batch[-1]["seq"])
            _s["results"].update(res["sessions"])
            m["me"], m["synced_at"] = res["me"], _secs()
            _save_meta()
            if state.me():
                state.set_me(res["me"])
    except Exception as e:
        if is_offline_error(e):
            lost()
            return False
        from . import session_guard
        if session_guard.is_expired(e):
            raise  # the page reloads by itself; the answers are still here and go out after that
        print("offline.flush: %r" % (e,))
        return False
    finally:
        _s["sending"] = False


def flush_soon():
    if _s["meta"] and not now():
        window.setTimeout(anvil.js.report_exceptions(lambda *a: flush()), 800)


# ---------------------------------------------------------------- the copy on this device
def refresh(tell=None, cards=True):
    """Fetch this learner's progress (and the cards that changed). tell(done, total) reports on the way."""
    m = _s["meta"]
    if not m or _s["refreshing"]:
        return False
    _s["refreshing"] = True
    try:
        flush()
        st = _store()
        for _ in range(3):
            seen = _s["changes"]
            idx = anvil.server.call_s("offline_index", state.today())
            if not idx.get("ok"):
                return False
            if seen == _s["changes"]:
                break  # nothing was answered meanwhile, so this is the latest
        if cards:
            have = {x["id"]: x["stamp"] for x in json.loads(str(st.index()))}
            for i, mod in enumerate(idx["modules"]):
                if tell:
                    tell(i, len(idx["modules"]))
                r = anvil.server.call_s("offline_module", mod["id"], have.get(mod["id"]))
                if r.get("stamp") and not r.get("same"):
                    st.set("mod:" + mod["id"], json.dumps(r))
                if not r.get("gone"):
                    have.pop(mod["id"], None)
            for old in have:
                st.remove("mod:" + old)
            m["cards_at"] = _secs()
        if _s["meta"] is not m:
            return False  # signed out meanwhile
        st.set("states:" + m["uid"], json.dumps(idx["states"]))
        m.update(keep=True, saved_at=_secs(), plan=idx["plan"], me=idx["me"])
        _save_meta()
        if tell:
            tell(len(idx["modules"]), len(idx["modules"]))
        return True
    finally:
        _s["refreshing"] = False


def refresh_soon():
    """Home opened with a signal: bring the copy up to date in the background when it is getting old."""
    if not kept() or now():
        return
    age, cards = _secs() - (meta().get("saved_at") or 0), _secs() - (meta().get("cards_at") or 0) > CARDS_AGE
    if age > STATES_AGE or cards:
        def go(*args):
            try:
                refresh(None, cards)
            except Exception as e:
                if is_offline_error(e):
                    lost()
                print("offline.refresh: %r" % (e,))
        window.setTimeout(anvil.js.report_exceptions(go), 1500)


def forget_cards():
    """Take the cards off this device again. Answers still waiting stay until they are sent."""
    m, st = _s["meta"], _store()
    for x in json.loads(str(st.index())):
        st.remove("mod:" + x["id"])
    st.remove("states:" + m["uid"])
    for k in ("saved_at", "cards_at", "plan"):
        m.pop(k, None)
    m["keep"] = False
    _save_meta()


def _progress():
    """{card: [box, due, reviews, lapses, last, first day]} with the waiting answers put in."""
    m, st = _s["meta"], _store()
    states = _load("states:" + m["uid"]) or {}
    events = json.loads(str(st.queued(m["uid"], 100000)))
    undone = {e["id"] for e in events if e["k"] == "undo"}
    for e in events:
        if e["k"] == "rate" and e["id"] not in undone:
            old = states.get(e["card"])
            first = (old[5] if len(old) > 5 else None) if old else e["day"]
            states[e["card"]] = boxes.step(old[:5] if old else None, [e["at"], e["day"], e["knew"], e["due"], e["id"]]) + [first]
    return states


def _is_due(s, today):
    return not s or not s[1] or s[1] <= today


def _tough(s):
    return s[3] >= TOUGH and s[0] < TOUGH


def summary():
    """The numbers for the page without a signal: modules with what is due and new, and today's sets."""
    today, states, mods = state.today(), _progress(), json.loads(str(_store().index()))
    out, live, due_all = [], set(), 0
    for m in mods:
        ids = [i for p in m["parts"] for i in p["ids"]]
        live.update(ids)
        due = len([i for i in ids if i in states and _is_due(states[i], today)])
        due_all += due
        out.append({"id": m["id"], "number": m["number"], "title": m["title"], "total": len(ids), "due": due,
                    "new": len([i for i in ids if i not in states]),
                    "parts": [{"id": p["id"], "title": p["title"], "total": len(p["ids"])} for p in m["parts"]]})
    mine = {i: s for i, s in states.items() if i in live}
    return {"modules": out, "due": due_all, "weak": len(boxes.pick_weak(mine)), "tough": len([1 for s in mine.values() if _tough(s)]),
            "today": _today_set(mods, mine, today), "size": sum(m["size"] for m in mods), "cards": len(live)}


def _today_set(mods, states, today):
    plan = meta().get("plan")
    if not plan or not plan.get("target_date"):
        return None
    days = state.days_until(plan["target_date"])
    if days < 1:
        return None
    parts = {p["id"]: p["ids"] for m in mods for p in m["parts"]}
    ids = [i for q in plan["order"] for i in parts.get(q, [])]
    unseen = [i for i in ids if i not in states]
    t = boxes.daily(len(ids), len(unseen), len([i for i in ids if i in states and states[i][5:] == [today]]),
                    len([1 for s in states.values() if _is_due(s, today)]), days, plan.get("max_new") or 20)
    return dict(t, title=plan["title"], days=days, new_ids=unseen[:t["new"]])


def study(mode, item, scope):
    """The same answer as get_study, from this device. None when that part isn't saved here."""
    today, states, mods = state.today(), _progress(), json.loads(str(_store().index()))
    parts, info = [], None
    for m in mods:
        for p in m["parts"]:
            if mode == "quiz" and p["id"] == item:
                info = {"id": p["id"], "title": p["title"], "description": p["description"], "source": p["source"], "number": m["number"],
                        "collection_id": None, "collection_title": m["title"]}
                parts = [p]
        if mode == "module" and m["id"] == item:
            info = {"id": None, "module_id": m["id"], "number": m["number"], "title": m["title"], "collection_id": None,
                    "description": "Every part of this module, in order.", "collection_title": m["title"], "source": ""}
            parts = m["parts"]
    if mode in ("quiz", "module"):
        if info is None:
            return None
        ids = [i for p in parts for i in p["ids"]]
        old = sorted([i for i in ids if i in states and (scope == "all" or _is_due(states[i], today))], key=lambda i: states[i][1] or "")
        chosen = old + [i for i in ids if i not in states]
    else:
        ids = [i for m in mods for p in m["parts"] for i in p["ids"] if i in states]
        mine = {i: states[i] for i in ids}
        due = sorted([i for i in ids if _is_due(states[i], today)], key=lambda i: states[i][1] or "")
        if mode == "tough":
            chosen, title, text = sorted([i for i in ids if _tough(states[i])], key=lambda i: -states[i][3]), "Tough cards", "The cards you miss most, worst first."
        elif mode == "weak":
            chosen, title, text = boxes.pick_weak(mine), "Weak spots", "Today's deck: the cards you miss most, worst first."
        elif mode == "today":
            t = _today_set(mods, mine, today)
            new = t["new_ids"] if t else []
            room = min(len(new), max(LIMIT - len(due), LIMIT // 2))
            chosen = due[:LIMIT - room] + new[:room]
            title, text = "Today's set", "Due reviews first, then the new cards for today."
        else:
            chosen, title, text = due, "Daily review", "Due cards from all your modules."
        info = {"id": None, "title": title, "description": text, "collection_id": None, "collection_title": "Offline"}
    chosen = chosen[:LIMIT]
    texts = json.loads(str(_store().cards(json.dumps(chosen))))
    cards = []
    for i in chosen:
        c, s = texts.get(i), states.get(i)
        if c:
            cards.append(dict(c, box=s[0] if s else 0, is_new=s is None, due=_is_due(s, today)))
    later = [states[i][1] for i in ids if i in states and states[i][1] and states[i][1] > today]
    return {"quiz": info, "scope": scope, "cards": cards, "from_device": True, "counts": {
        "total": len(ids), "learned": len([i for i in ids if i in states and states[i][0]]), "limit": LIMIT,
        "due": len([i for i in ids if i in states and _is_due(states[i], today)]), "new": len([i for i in ids if i not in states]),
        "next_due": min(later) if later else None}}


# ---------------------------------------------------------------- sign-out
def clear():
    """Everything of this member off this device, with what the public pages kept here (ticks, best rounds)."""
    uid = meta().get("uid")
    _s["meta"] = None
    if _ready():
        _store().clear(uid)
    for key in ("packing", "quick", "partner"):
        try:
            window.localStorage.removeItem("qb." + key)
        except Exception:
            pass


def sign_out():
    """Before signing out: send what is waiting; ask when that isn't possible. Then clear the device."""
    from anvil import alert
    if not _s["meta"]:
        clear()
        return True
    if not flush():
        w = waiting()
        if w["rate"] or w["session"]:
            keep = alert("%s on this device hasn't reached your account yet, because there is no signal. Signing out now deletes it."
                         % (state.plural(w["rate"], "answer") if w["rate"] else "A finished session"), title="Sign out anyway?",
                         buttons=[("Stay signed in", True), ("Delete and sign out", False)], role="app-dialog", dismissible=False)
            if keep is not False:
                return False
    if not now():
        try:
            anvil.server.call_s("offline_forget", meta().get("device"))
        except Exception:
            pass
    clear()
    return True


# ---------------------------------------------------------------- the signal comes and goes
def _net(is_on):
    if not is_on:
        lost()
        if _s["listen"]:
            _s["listen"](False)
        return
    back()
    if state.me() and _s["meta"]:
        flush()
    if _s["listen"]:
        _s["listen"](True)


def listen(fn):
    """fn(True/False) when the signal comes back or goes (the open page redraws itself)."""
    _s["listen"] = fn


def watch():
    st = _store()
    if st:
        st.onNet = anvil.js.report_exceptions(_net)
