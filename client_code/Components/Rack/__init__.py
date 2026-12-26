import json

from anvil import *
import anvil.js
from anvil.js import window

from ._anvil_designer import RackTemplate
from ... import router, state

WHY = {"due": "Study this next: the most cards are waiting here.", "started": "Study this next: you have started it, and new cards remain.",
       "new": "Study this next: the first module you haven't opened.", "weakest": "Nothing is due. This one holds the least so far."}


class Rack(RackTemplate):
    """The equipment rack: one unit per module, five lamps for how well its cards hold, an amber lamp when cards are due
    (theme/assets/cg-nd.js draws it with three.js; without WebGL a flat one stays). The picked unit's plain numbers and
    real buttons are above it, with previous/next for the keyboard.
        load(mods, suggest)      mods = get_home's collections; suggest = {"id", "why"} from the server
        load(mods, suggest, example=True)   the front page: a made-up learner; the button opens the module as a guest"""

    def __init__(self, **properties):
        super().__init__(**properties)
        self.mods, self._engine, self._pos, self._suggest, self._example = [], None, 0, {}, False
        self._picked = anvil.js.report_exceptions(self._pick)
        self._shown = False

    def load(self, mods, suggest=None, example=False):
        self.mods, self._suggest, self._example = list(mods or []), suggest or {}, example
        ids = [m["id"] for m in self.mods]
        self._pos = ids.index(self._suggest.get("id")) if self._suggest.get("id") in ids else 0
        self.visible = bool(self.mods)
        self.review_link.visible = False
        if self.mods:
            self._draw()
            if self._shown:
                self._start()

    def _start(self):
        self._stop()
        if not self.mods or not window.get("CG"):
            return
        data = {"pull": self.mods[self._pos]["id"],
                "mods": [{"id": m["id"], "n": m.get("number") or 0, "title": m.get("title") or "", "hold": m.get("hold") or 0,
                          "due": m.get("due") or 0, "started": bool(m.get("started"))} for m in self.mods]}
        self._engine = window.CG.rack(self.dom_nodes["stage"], json.dumps(data), self._picked)

    def _stop(self):
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None

    def _pick(self, mod_id, *args):
        for i, m in enumerate(self.mods):
            if m["id"] == str(mod_id):
                self._pos = i
        self._draw()

    def _step(self, by):
        self._pos = (self._pos + by) % len(self.mods)
        self._draw()
        if self._engine is not None:
            self._engine.select(self.mods[self._pos]["id"])

    def prev_click(self, event):
        self._step(-1)

    def next_click(self, event):
        self._step(1)

    def _draw(self):
        m, n = self.mods[self._pos], self.dom_nodes
        total, learned, due = m.get("card_count") or 0, m.get("learned") or 0, m.get("due") or 0
        n["title"].textContent = "%d. %s" % (m.get("number") or 0, m.get("title") or "")
        if m["id"] == self._suggest.get("id"):
            why = WHY.get(self._suggest.get("why"), "")
        elif due:
            why = "%s waiting in this module." % state.plural(due, "card")
        elif not m.get("started"):
            why = "Not started yet."
        elif m.get("new"):
            why = "Nothing due. %s still to meet." % state.plural(m["new"], "new card")
        else:
            why = "Nothing due here right now."
        n["why"].textContent = why
        n["r_hold"].textContent = "%d%%" % (m.get("hold") or 0)
        n["r_learned"].textContent = "%d / %d" % (learned, total)
        n["r_due"].textContent = str(due)
        n["r_due_box"].classList.toggle("on", bool(due))
        n["caption"].textContent = ("Example: a learner after six weeks. Yours starts empty and fills as you study."
                                    if self._example else "")
        n["caption"].hidden = not self._example
        if self._example:
            state.set_attr(self.open_link, "href", router.href("try", m.get("number") or 0))
            n["open_text"].textContent = "Try this module, no account"
        else:
            state.set_attr(self.open_link, "href", router.href("collection", m["id"]))
            n["open_text"].textContent = "Open module"
            self.review_link.visible = bool(due or m.get("new"))
            state.set_attr(self.review_link, "href", router.href("module", m["id"]))
            n["review_text"].textContent = "Study it now"

    @handle("", "show")
    def form_show(self, **event_args):
        self._shown = True
        self._start()

    @handle("", "hide")
    def form_hide(self, **event_args):
        self._shown = False
        self._stop()
