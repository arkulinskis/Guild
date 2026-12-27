from anvil import *

from ._anvil_designer import WaysTemplate
from ... import state


class Ways(WaysTemplate):
    """#ways: every way to study on one page, and what helps before you leave. Anyone can open it; the rows that need an
    account (or guest mode) show only when somebody is in."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        me = state.me()
        self.mine.visible = bool(me)
        self.join.visible = not me
        self.dom_nodes["cols"].classList.toggle("solo", not me)
        self.partner_row.visible = self.offline_row.visible = not state.is_guest()
        state.set_attr(self.crumb, "href", "#home" if me else "#auth")
        self.dom_nodes["crumb_text"].textContent = "Learning path" if me else "CAF Guide"
