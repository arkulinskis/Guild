from anvil import *
from anvil.js import window

from ._anvil_designer import RecordingBarTemplate
from ... import recordings

WORDS = {"en": ("Listen to this", "All recordings", "Show %d more", "Unlock"), "fr": ("À écouter", "Tous les enregistrements", "Voir les %d autres", "Débloquer")}
FIRST = 3


class RecordingBar(RecordingBarTemplate):
    """The recorded lessons that belong to the page it stands on. Put it in a page's template and it finds them by the page's
    address; a page whose address says nothing about the lesson sets recording_bar.page = "<the name in recordings_data>".
    Shows nothing when there is nothing to hear."""

    def __init__(self, **properties):
        self._page, self._rows, self._info = "", [], {}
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
        self._info = recordings.page(address)
        rows = self._info["rows"]
        self.box.visible = bool(rows) and bool(self._info["ready"] or self._info["admin"])
        if not self.box.visible:
            return
        self._rows = rows
        words, n = WORDS["fr" if rows[0]["lang"] == "fr" else "en"], self.dom_nodes
        n["head"].textContent, n["all"].textContent = words[0], words[1]
        self.more_button.text, self.buy_button.text = words[2] % (len(rows) - FIRST), words[3]
        self._draw(FIRST)
        self.setup_note.visible = not self._info["ready"]
        self.locked.visible = not self._info["access"] and not all(r["open"] for r in rows)
        n["terms"].textContent = recordings.terms(self._info)
        self.buy_button.visible = bool(self._info["sale"])

    def _draw(self, most):
        self.rows_panel.items = self._rows[:most]
        self.more_button.visible = len(self._rows) > most
        recordings.paint()

    @handle("more_button", "click")
    def more_button_click(self, **event_args):
        self._draw(len(self._rows))

    @handle("buy_button", "click")
    def buy_button_click(self, **event_args):
        recordings.offer(self._info)
