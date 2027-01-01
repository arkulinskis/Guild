from anvil import *
from anvil.js import window

from ._anvil_designer import PrincipleStripTemplate
from ... import principles, recordings, state


class PrincipleStrip(PrincipleStripTemplate):
    """The principle behind the lesson it stands on. Like RecordingBar it finds the lesson by the page's address; a page whose
    address says nothing sets principle_strip.page. Shows nothing for a page without one."""

    def __init__(self, **properties):
        self._page = ""
        super().__init__(**properties)
        self.box.visible = False

    @property
    def page(self):
        return self._page

    @page.setter
    def page(self, value):
        self._page = value or ""

    @handle("", "show")
    def form_show(self, **event_args):
        address = self._page or str(window.location.hash or "").lstrip("#").split("?")[0]
        d: dict = state.call_quiet("principle_for", address) or {"found": False}
        self.box.visible = bool(d["found"])
        if not d["found"]:
            return
        w, n = principles.words(d["lang"]), self.dom_nodes
        n["head"].textContent, n["all"].textContent = w["behind"], w["all"]
        n["say"].textContent, n["here"].textContent = d["say"], d["here"]
        n["say"].setAttribute("lang", d["lang"])
        n["here"].setAttribute("lang", d["lang"])
        rec: dict = d["recording"]
        show = bool(rec["rows"]) and bool(rec.get("ready") or rec.get("admin"))
        self.rows_panel.visible = show
        if show:
            recordings.remember(rec)
            self.rows_panel.items = rec["rows"][:1]
            recordings.paint()
