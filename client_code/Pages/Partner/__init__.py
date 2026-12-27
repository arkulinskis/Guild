import json

from anvil import *
import anvil.js
import anvil.server
from anvil.js import window

from ._anvil_designer import PartnerTemplate
from ... import router, state

POLL = 2500       # ms between looks at the other person's move
SLOW = 15000      # ... after ten quiet minutes
MARKS = ("Missed", "Partly", "Knew it")


class Partner(PartnerTemplate):
    """#partner: a member makes a link to a small deck and sees their open links. #partner/<code>: the shared deck itself, for
    the member and one other person (no account needed). They sit together or talk on the phone and take turns: one sees the
    answer and marks what the other said. Only first names or initials. Server: Partner.py. The seat's key stays in this
    browser (qb.partner), so a reload keeps the seat."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.code = args[0] if args else None
        self.view, self._timer, self._quiet, self._on, self._busy = {}, 0, 0, True, False
        self._poll = anvil.js.report_exceptions(self._look)
        for box in (self.name_box, self.join_box):
            state.set_control_attr(box, "aria-label", "First name or initials")
            state.set_control_attr(box, "maxlength", "12")
            state.set_control_attr(box, "autocomplete", "off")
        me = state.me()
        first = (me.get("display_name") or "").split(" ")[0][:12] if me and not me.get("guest") else ""
        self.name_box.text = self.join_box.text = first
        self.size = 10
        self.share_part.visible = False
        self.crumb.visible = not self.code or bool(me)
        if self.code:
            self._show("wait")
            self._look()
        elif me and not me.get("guest"):
            self._menu()
        else:
            self._show("account")

    def _show(self, which):
        for name in ("menu", "account", "wait", "join", "room", "over", "gone"):
            getattr(self, name + "_part").visible = name == which
        self.screen = which

    # ---- the member's own page
    def _menu(self):
        r = anvil.server.call("partner_menu")
        self._show("menu" if r["ready"] else "account")
        if not r["ready"]:
            self.dom_nodes["account_text"].textContent = "Study partner links are still being set up. Please look again later."
            self.account_link.visible = False
            return
        self.deck_drop.items = [("My own track", "")] + [("%s  %s" % (state.pad(m["number"]), m["title"]), m["id"]) for m in r["modules"]]
        esc = window.UI.esc
        self.dom_nodes["links_h"].hidden = not r["links"]
        self.dom_nodes["links"].innerHTML = "".join(
            '<li><span><strong>%s</strong><small>%s · open until %s</small></span><a class="ui-btn sm" href="%s">Open</a><button type="button" class="ui-btn sm ghost" data-c="%s">Close</button></li>' % (
                esc(x["title"]), esc("With %s, card %d of %d" % (x["name_b"], min(x["pos"] + 1, x["size"]), x["size"]) if x["name_b"] else "Waiting for your partner"),
                esc(state.fmt_date(x["expires"])), esc(router.href("partner", x["code"])), esc(x["code"])) for x in r["links"])

    def size_click(self, event):
        self.size = int(event.currentTarget.getAttribute("data-v"))
        for el, n in ((self.z6, 6), (self.z10, 10), (self.z20, 20)):
            el.classes["on"] = n == self.size

    @handle("make_button", "click")
    def make_button_click(self, **event_args):
        self.make_button.enabled = False
        try:
            r = state.call("partner_create", self.name_box.text or "", self.deck_drop.selected_value or None, self.size)
        finally:
            self.make_button.enabled = True
        if r:
            self._seat(r["code"], r["seat"])
            router.go("partner", r["code"])

    def links_click(self, event):
        code = event.target.getAttribute("data-c")
        if code:
            state.call("partner_close", code)
            self._menu()

    # ---- the seat's key in this browser
    def _seat(self, code=None, token=None):
        saved = state.store_get("partner")
        d = json.loads(window.JSON.stringify(saved)) if saved else {}
        if token:
            d = dict(list(d.items())[-9:])
            d[code] = token
            state.store_set("partner", d)
        return d.get(code or self.code)

    # ---- the shared deck
    def _look(self, *args):
        """Ask how things stand, then again a little later while the page is open."""
        self._timer = 0
        if not self._on or self._busy:
            return
        try:
            v = anvil.server.call_s("partner_open", self.code, self._seat(), self.view.get("version"))
            self.dom_nodes["signal"].hidden = True
        except anvil.server.AppOfflineError:
            self.dom_nodes["signal"].hidden = False
            v = {"same": True, "ok": True}
        if not self._on:
            return
        if v.get("same"):
            self._quiet += 1
        else:
            self._quiet = 0
            self._take(v)
        if self.screen in ("wait", "room") and self._on:
            self._timer = window.setTimeout(self._poll, POLL if self._quiet < 240 else SLOW)

    def _take(self, v):
        if v.get("gone"):
            self._show("gone")
            return
        if not v.get("ok"):
            state.toast(v.get("error") or "That didn't work.", "error")
            return
        if v.get("version", 0) < self.view.get("version", 0):
            return  # an older answer overtaken by a newer one
        self.view = v
        n, s = self.dom_nodes, v["status"]
        if s == "open":
            n["invite"].textContent = "%s invites you to quiz each other: %s, %d cards." % (v.get("name_a") or "A friend", v["title"], v["size"])
            self._show("join")
        elif s == "full":
            n["gone_h"].textContent = "This link is taken"
            n["gone_text"].textContent = "Two people are already using it. Ask for a new one."
            self._show("gone")
        elif s == "waiting":
            url = str(window.location.origin) + str(window.location.pathname) + router.href("partner", self.code)
            n["url"].textContent = url
            n["until"].textContent = "It works until %s, for one other person." % state.fmt_date(v["expires"])
            self.share_part.visible = True
            n["wait_h"].textContent = "Send this link to your partner"
            self._show("wait")
        elif s == "playing":
            self._draw_room(v)
        else:
            self._draw_over(v)

    def _names(self):
        v = self.view
        mine, other = (v["name_a"], v["name_b"]) if v["seat"] == "a" else (v["name_b"], v["name_a"])
        return mine or "You", other or "Your partner"

    def _draw_room(self, v):
        n, (mine, other) = self.dom_nodes, self._names()
        ask = v["asker"] == v["seat"]
        moved = self.screen != "room" or n["room_q"].textContent != v["card"]["text"]
        self._show("room")
        n["room_count"].textContent = "Card %d of %d" % (v["pos"] + 1, v["size"])
        n["room_role"].textContent = ("You ask %s" % other) if ask else ("%s asks you" % other)
        n["room_how"].textContent = ("Read the question out. Listen, then mark what you heard." if ask else
                                     "Answer out loud. %s sees the answer and marks it." % other)
        n["room_q"].textContent = v["card"]["text"]
        n["room_a"].hidden = not ask
        n["room_a"].textContent = v["card"].get("answer") or ""
        n["room_e"].hidden = not (ask and v["card"].get("explanation"))
        n["room_e"].textContent = v["card"].get("explanation") or ""
        self.mark_row.visible = ask
        last = v.get("last")
        n["room_last"].hidden = not last
        if last:
            n["room_last"].innerHTML = "Last card: %s <b>%s</b> <span>%s</span>" % (window.UI.esc(last["text"]), window.UI.esc(last["answer"]), MARKS[last["mark"]])
        if moved:
            getattr(n["room_role"], "focus")()

    def _draw_over(self, v):
        n, (mine, other) = self.dom_nodes, self._names()
        me_i = 1 if v["seat"] == "a" else 0  # cards 0, 2, 4 ... were answered by seat b
        own = [m for i, m in enumerate(v["marks"]) if i % 2 == me_i]
        theirs = [m for i, m in enumerate(v["marks"]) if i % 2 != me_i]
        line = lambda who, ms: "<li><strong>%s</strong><span>%d knew</span><span>%d partly</span><span>%d missed</span></li>" % (
            window.UI.esc(who), ms.count(2), ms.count(1), ms.count(0))
        n["over_rows"].innerHTML = line(mine + " (you)", own) + line(other, theirs)
        self.missed = v.get("missed") or []
        n["over_missed_h"].hidden = not self.missed
        n["over_missed"].innerHTML = "".join("<li><span>%s</span><b>%s</b></li>" % (window.UI.esc(c["text"]), window.UI.esc(c["answer"])) for c in self.missed)
        self.repeat_button.visible = bool(self.missed) and bool(state.me())
        self._show("over")

    @handle("join_button", "click")
    @handle("join_box", "pressed_enter")
    def join_button_click(self, **event_args):
        r = state.call("partner_join", self.code, self.join_box.text or "")
        if r:
            self._seat(self.code, r["token"])
            self.view = {}
            self._take(r)
            self._timer = window.setTimeout(self._poll, POLL)

    def mark_click(self, event):
        if self._busy:
            return
        self._busy = True
        try:
            v = anvil.server.call_s("partner_mark", self.code, self._seat(), self.view.get("pos"), int(event.currentTarget.getAttribute("data-m")))
        except anvil.server.AppOfflineError:
            state.toast("No signal. Tap again when it is back.", "error")
            return
        finally:
            self._busy = False
        self._quiet = 0
        self._take(v)
        if not self._timer and self.screen == "room":
            self._timer = window.setTimeout(self._poll, POLL)

    @handle("copy_button", "click")
    def copy_button_click(self, **event_args):
        try:
            window.navigator.clipboard.writeText(self.dom_nodes["url"].textContent)
            state.toast("Link copied.", "ok")
        except Exception:
            state.toast("Copying isn't allowed here. Select the link and copy it.", "error")

    def close_click(self, event):
        if confirm("The link stops working for both of you, and the names and marks are deleted.", title="Close this link?", role="app-dialog", buttons=[("Keep it", False), ("Close the link", True, "primary")]):
            r = state.call("partner_close", self.code, self._seat())
            if r:
                self._show("gone")

    @handle("repeat_button", "click")
    def repeat_button_click(self, **event_args):
        r = state.learn("rehearsal_repeat", [c["id"] for c in self.missed], state.today())
        self.repeat_button.visible = False
        state.toast("%s back in today's review." % state.plural(r["cards"], "card"), "ok")

    @handle("", "hide")
    def form_hide(self, **event_args):
        self._on = False
        if self._timer:
            window.clearTimeout(self._timer)
