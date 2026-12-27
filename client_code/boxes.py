"""The review rules, shared by the server (QuizService, Offline) and the browser (offline.py): no Anvil imports here.

A card's state is a list [box, due, reviews, lapses, last] (due = "2026-12-27", last = an ISO time in UTC, both or None).
A review is an event [at, day, knew, due, id]: when it happened (ISO time, UTC), the learner's own date, right or wrong,
whether the card was due on the screen where it was rated, and an id made by the browser.

history = {"b": state before the oldest event kept (None: the card was new), "h": events in time order, "f": first day}

    add(history, state, event)     -> (state, history, added)   puts the event where it belongs in time and works the box out
                                      again from there. The same id a second time changes nothing.
    remove(history, id)            -> (state, history) or None  takes one event out again (Undo)

That is how answers given without a signal, also on two devices, end up as if they had been given in order: every review
counts once and keeps its own time. When two devices rated the same due card, the second "Got it" counts as a review but
does not push the card out twice (it was no longer due by then).
"""
import datetime

INTERVALS = [0, 1, 3, 7, 16, 35, 90]  # days until due again, by box after "Got it" (also Pages/Study GAPS)
KEEP = 24                             # events kept per card; older ones are folded into "b"
WEAK_SIZE = 12                        # most cards in the daily weak-spot deck
WEAK_BOX = 3                          # a card in this box or higher holds well enough to leave the deck


def _date(iso):
    return datetime.date(int(iso[0:4]), int(iso[5:7]), int(iso[8:10]))


def plus(day, days):
    return (_date(day) + datetime.timedelta(days=days)).isoformat()


def step(state, event):
    """The state after one review."""
    at, day, knew, was_due = event[0], event[1], event[2], event[3]
    s = state or [0, None, 0, 0, None]
    box, due, reviews, lapses = int(s[0] or 0), s[1], int(s[2] or 0), int(s[3] or 0)
    if not knew:
        box, due = 0, day
    elif not (was_due and due is not None and due > day and reviews):  # else another device got it first that time
        box = min(box + 1, len(INTERVALS) - 1)
        due = plus(day, INTERVALS[box])
    return [box, due, reviews + 1, lapses + (0 if knew else 1), at]


def replay(history):
    state = history["b"]
    for e in history["h"]:
        state = step(state, e)
    return state


def _new_history(state, event):
    return {"b": state or None, "h": [], "f": None if state else event[1]}


def add(history, state, event):
    history = history or _new_history(state, event)
    base, events = history["b"], list(history["h"])
    if any(e[4] == event[4] for e in events):
        return replay(history), history, False
    if base and base[4] and event[0] < base[4]:
        # Older than everything kept: it can't be placed any more, so it counts as a review and the box stays.
        base = [base[0], base[1], base[2] + 1, base[3] + (0 if event[2] else 1), base[4]]
    else:
        events.append(list(event))
        events.sort(key=lambda e: e[0])
    first = history.get("f")
    if first and event[1] < first:
        first = event[1]
    while len(events) > KEEP:
        base = step(base, events.pop(0))
    history = {"b": base, "h": events, "f": first}
    return replay(history), history, True


def remove(history, event_id):
    if not history or not any(e[4] == event_id for e in history["h"]):
        return None
    events = [e for e in history["h"] if e[4] != event_id]
    history = {"b": history["b"], "h": events, "f": history.get("f")}
    return replay(history), history


# ---------------------------------------------------------------- the daily weak-spot deck
def weakness(state):
    """How badly a card needs work: often missed, often for its number of reviews, low box. 0 = not a weak spot."""
    box, reviews, lapses = state[0] or 0, state[2] or 0, state[3] or 0
    if not lapses or box >= WEAK_BOX:
        return 0
    return lapses * (1.0 + float(lapses) / max(1, reviews)) + (WEAK_BOX - box)


def pick_weak(states, size=WEAK_SIZE):
    """Card ids for the deck, worst first. states = {id: state}."""
    ranked = sorted([(-weakness(s), str(s[4] or ""), i) for i, s in states.items() if weakness(s)])
    return [i for _, _, i in ranked[:size]]


# ---------------------------------------------------------------- the plan with a date
def spread(unseen, started_today, days):
    """New cards for today so that every card is started in `days` days (today included). Days off are spread by themselves:
    the sum is made again every morning from what is left."""
    left = unseen + started_today
    return max(0, -(-left // max(1, days)) - started_today) if left else 0


def forecast(per_day, new_days, days):
    """Cards on an average and on the busiest day (new ones and their reviews) when every answer is right the first time."""
    load = [0] * max(1, days)
    for d in range(min(new_days, days)):
        when = d
        for gap in INTERVALS:
            when += gap
            if when >= days:
                break
            load[when] += per_day
    return int(round(sum(load) / float(len(load)))), max(load)


def buffer(days):
    """Days kept free of new cards before the date: a week for reviews when there is time for it."""
    return 7 if days > 14 else 0


def daily(total, unseen, started, due, days, max_new):
    """Today's set for a date `days` days away: every due review, and the new cards that make the whole track fit."""
    study = max(1, days - buffer(days))
    left = unseen + started
    need = spread(left, 0, study)                        # a day, to start every card in time
    per_day = min(need, max_new)
    new = min(spread(unseen, started, study), max(0, max_new - started))
    reach = min(left, per_day * study)
    avg, peak = forecast(per_day, min(study, -(-left // per_day)) if per_day else 0, max(1, days))
    return {"due": due, "new": new, "started": started, "size": due + new, "per_day": per_day, "study_days": study,
            "fits": reach >= left, "reach": total - left + reach, "need": need,
            "average": avg + int(round(due / float(max(1, days)))), "peak": peak}
