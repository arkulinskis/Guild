import json

from anvil import *
import anvil.js
from anvil.js import window

from ._anvil_designer import ListenTemplate
from ... import lifetime, router, state

SAY = {"question": "Question", "answer": "Answer", "paused": "Paused", "done": "That was the last card"}


class Listen(ListenTemplate):
    """#listen (your track, or every module) and #listen/<id> (one module): the device's voice reads a question, waits,
    then reads the answer (theme/assets/cg-listen.js). Due cards come first. Listening changes no dates: rating stays in
    the study session. 5 cards are free, up to 40 with lifetime access (StudyExtras.listen_cards)."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.module = args[0] if args else None
        self._player = None
        self.at, self.phase = 0, "paused"
        self._state = anvil.js.report_exceptions(self._on_state)
        try:
            self.data: dict = state.learn("listen_cards", self.module, state.today())
        except Exception as e:
            if "not found" not in str(e):
                raise
            self.data = {"cards": []}
        self.cards = self.data["cards"]
        self.found.visible, self.missing.visible = bool(self.cards), not self.cards
        if not self.cards:
            return
        n = self.dom_nodes
        n["src"].textContent = self.data["name"]
        n["more"].hidden = self.data["paid"]
        self.more_button.visible = not self.data["paid"]
        ok = bool(window.get("CGListen") and window.CGListen.ok)
        self.unsupported.visible = not ok
        self.controls.visible = ok
        self.gap = int(state.store_get("listenGap", 6) or 6)
        self._draw_gap()
        self._draw()

    def _on_state(self, phase, index, seconds, *args):
        self.phase, self.at = str(phase), int(index)
        self._draw(int(seconds or 0))

    def _draw(self, seconds=0):
        c, n, p = self.cards[self.at], self.dom_nodes, self.phase
        n["count"].textContent = "Card %d of %d · Module %d" % (self.at + 1, len(self.cards), c.get("number") or 0)
        n["phase"].textContent = ("Your turn: %d" % seconds) if p == "wait" else ("This device's voice stopped. Press play to try again."
                                                                                  if p == "failed" else SAY.get(p, ""))
        n["phase"].className = "cg-phase " + p
        n["q"].textContent = c.get("text") or ""
        n["a"].textContent = c.get("answer") or ""
        heard = p in ("answer", "done")  # never before its turn: also not when paused or after skipping to another card
        n["a"].classList.toggle("hid", not heard)
        n["a"].hidden = not heard
        on = p in ("question", "wait", "answer")
        self.play_button.text = "Pause" if on else ("Play again" if p == "done" else "Play")

    def _draw_gap(self):
        for el, s in ((self.g3, 3), (self.g6, 6), (self.g10, 10)):
            el.classes["on"] = s == self.gap

    def _get_player(self):
        if self._player is None:
            self._player = window.CGListen.player(json.dumps([{"q": c["text"], "a": c["answer"]} for c in self.cards]), self._state)
            self._player.set({"gap": self.gap})
        return self._player

    @handle("play_button", "click")
    def play_button_click(self, **event_args):
        if self.phase in ("question", "wait", "answer"):
            self._get_player().pause()
        else:
            p = self._get_player()
            p.play()
            v = p.voice()
            self.dom_nodes["voice"].textContent = ("Voice: %s." % v) if v else ""

    def back_click(self, event):
        self._get_player().go(self.at - 1)

    def next_click(self, event):
        self._get_player().go(self.at + 1)

    def gap_click(self, event):
        self.gap = int(event.currentTarget.getAttribute("data-s"))
        state.store_set("listenGap", self.gap)
        self._draw_gap()
        if self._player is not None:
            self._player.set({"gap": self.gap})

    @handle("more_button", "click")
    def more_button_click(self, **event_args):
        lifetime.offer("Listening to up to 40 cards")

    @handle("", "hide")
    def form_hide(self, **event_args):
        if self._player is not None:
            self._player.stop()
            self._player = None
