from anvil import *

from ._anvil_designer import RecordingRowTemplate
from ... import recordings


class RecordingRow(RecordingRowTemplate):
    """One recorded lesson: play, pause, or the offer when it is locked. item = a row of Recordings.py. The player marks the
    row that plays and the ones heard to the end (it finds them by data-yv)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        i, n = self.item, self.dom_nodes
        n["title"].textContent = i["title"]
        n["title"].setAttribute("lang", i["lang"])
        n["time"].textContent = recordings.clock(i["secs"])
        n["row"].setAttribute("data-yv", i["id"])
        n["row"].classList.toggle("yv-shut", not i["open"])
        n["free"].hidden = not i["free"]
        n["shut"].hidden = bool(i["open"])

    def row_click(self, event):
        recordings.play(self.item)
