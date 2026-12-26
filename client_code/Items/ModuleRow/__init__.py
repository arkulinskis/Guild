from anvil import *
import anvil.js

from ._anvil_designer import ModuleRowTemplate
from ... import router, state


class ModuleRow(ModuleRowTemplate):
    """One module on the learning path (Home). item = a collection summary from get_home: id, number, title,
    description, color, card_count, learned, due, started, complete. The whole row links to #collection/<id>."""

    def __init__(self, **properties):
        super().__init__(**properties)
        m, n = self.item, self.dom_nodes
        total, learned = m.get("card_count") or 0, m.get("learned") or 0
        state.set_attr(self.row, "href", router.href("collection", m["id"]))
        node = anvil.js.get_dom_node(self.row)
        node.style.setProperty("--c", m.get("color") or "")
        self.row.classes["complete"] = bool(m.get("complete"))
        n["num"].textContent = "✓" if m.get("complete") else state.pad(m.get("number"))
        n["title"].textContent = m.get("title") or ""
        n["sub"].textContent = m.get("description") or ""
        hold = m.get("hold") or 0
        on = min(5, int(hold / 20.0 + .5) or (1 if m.get("started") else 0))  # the same five lamps as the rack
        for i, lamp in enumerate((n["l1"], n["l2"], n["l3"], n["l4"], n["l5"])):
            lamp.className = "on" if i < on else ""
        n["lamps"].hidden = not m.get("started")
        n["hold"].textContent = "%d%% holding" % hold
        n["count"].textContent = "%d/%d" % (learned, total)
        if m.get("complete"):
            kind, text = "good", "✓ complete"
        elif m.get("due"):
            kind, text = "warn", "%d due" % m["due"]
        elif m.get("started"):
            kind, text = "accent", "in progress"
        else:
            kind, text = "", "not started"
        n["status"].className = "badge " + kind
        n["status"].textContent = text
        node.setAttribute("aria-label", "Module %d: %s. %d of %d cards learned, %d%% holding, %s." % (m.get("number") or 0, m.get("title") or "", learned, total, hold, text.replace("✓ ", "")))
