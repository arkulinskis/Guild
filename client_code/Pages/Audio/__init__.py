import anvil.server
from anvil import *

from ._anvil_designer import AudioTemplate
from ... import recordings, state

MOST = 40


class Audio(AudioTemplate):
    """#audio: every recorded lesson of the course, one part at a time or by search, with the free sample first and the way to
    buy the rest. The player at the bottom keeps playing on other pages. Server: recordings_all, recording_link."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        recordings.name(self.group_box, "Part of the course")
        recordings.name(self.search_box, "Search the recordings")
        d = self.data = anvil.server.call("recordings_all")
        n = self.dom_nodes
        long = state.plural(int(round(d["minutes"] / 60.0)), "hour") if d["minutes"] >= 90 else state.plural(d["minutes"], "minute")
        n["lead"].textContent = ("%d recordings, about %s in all: the text of this course, read aloud by a computer voice. "
                                 "The player stays with you while you use the rest of the app." % (d["count"], long))
        recordings.remember(d)
        self.group_box.items = [(g, g) for g in d["groups"]]
        self.group_box.selected_value = d["groups"][0]
        self.pay_box.visible = not d["access"]
        n["terms"].textContent = recordings.terms(d)
        self.buy_button.visible = bool(d["sale"])
        samples = [r for r in d["rows"] if r["free"]]
        self.sample_part.visible = not d["access"]
        self.sample_panel.items = samples if not d["access"] else []
        self.setup_note.visible = bool(d["admin"] and not d["ready"])
        self.wait_note.visible = bool(not d["ready"] and not d["admin"])
        self._draw()

    def _draw(self):
        words = (self.search_box.text or "").lower().split()
        if words:
            rows = [r for r in self.data["rows"] if all(w in (r["title"] + " " + r["group"]).lower() for w in words)]
            note = "Nothing matches. Try another word." if not rows else state.plural(len(rows), "recording")
            if len(rows) > MOST:
                note = "The first %d of %d. Add a word to narrow it down." % (MOST, len(rows))
            rows = rows[:MOST]
        else:
            rows = [r for r in self.data["rows"] if r["group"] == self.group_box.selected_value]
            note = "%s, %s minutes" % (state.plural(len(rows), "recording"), int(round(sum(r["secs"] for r in rows) / 60.0)))
        self.rows_panel.items = rows
        self.dom_nodes["count"].textContent = note
        recordings.paint()

    @handle("search_box", "change")
    def search_box_change(self, **event_args):
        self._draw()

    @handle("group_box", "change")
    def group_box_change(self, **event_args):
        self.search_box.text = ""
        self._draw()

    @handle("buy_button", "click")
    def buy_button_click(self, **event_args):
        recordings.offer(self.data)
