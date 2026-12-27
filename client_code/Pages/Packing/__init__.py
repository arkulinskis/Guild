import json

from anvil import *
from anvil.js import window

from ._anvil_designer import PackingTemplate
from ... import facts, state


class Packing(PackingTemplate):
    """#packing: what the recruit school's public page asks new recruits to bring, to tick off and print (facts.PACKING).
    Only things that page names. Ticks stay on this device (qb.packing) and are cleared at sign-out. The person's own joining
    instructions always win, and the page says so first."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        saved = state.store_get("packing")
        self.ticked = set(json.loads(window.JSON.stringify(saved))) if saved else set()
        n = self.dom_nodes
        for node in (n["src"], n["src2"]):
            node.setAttribute("href", facts.JOINING)
        n["dated"].textContent, n["read"].textContent = facts.PACKING_DATED, facts.READ
        esc = window.UI.esc
        n["lists"].innerHTML = "".join('<section class="cg-pack"><h2>%s <small data-n="%s"></small></h2>%s<ul>%s</ul></section>' % (
            esc(title), key, "<p>%s</p>" % esc(note) if note else "",
            "".join('<li><label><input type="checkbox" data-i="%s"%s><span>%s%s</span></label></li>' % (
                i, " checked" if i in self.ticked else "", esc(text), "<small>%s</small>" % esc(more) if more else "") for i, text, more in items))
            for key, title, note, items in facts.PACKING)
        n["leave"].innerHTML = "".join("<li>%s</li>" % esc(x) for x in facts.LEAVE)
        self._count()

    def _count(self):
        done = total = 0
        for key, _, _, items in facts.PACKING:
            k = len([1 for i, _, _ in items if i in self.ticked])
            done, total = done + k, total + len(items)
            for el in getattr(window.Array, "from")(self.dom_nodes["lists"].querySelectorAll('[data-n="%s"]' % key)):
                el.textContent = "%d of %d" % (k, len(items))
        self.dom_nodes["count"].textContent = "%d of %d ticked" % (done, total)
        self.reset_button.visible = bool(done)

    def tick(self, event):
        i = event.target.getAttribute("data-i")
        if not i:
            return
        if event.target.checked:
            self.ticked.add(i)
        else:
            self.ticked.discard(i)
        state.store_set("packing", sorted(self.ticked))
        self._count()

    @handle("print_button", "click")
    def print_button_click(self, **event_args):
        window.print()

    @handle("reset_button", "click")
    def reset_button_click(self, **event_args):
        before = sorted(self.ticked)
        if not confirm("Untick all %d items on this device?" % len(before), title="Start over?", role="app-dialog", buttons=[("Keep my ticks", False), ("Untick all", True, "primary")]):
            return
        self.ticked = set()
        state.store_set("packing", [])
        for el in getattr(window.Array, "from")(self.dom_nodes["lists"].querySelectorAll("input")):
            el.checked = False
        self._count()
