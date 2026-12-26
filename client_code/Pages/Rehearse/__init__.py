from anvil import *
import anvil.js
from anvil.js import window

from ._anvil_designer import RehearseTemplate
from ... import lifetime, router, state


def clock(seconds):
    s = max(0, int(seconds))
    return "%d:%02d" % (s // 60, s % 60)


class Rehearse(RehearseTemplate):
    """#rehearse (your track, or every module) and #rehearse/<id> (one module): a dress rehearsal with open questions
    against the clock. Screens: setup -> one question after another, no answers shown -> mark each one yourself
    (missed / partly / knew it) -> the result, compared with earlier rehearsals.
    5 questions are free, 10 and 20 belong to lifetime access (the server checks: StudyExtras.rehearsal_start).
    A rehearsal never changes a card's date; the result offers to put the missed cards in today's review.
    Notes typed during it stay in the browser."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.module = args[0] if args else None
        self.size, self.cards, self.at, self.notes, self.started, self.used = 5, [], 0, [], 0.0, 0
        self.marks: dict = {}
        self._timer = None
        self._tick = anvil.js.report_exceptions(self._on_tick)
        self._keys = anvil.js.report_exceptions(self._key)
        state.set_control_attr(self.note_box, "aria-label", "Your notes for this question")
        state.set_control_attr(self.note_box, "rows", "4")
        self.mark_panel.add_event_handler("x-mark", self._mark)
        self._setup()

    def _show(self, which):
        for name in ("setup", "run", "mark", "result", "missing"):
            getattr(self, name + "_view").visible = name == which
        self.screen = which

    # ---- setup
    def _setup(self):
        try:
            m = state.learn("rehearsal_menu", self.module)
        except Exception as e:
            if "not found" in str(e):
                self._show("missing")
                return
            raise
        self.menu = m
        n = self.dom_nodes
        n["src"].textContent = m["name"]
        n["src_note"].textContent = ("Questions come from this module." if self.module else
                                     "Questions come from your track. Pick another track on Home." if m["name"] != "Every module" else
                                     "Questions come from every module. Choose a track on Home to narrow them down.")
        self.seen_box.text = "Only cards I have studied (%d)" % m["seen"]
        self.seen_box.visible = m["seen"] >= 5
        self.seen_box.checked = m["seen"] >= 5
        self._draw_sizes()
        past = m["past"]
        self.past_part.visible = bool(past)
        n["past"].innerHTML = "".join(
            '<li><span>%s</span><b>%d of %d</b><span>%s</span></li>' % (state.short_date(p["finished"]), p["knew"], p["asked"],
                                                                        ("%d partly" % p["partly"]) if p["partly"] else "")
            for p in past)
        self._show("setup")

    def _draw_sizes(self):
        lock = not self.menu["paid"]
        for el, size in ((self.s5, 5), (self.s10, 10), (self.s20, 20)):
            el.classes["on"] = size == self.size
        n = self.dom_nodes
        n["time_note"].textContent = "About %d minutes at %d seconds a question." % (round(self.size * self.menu["seconds"] / 60.0), self.menu["seconds"])
        n["lock_note"].hidden = not lock
        self.start_button.text = "Start %d questions" % self.size

    def size_click(self, event):
        size = int(event.currentTarget.getAttribute("data-n"))
        if size > self.menu["free_size"] and not self.menu["paid"]:
            lifetime.offer("A rehearsal of 10 or 20 questions")
            return
        self.size = size
        self._draw_sizes()

    @handle("start_button", "click")
    def start_button_click(self, **event_args):
        self.start_button.enabled = False
        try:
            r = state.learn("rehearsal_start", self.size, self.module, bool(self.seen_box.visible and self.seen_box.checked))
        finally:
            self.start_button.enabled = True
        if not r["ok"]:
            if r.get("locked"):
                lifetime.offer("A rehearsal of 10 or 20 questions")
            else:
                state.toast(r["error"], "error")
            return
        self.cards, self.seconds, self.name = r["cards"], r["seconds"], r["name"]
        self.notes, self.at, self.marks = [""] * len(self.cards), 0, {}
        self.started = window.Date.now()
        self._show("run")
        self._question()
        self._clock(True)
        self._on_tick()

    # ---- the questions
    def _question(self):
        n = self.dom_nodes
        n["q_n"].textContent = "Question %d of %d" % (self.at + 1, len(self.cards))
        self.q_label.text = self.cards[self.at]["text"]
        self.note_box.text = self.notes[self.at]
        self.next_button.text = "Finish and mark" if self.at == len(self.cards) - 1 else "Next question"
        state.focus(self.note_box)

    def _on_tick(self, *args):
        total = len(self.cards) * self.seconds
        self.used = int((window.Date.now() - self.started) / 1000)
        left, el = total - self.used, self.dom_nodes["clock"]
        el.textContent = clock(left) if left >= 0 else "+" + clock(-left)
        el.classList.toggle("over", left < 0)
        self.dom_nodes["time_fill"].style.width = "%.1f%%" % min(100.0, 100.0 * self.used / max(1, total))

    def _clock(self, on):
        if self._timer is not None:
            window.clearInterval(self._timer)
            self._timer = None
        if on:
            self._timer = window.setInterval(self._tick, 1000)

    @handle("next_button", "click")
    def next_button_click(self, **event_args):
        self.notes[self.at] = self.note_box.text or ""
        if self.at < len(self.cards) - 1:
            self.at += 1
            self._question()
            return
        self._clock(False)
        self._show("mark")
        self.mark_panel.items = [dict(c, i=i, note=self.notes[i].strip()) for i, c in enumerate(self.cards)]
        self._draw_marks()
        window.scrollTo(0, 0)

    @handle("stop_button", "click")
    def stop_button_click(self, **event_args):
        self._clock(False)
        self._setup()

    # ---- marking
    def _mark(self, i, mark, **event_args):
        self.marks[i] = mark
        self._draw_marks()

    def _draw_marks(self):
        left = len(self.cards) - len(self.marks)
        self.save_button.enabled = left == 0
        self.dom_nodes["mark_left"].textContent = ("%d still to mark" % left) if left else "All marked."

    @handle("save_button", "click")
    def save_button_click(self, **event_args):
        self.save_button.enabled = False
        try:
            r = state.learn("rehearsal_finish", [{"question_id": c["id"], "mark": self.marks[i]} for i, c in enumerate(self.cards)],
                            self.name, self.used, state.today())
        finally:
            self.save_button.enabled = True
        if not r.get("ok"):
            state.toast(r.get("error") or "Could not save the rehearsal.", "error")
            return
        state.set_me(r["me"])
        shell = getattr(self, "layout", None)
        if shell is not None and hasattr(shell, "refresh"):
            shell.refresh(router.current())
        n, total = self.dom_nodes, len(self.cards)
        count = {k: len([1 for m in self.marks.values() if m == k]) for k in (0, 1, 2)}
        n["score"].textContent = "%d of %d" % (count[2], total)
        n["score_note"].textContent = "known · %d partly · %d missed · %s on the clock · +%d XP" % (
            count[1], count[0], clock(self.used), r.get("xp_gained") or 0)
        last = self.menu["past"][0] if self.menu["past"] else None
        n["versus"].textContent = ("Last time you knew %d of %d." % (last["knew"], last["asked"])) if last else "Your next rehearsal will be compared with this one."
        self.weak = [c["id"] for i, c in enumerate(self.cards) if self.marks[i] < 2]
        self.repeat_part.visible = bool(self.weak)
        self.repeat_button.text = "Put %s in today's review" % state.plural(len(self.weak), "card")
        self._show("result")
        window.scrollTo(0, 0)

    @handle("repeat_button", "click")
    def repeat_button_click(self, **event_args):
        self.repeat_button.enabled = False
        try:
            state.learn("rehearsal_repeat", self.weak, state.today())
        finally:
            self.repeat_button.enabled = True
        state.toast("They are due today now.", "ok")
        router.go("review")

    @handle("again_button", "click")
    def again_button_click(self, **event_args):
        self._setup()

    def _key(self, event):
        if self.screen == "run" and getattr(event, "key", None) == "Enter" and (getattr(event, "ctrlKey", False) or getattr(event, "metaKey", False)):
            event.preventDefault()
            self.next_button_click()

    @handle("", "show")
    def form_show(self, **event_args):
        window.document.addEventListener("keydown", self._keys)

    @handle("", "hide")
    def form_hide(self, **event_args):
        window.document.removeEventListener("keydown", self._keys)
        self._clock(False)
