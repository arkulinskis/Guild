from anvil import *
import anvil.server

from ._anvil_designer import FrenchTemplate
from ... import state


class French(FrenchTemplate):
    """The French version of one card beside the English (#care/french). "Save as a draft" keeps it out of sight; "Approve" shows
    it to learners. Closes with True once saved."""

    def __init__(self, card=None, **properties):
        super().__init__(**properties)
        self.card = card or {}
        state.heading(self.heading, 2)
        fr, n = self.card.get("fr") or {}, self.dom_nodes
        for key in ("text", "answer", "explanation"):
            n["en_" + key].textContent = self.card.get(key) or ""
            box = getattr(self, key + "_box")
            box.text = fr.get(key) or ""
            state.set_control_attr(box, "lang", "fr-CA")
        n["notes"].textContent = ". ".join(self.card.get("notes") or [])
        n["machine"].hidden = self.card.get("origin") != "machine"

    def _save(self, approve):
        r = anvil.server.call("admin_french_save", self.card["id"], {k: getattr(self, k + "_box").text or "" for k in ("text", "answer", "explanation")}, approve)
        if not r.get("ok"):
            self.message.text, self.message.visible = r.get("error") or "Could not save.", True
            return
        state.toast("Learners see it now." if approve else "Kept as a draft.", "ok")
        self.raise_event("x-close-alert", value=True)

    @handle("cancel_button", "click")
    def cancel_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)

    @handle("draft_button", "click")
    def draft_button_click(self, **event_args):
        self._save(False)

    @handle("approve_button", "click")
    def approve_button_click(self, **event_args):
        self._save(True)
