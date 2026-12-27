from anvil import *
import anvil.server
from anvil.js import window

from ._anvil_designer import WishTemplate
from ... import facts, offline, state, tipcheck


class Wish(WishTemplate):
    """#wish: short tips before basic training. The app's own are labelled as written by the app (facts.TIPS); tips from members
    show without a name once the app's owner has read and approved them (CardCare). A member can suggest one: the word check
    (tipcheck.py) runs while typing and again on the server."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        tips, is_open = [], False
        if not offline.now():
            try:
                r = anvil.server.call("tips_page")
                tips, is_open = r["tips"], r["open"]
            except anvil.server.AppOfflineError:
                offline.lost()
        esc, out = window.UI.esc, []
        for key, title in tipcheck.CATEGORIES:
            rows = ["<li><p>%s</p><small>Written by the app%s</small></li>" % (
                esc(t), (', from <a href="%s" target="_blank" rel="noopener">the recruit school\'s page</a>, read %s' % (src, facts.READ)) if src else "")
                for c, t, src in facts.TIPS if c == key]
            rows += ["<li><p>%s</p><small>From a member, read before it was shown</small></li>" % esc(t["text"]) for t in tips if t["category"] == key]
            out.append("<section><h2>%s</h2><ul>%s</ul></section>" % (esc(title), "".join(rows)))
        self.dom_nodes["tips"].innerHTML = "".join(out)
        me = state.me()
        member = bool(me) and not me.get("guest")
        self.form_part.visible, self.sign_part.visible = member and is_open, not member
        self.cat = "study"
        state.set_control_attr(self.tip_box, "maxlength", str(tipcheck.MAX))
        state.set_control_attr(self.tip_box, "rows", "3")
        self._draw_cats()
        self._check()

    def _draw_cats(self):
        for key, _ in tipcheck.CATEGORIES:
            el = getattr(self, "c_" + key)
            el.classes["on"] = key == self.cat
            state.set_attr(el, "aria-pressed", "true" if key == self.cat else "false")

    def cat_click(self, event):
        self.cat = event.currentTarget.getAttribute("data-v")
        self._draw_cats()

    @handle("tip_box", "change")
    def tip_box_change(self, **event_args):
        self._check()

    def _check(self):
        text = " ".join((self.tip_box.text or "").split())
        found = tipcheck.problems(text) if text else []
        self.dom_nodes["left"].textContent = "%d of %d characters" % (len(text), tipcheck.MAX)
        self.dom_nodes["found"].textContent = " ".join(found)
        self.send_button.enabled = bool(text) and not found

    @handle("send_button", "click")
    def send_button_click(self, **event_args):
        self.send_button.enabled = False
        r = state.call("tip_suggest", self.tip_box.text or "", self.cat)
        if r:
            self.tip_box.text = ""
            state.toast("Thank you. It shows here once it has been read.", "ok")
        self._check()
