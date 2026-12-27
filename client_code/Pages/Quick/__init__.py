import json

from anvil import *
import anvil.js
from anvil.js import window

from ._anvil_designer import QuickTemplate
from ... import facts, state

ROUND = 20       # questions in a round
RETURN_GAP = 3   # a missed one comes back after this many others
TIMES = (0, 2, 3, 5)


class Quick(QuickTemplate):
    """#quick: ranks at speed. A question, two seconds (or 3, 5, or no clock) to say the answer, then the answer shows and you
    mark yourself. A miss comes back a few questions later until you know it. Works without an account and without a signal:
    everything is in facts.py. The best round and the ranks missed lately stay on this device (qb.quick).
    Keys: Space shows the answer, 1 missed, 2 knew it."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        saved = state.store_get("quick")
        d = json.loads(window.JSON.stringify(saved)) if saved else {}
        self.side = d.get("side") if d.get("side") in facts.SIDES else "army"
        self.secs = d.get("secs") if d.get("secs") in TIMES else 2
        self.kinds = [k for k, _ in facts.KINDS if k in (d.get("kinds") or ["abbr", "next", "pair"])] or ["abbr"]
        self.best = d.get("best") or {}
        self.queue, self.card, self._timer, self.screen = [], {}, 0, "setup"
        self._keys = anvil.js.report_exceptions(self._key)
        self._tick = anvil.js.report_exceptions(self._time_up)
        me = state.me()
        self.dom_nodes["crumb_text"].textContent = "All ways to study"
        self.dom_nodes["ranks_src"].setAttribute("href", facts.RANKS_EN)
        self.dom_nodes["fr_src"].setAttribute("href", facts.RANKS_FR)
        self.dom_nodes["dress_src"].setAttribute("href", facts.DRESS)
        self.dom_nodes["read"].textContent = facts.READ
        self.join.visible = not me
        self._show("setup")

    def _save(self):
        state.store_set("quick", {"side": self.side, "secs": self.secs, "kinds": self.kinds, "best": self.best})

    def _show(self, screen):
        self.screen = screen
        self.setup.visible, self.play.visible, self.done.visible = screen == "setup", screen == "play", screen == "done"
        if screen == "setup":
            self._draw_setup()

    def _pool(self):
        return facts.quick(self.side, self.kinds)

    def _draw_setup(self):
        for el in (self.s_army, self.s_navy):
            el.classes["on"] = el is (self.s_army if self.side == "army" else self.s_navy)
        for el, s in ((self.t0, 0), (self.t2, 2), (self.t3, 3), (self.t5, 5)):
            el.classes["on"] = s == self.secs
        for key, _ in facts.KINDS:
            el = getattr(self, "k_" + key)
            on = key in self.kinds
            el.classes["on"] = on
            state.set_attr(el, "aria-pressed", "true" if on else "false")
        self.k_badge.visible = self.side == "army"
        n = len(self._pool())
        self.start_button.enabled = bool(n)
        self.dom_nodes["pool"].textContent = "%d questions from %d. Nothing is graded but by you." % (min(n, ROUND), n) if n else "Choose at least one kind of question."
        b = self.best.get(self._key_name())
        self.dom_nodes["best"].textContent = ("Your best round like this: %d of %d first time." % (b[0], b[1])) if b else ""

    def _key_name(self):
        return "%s-%d-%s" % (self.side, self.secs, ".".join(self.kinds))

    def side_click(self, event):
        self.side = event.currentTarget.getAttribute("data-v")
        if self.side == "navy" and self.kinds == ["badge"]:
            self.kinds = ["abbr"]
        self._draw_setup()

    def secs_click(self, event):
        self.secs = int(event.currentTarget.getAttribute("data-v"))
        self._draw_setup()

    def kind_click(self, event):
        k = event.currentTarget.getAttribute("data-v")
        self.kinds = [x for x, _ in facts.KINDS if (x in self.kinds) != (x == k)]
        self._draw_setup()

    @handle("start_button", "click")
    def start_button_click(self, **event_args):
        self._save()
        self._begin(self._pool()[:ROUND])

    # ---- a round
    def _begin(self, cards):
        self.queue, self.total = list(cards), len(cards)
        self.first, self.missed, self.sure = {}, [], set()
        self._show("play")
        self._next()

    def _next(self):
        self._stop()
        if not self.queue:
            self._finish()
            return
        self.card, self.open = self.queue.pop(0), False
        n = self.dom_nodes
        n["small"].textContent = self.card["small"]
        n["ask"].textContent = self.card["ask"]
        n["answer"].textContent = ""
        n["count"].textContent = "%d of %d known" % (len(self.sure), self.total)
        n["again"].hidden = self.card["id"] not in self.first
        self.show_row.visible, self.mark_row.visible = True, False
        bar = n["clock"]
        bar.hidden = not self.secs
        if self.secs:
            bar.classList.remove("run")
            bar.offsetWidth  # restart the shrinking bar
            bar.style.setProperty("--secs", "%ds" % self.secs)
            bar.classList.add("run")
            self._timer = window.setTimeout(self._tick, self.secs * 1000)
        state.focus(self.show_button)

    def _stop(self):
        if self._timer:
            window.clearTimeout(self._timer)
            self._timer = 0

    def _time_up(self, *args):
        self._timer = 0
        if self.screen == "play" and not self.open:
            self._reveal()

    def _reveal(self):
        self._stop()
        self.open = True
        self.dom_nodes["clock"].classList.remove("run")
        self.dom_nodes["answer"].textContent = self.card["answer"]
        self.show_row.visible, self.mark_row.visible = False, True
        getattr(anvil.js.get_dom_node(self.knew_button), "focus")()

    @handle("show_button", "click")
    def show_button_click(self, **event_args):
        if self.screen == "play" and not self.open:
            self._reveal()

    def _mark(self, knew):
        if self.screen != "play" or not self.open:
            return
        c = self.card
        self.first.setdefault(c["id"], knew)
        if knew:
            self.sure.add(c["id"])
        else:
            if c not in self.missed:
                self.missed.append(c)
            self.queue.insert(min(RETURN_GAP, len(self.queue)), c)
        self._next()

    def knew_click(self, event):
        self._mark(True)

    def missed_click(self, event):
        self._mark(False)

    @handle("stop_button", "click")
    def stop_button_click(self, **event_args):
        self._stop()
        if self.first:
            self._finish()
        else:
            self._show("setup")

    def _finish(self):
        self._stop()
        good, asked = len([1 for v in self.first.values() if v]), len(self.first)
        if asked == self.total and self.total == ROUND:
            b = self.best.get(self._key_name())
            if not b or good > b[0]:
                self.best[self._key_name()] = [good, asked]
                self._save()
        n = self.dom_nodes
        n["score"].textContent = "%d of %d" % (good, asked)
        n["missed_h"].hidden = not self.missed
        n["missed"].innerHTML = "".join("<li><span>%s <small>%s</small></span><b>%s</b></li>" % tuple(
            window.UI.esc(x) for x in (c["ask"], c["small"], c["answer"])) for c in self.missed)
        self.missed_button.visible = bool(self.missed)
        self.missed_button.text = "Only the %s I missed" % state.plural(len(self.missed), "one") if len(self.missed) != 1 else "Only the one I missed"
        self._show("done")
        state.focus(self.again_button)

    @handle("again_button", "click")
    def again_button_click(self, **event_args):
        self._begin(self._pool()[:ROUND])

    @handle("missed_button", "click")
    def missed_button_click(self, **event_args):
        self._begin(list(self.missed))

    @handle("setup_button", "click")
    def setup_button_click(self, **event_args):
        self._show("setup")

    def _key(self, event):
        k = getattr(event, "key", None)
        if self.screen != "play" or not k or getattr(event, "ctrlKey", False) or getattr(event, "metaKey", False) or getattr(event, "altKey", False):
            return
        if not self.open and k == " " and str(event.target.tagName) != "BUTTON":
            event.preventDefault()
            self._reveal()
        elif self.open and k in ("1", "2"):
            event.preventDefault()
            self._mark(k == "2")

    @handle("", "show")
    def form_show(self, **event_args):
        window.document.addEventListener("keydown", self._keys)

    @handle("", "hide")
    def form_hide(self, **event_args):
        self._stop()
        window.document.removeEventListener("keydown", self._keys)
