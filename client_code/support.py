"""Optional supporter payments (money round 2, kit `item`): a quiet "Support this app" choice. Unlocks nothing.

    support.on()            True only once the App Secret stripe_secret_key is set (items.gate_on()); show the link then
    support.choose()        a small choice of the support products (items_config.py, kind "support"), each opens items.offer
    support.is_supporter()  True if this person bought any support product (for the thank-you line)
Gate off = the link stays hidden and the app looks exactly as before. Never gate or nag with this.
"""
from anvil import Button, ColumnPanel, Label, alert

from . import items


def _products():
    ps = (items.status().get("products") or {})
    rows = [(c, p) for c, p in ps.items() if p.get("kind") == "support"]
    return sorted(rows, key=lambda r: float(r[1].get("price") or 0))


def on():
    try:
        return items.gate_on() and bool(_products())
    except Exception:
        return False


def is_supporter():
    try:
        return items.gate_on() and any(items.owns(c) for c, _ in _products())
    except Exception:
        return False


def _price(p):
    v = float(p.get("price") or 0)
    return "$%d" % v if v.is_integer() else "$%.2f" % v


def choose(role=("btn",)):
    panel = ColumnPanel()
    panel.add_component(Label(text="Optional, and everything stays free. Pick one if you'd like to say thanks.",
                              role=["fine-print"]))

    def pick(code):
        def go(**event_args):
            panel.raise_event("x-close-alert", value=code)
        return go

    for code, p in _products():
        b = Button(text="%s · %s" % (p.get("name") or code, _price(p)), role=list(role))
        b.set_event_handler("click", pick(code))
        panel.add_component(b)
    code = alert(panel, title="Support this app", buttons=[("Not now", None)], role="app-dialog")
    if code:
        items.offer(code)
