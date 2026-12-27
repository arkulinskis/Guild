import random

from anvil import *
import anvil.js
import anvil.server
from anvil.js import window

from ._anvil_designer import StudyTemplate
from ... import boxes, compare, offline, router, state

REQUEUE_GAP = 3   # a "still learning" card returns after this many other cards
MAX_REPEATS = 2   # ...at most this many extra times per session
GAPS = boxes.INTERVALS  # days until a card returns, by box (shared with the server)
SIZES = (10, 25, 50)  # session size switch (50 = the server's SESSION_LIMIT, the old behaviour)
LIGHT_DAY = 25        # #review/light: Home's "welcome back" card asks for a lighter session


class Study(StudyTemplate):
    """An active-recall session (Operate). Six addresses, one page:
        #quiz/<id>     one part          #module/<id>  every part of a module, in order
        #review        the daily review of due cards from every module
        #tough         the cards missed three times or more; practising one early never moves its date
        #weak          today's deck of weak spots, made by itself from the cards missed most (boxes.pick_weak)
        #today         the plan's set for today: due reviews and the new cards that keep the date reachable
    Screens: intro -> card (question; Space or a click shows the answer; rate yourself) -> summary.
    "Got it" sends the card further out (1, 3, 7, 16 ... days); "Still learning" brings it back later in this session
    and keeps it due. No multiple choice, ever: active recall is the point.

    Every rating is saved as it happens, one after another, without holding up the next card; the summary waits for the queue,
    then the finished session awards XP and the streak. Members: each rating is written down on the device first and sent
    from there (offline.py), so a lost signal loses nothing and the session goes on. Guests: rate_card straight away.
    On the answer side: the public source, a one-tap error report (CardCare.py), and French when an admin approved it.
    Keys: Space/Enter shows the answer, 1 = still learning, 2 = got it, U = undo the last rating.
    Type my answers (remembered on this device as "typeIt"): a box to write in; after the answer shows, compare.py marks
    the key words that were named. The learner still rates the card, and nothing typed is saved.
    Session size 10 · 25 · 50 (remembered on this device as "sessSize"): the session takes the first cards of the list,
    which comes most overdue first. #review/light (the "welcome back" card) caps it at 25 without changing the setting."""

    def __init__(self, args=(), mode="review", **properties):
        super().__init__(**properties)
        self.mode = mode
        self.quiz_id = args[0] if mode == "quiz" and args else None
        self.collection_id = args[0] if mode == "module" and args else None
        self._last: dict = {}  # the state before the latest rating (undo)
        self._queue, self._busy, self._finish_pending, self._save_failed = [], False, False, False
        self._by_id: dict = {}
        self._reported: dict = {}  # cards reported in this session, with the reason picked
        self.card: dict = {}
        self.queue: list = []
        self.revealed = False
        self.screen = ""
        self._keys = anvil.js.report_exceptions(self._key)
        self._pump_soon = anvil.js.report_exceptions(self._pump)
        state.heading(self.title, 1)
        state.heading(self.done_title, 1)
        state.live(self.next_label)
        self.shuffle_box.checked = bool(state.store_get("shuffle", False))
        self.type_box.checked = bool(state.store_get("typeIt", False))
        state.set_control_attr(self.typed_box, "aria-label", "Your answer")
        state.set_control_attr(self.typed_box, "rows", "2")
        state.set_control_attr(self.typed_box, "spellcheck", "false")
        try:
            size = int(state.store_get("sessSize", 50) or 50)
        except (TypeError, ValueError):
            size = 50
        self.size = size if size in SIZES else 50
        if mode == "review" and args and args[0] == "light":
            self.size = min(self.size, LIGHT_DAY)
        self.french = state.store_get("cardLang") == "fr"
        self.data: dict = self._load(mode if mode in ("tough", "weak", "today") else "due") or {}
        if not self.data:
            self._show("missing")
        else:
            self._intro()

    def _load(self, scope):
        if self.mode in ("quiz", "module") and not (self.quiz_id or self.collection_id):
            return None
        here = offline.on() and offline.kept()
        if here and offline.now():
            return offline.study(self.mode, self.quiz_id or self.collection_id, scope)
        try:
            if offline.on():
                offline.flush()  # answers still on this device first, so the list below knows about them
            return state.learn("get_study", self.quiz_id, scope, state.today(), self.collection_id)
        except anvil.server.AppOfflineError:
            offline.lost()
            if here:
                return offline.study(self.mode, self.quiz_id or self.collection_id, scope)
            raise
        except Exception as e:
            if "not found" in str(e):  # the part or module was removed or hidden
                return None
            raise

    # ------------------------------------------------------------ helpers
    def _show(self, which):
        self.intro.visible = which == "intro"
        self.card_view.visible = which == "card"
        self.done_view.visible = which == "done"
        self.missing.visible = which == "missing"
        self.screen = which

    def _quiz(self):
        return (self.data or {}).get("quiz") or {}

    def _back(self):
        """Where Back/Done goes: the module page, or Home for the daily review."""
        cid = self._quiz().get("collection_id")
        return (router.href("collection", cid), self._quiz().get("collection_title") or "Back") if cid else (router.href("home"), "Learning path")

    def _set_back(self, link, text_node):
        url, text = self._back()
        state.set_attr(link, "href", url)
        self.dom_nodes[text_node].textContent = text

    # ------------------------------------------------------------ intro
    def _intro(self):
        self._show("intro")
        q, c, cards = self._quiz(), self.data.get("counts") or {}, self.data.get("cards") or []
        mixed = not q.get("id") and not q.get("module_id")
        n = self.dom_nodes
        self._set_back(self.back_link, "back_text")
        state.set_attr(self.back_button, "href", self._back()[0])
        self.title.text = q.get("title") or ""
        self.description.text = q.get("description") or ""
        self.description.visible = bool(q.get("description"))
        if self.mode in ("tough", "weak"):
            ctx = "A card that isn't due yet keeps its date when you get it right. Miss it and it goes back to today."
        elif self.mode == "today":
            ctx = "Skipped a day? The cards are simply spread over the days that are left."
        elif mixed:
            ctx = "Spaced repetition: cards come back just before you would forget them."
        elif q.get("number"):
            ctx = "Module %d · %s." % (q["number"], "whole module" if q.get("module_id") else (q.get("collection_title") or ""))
        else:
            ctx = (q.get("collection_title") or "") + "."
        n["context_text"].textContent = ctx
        self.source_part.visible = bool(q.get("source"))
        if q.get("source"):
            from ..Collection import host_of
            state.set_attr(self.source_link, "href", q["source"])
            n["source_host"].textContent = host_of(q["source"]) or q["source"]
        self.counts.visible = not mixed
        n["c_total"].textContent = state.plural(c.get("total") or 0, "card")
        n["c_learned"].textContent = "%d learned" % (c.get("learned") or 0)
        n["c_due"].textContent = "%d due" % (c.get("due") or 0)
        n["c_due"].hidden = not c.get("due")
        n["c_new"].textContent = "%d new" % (c.get("new") or 0)
        n["c_new"].hidden = not c.get("new")
        self.ready.visible = bool(cards)
        self.caught_up.visible = not cards
        if cards:
            self._draw_size()
            chosen = cards[:self.size]
            n_new = len([x for x in chosen if x.get("is_new")])
            n_rev = len(chosen) - n_new
            self.start_button.text = "Start · " + state.plural(len(chosen), "card")
            parts = [p for p in [("%d to review" % n_rev) if n_rev else "", ("%d new" % n_new) if n_new else ""] if p]
            more = len(cards) > len(chosen) or (c.get("limit") and len(cards) >= c["limit"])
            n["start_note"].textContent = " · ".join(parts) + (" · the rest wait for your next session" if more else "")
        else:
            head, text = {"tough": ("No tough cards", "Cards you miss three times or more collect here."),
                          "weak": ("No weak spots", "When you miss a card, it joins the next day's deck by itself."),
                          "today": ("Today's set is done", "Tomorrow brings the next one.")}.get(self.mode, ("All caught up", ""))
            n["caught_h"].textContent = head
            n["next_text"].textContent = text or ((self._due_text(c["next_due"]) + ".") if c.get("next_due") else "Nothing is due.")
            self.all_button.visible = not mixed and bool(c.get("total"))
            self.all_button.text = "Study all %s anyway" % state.plural(c.get("total") or 0, "card")

    @staticmethod
    def _due_text(iso, count=0):
        if not iso:
            return ""
        when = state.when(iso)
        return ("%s due %s" % (state.plural(count, "card"), when)) if count else "Next card due " + when

    def _draw_size(self):
        cards = self.data.get("cards") or []
        self.size_row.visible = len(cards) > SIZES[0]  # 10 cards or fewer: nothing to choose
        for el, size in ((self.sz10, 10), (self.sz25, 25), (self.sz50, 50)):
            el.classes["on"] = size == self.size

    def size_click(self, event):
        self.size = int(event.currentTarget.getAttribute("data-n"))
        state.store_set("sessSize", self.size)
        self._intro()

    @handle("shuffle_box", "change")
    def shuffle_box_change(self, **event_args):
        state.store_set("shuffle", bool(self.shuffle_box.checked))

    @handle("type_box", "change")
    def type_box_change(self, **event_args):
        state.store_set("typeIt", bool(self.type_box.checked))

    @handle("start_button", "click")
    def start_button_click(self, **event_args):
        self._start((self.data.get("cards") or [])[:self.size])

    @handle("all_button", "click")
    def all_button_click(self, **event_args):
        self.all_button.enabled = False
        try:
            d = self._load("all")
        finally:
            self.all_button.enabled = True
        if d:
            self.data = d
            self._start((d.get("cards") or [])[:self.size])

    # ------------------------------------------------------------ the session
    def _start(self, cards):
        live = []
        for c in cards:  # one live copy per card, so its level carries over into "go again"
            if c["id"] not in self._by_id:
                self._by_id[c["id"]] = dict(c)
            live.append(self._by_id[c["id"]])
        if self.shuffle_box.checked:
            random.shuffle(live)
        self.queue = live
        self.total = len(live)
        self.ratings, self.seen, self.repeats, self._last = [], {}, {}, {}
        self._next()
        self._focus_card()

    def _focus_card(self):
        """Ready for the next card: the answer box when typing, else the Show answer button."""
        state.focus(self.typed_box if self.type_box.checked else self.reveal_button)

    def _remaining(self):
        ids = {c["id"] for c in self.queue}
        if self.card:
            ids.add(self.card["id"])
        return len(ids)

    def _next(self):
        self.card = self.queue.pop(0) if self.queue else {}
        self.revealed = False
        if not self.card:
            self._finish()
            return
        self.typed_box.text = ""
        self._show("card")
        self._draw_card()

    def _draw_card(self):
        c, n = self.card, self.dom_nodes
        left = self._remaining()
        done = self.total - left
        self.stop_button.text = "Finish" if self.ratings else "Stop"
        n["q_title"].textContent = self._quiz().get("title") or ""
        n["left"].textContent = "%d left" % left
        pct = int(100.0 * done / max(1, self.total))
        n["sess_fill"].style.width = "%d%%" % pct
        n["sess_bar"].setAttribute("aria-valuenow", str(pct))
        n["m_concept"].textContent = c.get("concept") or ""
        n["m_concept"].hidden = not c.get("concept")
        n["m_part"].textContent = c.get("quiz_title") or ""
        n["m_part"].hidden = not c.get("quiz_title")
        n["m_new"].hidden = not (c.get("is_new") and c["id"] not in self.seen)
        n["m_again"].hidden = not self.repeats.get(c["id"])
        box = c.get("box") or 0
        for i, dot in enumerate((n["d1"], n["d2"], n["d3"], n["d4"], n["d5"])):
            dot.className = "on" if box >= i + 1 else ""
        n["level"].setAttribute("aria-label", "Level %d of 5" % min(box, 5))
        fr = c.get("fr") if self.french else None
        shown = fr or c
        self.lang_button.visible = bool(c.get("fr"))
        self.lang_button.text = "English" if fr else "Français"
        self.qtext.text = shown.get("text") or ""
        for part in (self.qtext, self.answer, self.explanation):
            state.set_attr(part, "lang", "fr-CA" if fr else None)
        self.front.classes["clickable"] = not self.revealed
        self.reveal_row.visible = not self.revealed
        typing = bool(self.type_box.checked)
        self.typed_part.visible = typing and not self.revealed
        self.undo_button.visible = bool(self._last)
        self.back_side.visible = self.revealed
        if self.revealed:
            self.answer.text = shown.get("answer") or ""
            self._draw_source(c)
            typed = (self.typed_box.text or "").strip()
            self.compare_part.visible = typing
            self.answer.visible = not (typing and typed)
            if typing:
                r = compare.check(typed, shown.get("answer") or "")
                n["cmp_text"].textContent = r["text"]
                n["cmp_answer"].innerHTML = r["html"] if typed else ""
                n["cmp_typed"].textContent = typed
                n["cmp_typed_row"].hidden = n["cmp_key"].hidden = not typed
            self.explanation.text = shown.get("explanation") or ""
            self.explanation.visible = bool(shown.get("explanation"))
            d = GAPS[min(box + 1, len(GAPS) - 1)]
            n["gap_text"].textContent = "its date stays the same" if self._keeps_date() else "see it again in " + ("1 day" if d == 1 else "%d days" % d)
            n["keys"].innerHTML = "<kbd>1</kbd> still learning · <kbd>2</kbd> got it" + (" · <kbd>U</kbd> undo the last one" if self._last else "")
        else:
            n["keys"].innerHTML = ("<kbd>Enter</kbd> show answer" if typing else "<kbd>Space</kbd> show answer") + (
                " · <kbd>U</kbd> undo" if self._last and not typing else "")

    def _keeps_date(self):
        """Tough cards and weak spots practised before they are due: "Got it" is good practice, but it must not push the card out early."""
        return self.mode in ("tough", "weak") and not self.card.get("due")

    # ------------------------------------------------------------ the source, a report, French
    def _draw_source(self, c):
        from ..Collection import host_of
        n, src = self.dom_nodes, c.get("src") or self._quiz().get("source") or ""
        n["card_src"].hidden = not src
        if src:
            n["card_src"].setAttribute("href", src)
            n["card_src_host"].textContent = host_of(src) or "the source"
        sent = self._reported.get(c["id"])
        self.report_button.visible = sent is None
        self.report_part.visible = sent is not None
        for key in ("wrong", "old", "unclear", "typo", "french"):
            el = getattr(self, "why_" + key)
            el.classes["on"] = key == sent
            state.set_attr(el, "aria-pressed", "true" if key == sent else "false")
        self.why_french.visible = bool(c.get("fr"))

    def _report(self, reason):
        c, lang = self.card, "fr" if self.french and self.card.get("fr") else "en"
        try:
            if offline.on() and offline.now():
                offline.report(c["id"], reason, lang)
            elif not state.call(("guest_" if state.is_guest() else "") + "report_card", c["id"], reason, lang):
                return
        except anvil.server.AppOfflineError:
            offline.lost()
            if not offline.on():
                state.toast("No signal. Please report it again later.", "error")
                return
            offline.report(c["id"], reason, lang)
        self._reported[c["id"]] = reason or ""
        if self.card is c and self.revealed:
            self._draw_source(c)

    @handle("report_button", "click")
    def report_button_click(self, **event_args):
        self._report(None)

    def why_click(self, event):
        self._report(event.currentTarget.getAttribute("data-w"))

    @handle("lang_button", "click")
    def lang_button_click(self, **event_args):
        self.french = not self.french
        state.store_set("cardLang", "fr" if self.french else "en")
        self._draw_card()

    def _reveal(self):
        if self.screen == "card" and not self.revealed:
            self.revealed = True
            self._draw_card()
            getattr(anvil.js.get_dom_node(self.back_side), "focus")()  # screen readers read the answer next

    def front_click(self, event):
        if not self.revealed and not event.target.closest("button, textarea"):
            self._reveal()

    @handle("reveal_button", "click")
    def reveal_button_click(self, **event_args):
        self._reveal()

    def again_click(self, event):
        self._rate(False)

    def got_click(self, event):
        self._rate(True)

    def _rate(self, knew):
        if self.screen != "card" or not self.revealed:
            return
        c = self.card
        saved = not (knew and self._keeps_date())
        rid, was_due = offline.new_id(), bool(c.get("due"))
        self._last = {"card": c, "box": c.get("box") or 0, "due": c.get("due"), "saved": saved, "rid": rid, "queue": list(self.queue),
                      "seen": dict(self.seen), "repeats": dict(self.repeats), "typed": self.typed_box.text or ""}
        self.ratings.append({"question_id": c["id"], "knew": knew, "first": c["id"] not in self.seen})
        self.seen[c["id"]] = True
        if saved:
            self._queue.append(("rate_card", c["id"], knew, rid, was_due))
            window.setTimeout(self._pump_soon, 0)  # saved in the background, in order
        if knew:
            c["box"] = min((c.get("box") or 0) + 1, 6) if saved else (c.get("box") or 0)
        else:
            c["box"], c["due"] = 0, True
            if self.repeats.get(c["id"], 0) < MAX_REPEATS:
                self.repeats[c["id"]] = self.repeats.get(c["id"], 0) + 1
                self.queue.insert(min(REQUEUE_GAP, len(self.queue)), c)
        self._next()
        if self.screen == "card":
            self._focus_card()

    def _undo(self):
        """Take the latest rating back: the card returns with its answer showing, ready to be rated again."""
        last = self._last
        if self.screen != "card" or not last:
            return
        self._last = {}
        c = last["card"]
        c["box"], c["due"] = last["box"], last["due"]
        self.queue, self.seen, self.repeats = last["queue"], last["seen"], last["repeats"]
        self.ratings.pop()
        if last["saved"]:
            self._queue.append(("undo_rating", c["id"], None, last["rid"], None))
            window.setTimeout(self._pump_soon, 0)
        self.card, self.revealed = c, True
        self.typed_box.text = last["typed"]
        self._draw_card()
        getattr(anvil.js.get_dom_node(self.back_side), "focus")()

    @handle("undo_button", "click")
    def undo_button_click(self, **event_args):
        self._undo()

    def _pump(self, *args):
        """Save the queued ratings one after another (no spinner, the next card is already showing)."""
        if self._busy:
            return
        self._busy = True
        written = False
        try:
            while self._queue:
                fn, qid, knew, rid, was_due = self._queue.pop(0)
                if offline.on():
                    try:
                        if fn == "rate_card":
                            offline.rate(qid, knew, was_due, rid)
                        else:
                            offline.undo(qid, rid)
                        written = True
                        continue
                    except Exception as e:  # this device can't write it down (full, blocked): straight to the account
                        print("offline write: %r" % (e,))
                try:
                    if state.is_guest():
                        args = (qid, knew, state.today()) if fn == "rate_card" else (qid,)
                    else:
                        args = (qid, knew, state.today(), rid, was_due) if fn == "rate_card" else (qid, rid)
                    res = anvil.server.call_s(("guest_" if state.is_guest() else "") + fn, *args)
                    if isinstance(res, dict) and res.get("ok") is False:
                        state.toast(res.get("error") or "That didn't work.", "error")
                    elif isinstance(res, dict) and not self._queue and res.get("box") is not None and qid in self._by_id:
                        self._by_id[qid]["box"] = res["box"]
                except Exception as e:
                    if not self._save_failed:
                        state.toast("Could not save a rating: %s" % e, "error")
                    self._save_failed = True
        finally:
            self._busy = False
        if self._finish_pending and not self._queue:
            self._finish_pending = False
            self._save_session()
        elif written and not offline.now() and not offline.sending():
            offline.flush()

    @handle("stop_button", "click")
    def stop_button_click(self, **event_args):
        if self.ratings:
            self.queue = []
            self.card = {}
            self._finish()
        else:
            self._intro()

    # ------------------------------------------------------------ the summary
    def _finish(self):
        if not self.ratings:
            self._intro()
            return
        self._show("done")
        n = self.dom_nodes
        first, last, order = {}, {}, []
        for r in self.ratings:
            if r["question_id"] not in first:
                first[r["question_id"]] = r["knew"]
                order.append(r["question_id"])
            last[r["question_id"]] = r["knew"]
        total = len(order)
        first_try = len([i for i in order if first[i]])
        still = [i for i in order if not last[i]]
        recovered = total - first_try - len(still)
        self.still_cards = [self._by_id[i] for i in still if i in self._by_id]
        self._set_back(self.done_back, "done_back_text")
        self.done_title.text = "%s · session complete" % (self._quiz().get("title") or "")
        n["n_reviewed"].textContent = str(total)
        n["n_reviewed_k"].textContent = "card reviewed" if total == 1 else "cards reviewed"
        n["split_g"].style.width = "%.2f%%" % (100.0 * (total - len(still)) / total)
        n["split_a"].style.width = "%.2f%%" % (100.0 * len(still) / total)
        n["r_first"].textContent = "%d got it first time" % first_try
        n["r_recovered"].textContent = "%d after another look" % recovered
        n["r_recovered"].hidden = not recovered
        n["r_still"].textContent = "%d still learning" % len(still)
        n["r_still"].hidden = not still
        self.next_label.text = ""
        n["shield_note"].hidden = True
        self.gains_saving.visible, self.gains.visible = True, False
        self.again_all_button.visible = bool(self.still_cards)
        self.again_all_button.text = "Go again with the %s I'm still learning" % state.plural(len(self.still_cards), "card")
        self.done_button.role = ["btn"] if self.still_cards else ["btn", "btn-primary"]
        self.still_part.visible = bool(self.still_cards)
        self.still_panel.items = self.still_cards
        self._still_count = len(still)
        self._finish_pending = True
        window.setTimeout(self._pump_soon, 0)

    def _save_session(self):
        ratings = [{"question_id": r["question_id"], "knew": r["knew"], "first": r["first"]} for r in self.ratings]
        n = self.dom_nodes
        kind = self.mode if self.mode in ("tough", "weak", "today") else None
        try:
            if offline.on():
                res = offline.finish(self._quiz().get("id"), ratings, self.collection_id, kind)
            elif state.is_guest():
                res = state.learn("finish_session", self._quiz().get("id"), ratings, state.today(), self.collection_id, kind) or {}
            else:
                res = state.learn("finish_session", self._quiz().get("id"), ratings, state.today(), self.collection_id, kind, offline.new_id()) or {}
        except Exception as e:
            self.gains_saving.visible, self.gains.visible = False, True
            for key in ("g_xp", "g_streak", "g_saved"):
                n[key].hidden = True
            n["g_failed"].hidden = False
            state.toast("Could not save the session: %s" % e, "error")
            return
        if res.get("me"):
            state.set_me(res["me"])
            shell = getattr(self, "layout", None)
            if shell is not None and hasattr(shell, "refresh"):
                shell.refresh(router.current())  # XP and streak in the header
        self.gains_saving.visible, self.gains.visible = False, True
        n["g_xp"].textContent = "+%d XP" % (res.get("xp_gained") or 0)
        n["g_xp"].hidden = not res.get("xp_gained")
        n["g_streak"].textContent = "🔥 %d-day streak" % (res.get("streak") or 0)
        n["g_streak"].hidden = not res.get("streak")
        n["g_saved"].hidden = bool(res.get("xp_gained") or res.get("streak"))
        n["g_saved"].textContent = "Saved on this device" if res.get("offline") else "Saved"
        n["g_failed"].hidden = True
        if res.get("shield_used"):
            n["shield_text"].textContent = "Shield used: your %d-day streak is safe." % (res.get("streak") or 0)
        elif res.get("shield_earned"):
            n["shield_text"].textContent = "You earned a shield. It covers a missed day, so one day off won't break your streak."
        n["shield_note"].hidden = not (res.get("shield_used") or res.get("shield_earned"))
        if res.get("offline"):
            self.next_label.text = "No signal right now. Your answers, XP and today's streak join your account when it is back."
        elif self._still_count:
            self.next_label.text = "Cards you are still learning stay due, so they will be in your next review."
        elif res.get("next_due"):
            self.next_label.text = self._due_text(res["next_due"]) + ". Come back then to keep the streak going."

    @handle("again_all_button", "click")
    def again_all_button_click(self, **event_args):
        self._start(self.still_cards)

    @handle("done_button", "click")
    def done_button_click(self, **event_args):
        window.location.hash = self._back()[0]

    # ------------------------------------------------------------ keyboard
    def _key(self, event):
        k = getattr(event, "key", None)  # browser autofill fires "keydown" events that carry no key
        if not k or self.screen != "card" or getattr(event, "ctrlKey", False) or getattr(event, "metaKey", False) or getattr(event, "altKey", False):
            return
        tag = str(getattr(event.target, "tagName", "") or "")
        if tag == "TEXTAREA" and k == "Enter" and not getattr(event, "shiftKey", False) and not self.revealed:
            event.preventDefault()  # Enter compares the typed answer; Shift+Enter is a new line
            self._reveal()
            return
        if tag in ("INPUT", "TEXTAREA", "SELECT"):
            return
        if k in ("u", "U") and self._last:
            event.preventDefault()
            self._undo()
            return
        if not self.revealed and k in (" ", "Enter") and tag != "BUTTON":  # a focused button does its own job
            event.preventDefault()
            self._reveal()
        elif self.revealed and k == "1":
            event.preventDefault()
            self._rate(False)
        elif self.revealed and k == "2":
            event.preventDefault()
            self._rate(True)
        elif self.revealed and k in (" ", "Enter") and tag != "BUTTON":
            event.preventDefault()  # Space after revealing doesn't scroll; a focused rating button still works

    @handle("", "show")
    def form_show(self, **event_args):
        window.document.addEventListener("keydown", self._keys)

    @handle("", "hide")
    def form_hide(self, **event_args):
        window.document.removeEventListener("keydown", self._keys)
