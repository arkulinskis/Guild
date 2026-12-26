from anvil import *

from ._anvil_designer import RehearsalCardTemplate
from ... import state


class RehearsalCard(RehearsalCardTemplate):
    """One question to mark after a rehearsal. item = a card + i (its place) and note (what was typed).
    Raises x-mark(i, mark) on the panel: 0 missed, 1 partly, 2 knew it."""

    def __init__(self, **properties):
        super().__init__(**properties)
        c, n = self.item, self.dom_nodes
        n["q"].textContent = "%d. %s" % (c["i"] + 1, c.get("text") or "")
        n["note"].textContent = c.get("note") or ""
        n["note_row"].hidden = not c.get("note")
        n["a"].textContent = c.get("answer") or ""
        n["x"].textContent = c.get("explanation") or ""
        n["x"].hidden = not c.get("explanation")

    def mark_click(self, event):
        mark = int(event.currentTarget.getAttribute("data-m"))
        for el, m in ((self.m0, 0), (self.m1, 1), (self.m2, 2)):
            el.classes["on"] = m == mark
            state.set_attr(el, "aria-pressed", "true" if m == mark else "false")
        self.parent.raise_event("x-mark", i=self.item["i"], mark=mark)
