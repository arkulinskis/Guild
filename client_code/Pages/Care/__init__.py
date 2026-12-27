from anvil import *
import anvil.js
import anvil.media
import anvil.server
from anvil.js import window

from ._anvil_designer import CareTemplate
from ... import router, state

STATUS = {"none": "No French", "draft": "Draft, not shown", "stale": "English changed, not shown", "approved": "Shown to learners"}
TABS = ("reports", "french", "tips")


class Care(CareTemplate):
    """#care, #care/french, #care/tips (admins): what learners reported, the French version beside each English card, and tips
    that wait to be read. French is written, imported and approved here; nothing is translated by itself, drafts are marked and
    learners only ever see what was approved. Server: CardCare.py."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.tab = args[0] if args and args[0] in TABS else "reports"
        self.module, self.filter, self.rows = None, "all", []
        self._draw()

    def _draw(self):
        c = anvil.server.call("admin_care")
        for el, t, text in ((self.t_reports, "reports", "Reports (%d)" % c["reports"]), (self.t_french, "french", "French (%s)" % state.plural(c["drafts"], "draft")),
                            (self.t_tips, "tips", "Tips (%d waiting)" % c["tips"])):
            el.classes["on"] = t == self.tab
            anvil.js.get_dom_node(el).textContent = text
        self.reports_part.visible, self.french_part.visible, self.tips_part.visible = self.tab == "reports", self.tab == "french", self.tab == "tips"
        getattr(self, "_draw_" + self.tab)()

    def tab_click(self, event):
        self.tab = event.currentTarget.getAttribute("data-v")
        router.replace("care", "" if self.tab == "reports" else self.tab)
        self._draw()

    def _none(self, node, text):
        self.dom_nodes[node].innerHTML = '<li class="cg-none">%s</li>' % window.UI.esc(text)

    # ---- error reports
    def _draw_reports(self):
        r = anvil.server.call("admin_reports")
        self.rows, esc = r.get("reports") or [], window.UI.esc
        if not self.rows:
            self._none("reports", r.get("error") or "No open reports. Learners can report a card with one tap on its answer side.")
            return
        out = []
        for i, g in enumerate(self.rows):
            card = g["card"]
            why = ", ".join("%s%s" % (k, " (%d)" % v if v > 1 else "") for k, v in g["reasons"].items())
            head = "<small>%s · %s</small>" % (esc(state.plural(g["count"], "report")), esc(why))
            if card is None:
                out.append('<li>%s<p>This card was deleted: %s</p><div class="ui-row"><button type="button" class="ui-btn sm" data-a="kept" data-i="%d">Close</button></div></li>' % (
                    head, esc(g["was"].get("text") or ""), i))
                continue
            out.append('<li>%s<h3>%s</h3><p>%s</p>%s<p class="muted small">Module %s, %s%s%s</p><div class="ui-row">'
                       '<button type="button" class="ui-btn sm" data-a="edit" data-i="%d">Edit the card</button><button type="button" class="ui-btn sm" data-a="fixed" data-i="%d">Fixed</button>'
                       '<button type="button" class="ui-btn sm ghost" data-a="kept" data-i="%d">The card is right</button></div></li>' % (
                           head, esc(card["text"]), esc(card["answer"]), '<p class="muted small">%s</p>' % esc(card["explanation"]) if card["explanation"] else "",
                           esc(card["number"]), esc(card["part"]),
                           ' · <a href="%s" target="_blank" rel="noopener">open the source</a>' % esc(card["source"]) if card["source"] else " · no public source on this part",
                           " · changed since the report" if g["changed"] else "", i, i, i))
        self.dom_nodes["reports"].innerHTML = "".join(out)

    def _edit(self, card):
        from ...Dialogs.Edit import Edit
        return alert(Edit(kind="card", item={"id": card["id"], "question": card["text"], "answer": card["answer"], "explanation": card["explanation"],
                                             "concept": card["concept"]}, quiz_id=card["part_id"]), buttons=[], large=True, role="app-dialog", dismissible=False)

    def reports_click(self, event):
        a, i = event.target.getAttribute("data-a"), event.target.getAttribute("data-i")
        if not a:
            return
        g = self.rows[int(i)]
        if a == "edit":
            if not self._edit(g["card"]):
                return
            state.toast("Card saved. Mark the report as fixed when you are done.", "ok")
        elif not state.call("admin_report_close", g["key"], a):
            return
        self._draw()

    # ---- French
    def _draw_french(self):
        r = anvil.server.call("admin_french", self.module, self.filter)
        esc, n = window.UI.esc, self.dom_nodes
        self.fr_cards_part.visible = bool(self.module)
        if r.get("error"):
            self._none("fr_mods", r["error"])
            return
        n["fr_mods"].innerHTML = "".join(
            '<li%s><button type="button" data-m="%s"><b>%s</b> %s</button><span>%d without French</span><span>%s</span><span>%d shown</span></li>' % (
                ' class="on"' if m["id"] == self.module else "", esc(m["id"]), state.pad(m["number"]), esc(m["title"]), m["none"],
                esc(state.plural(m["draft"] + m["stale"], "draft")), m["approved"]) for m in r["modules"])
        if not self.module:
            return
        for el in (self.f_all, self.f_none, self.f_draft, self.f_stale, self.f_check, self.f_approved):
            el.classes["on"] = anvil.js.get_dom_node(el).getAttribute("data-v") == self.filter
        self.cards = {c["id"]: c for c in r["cards"]}
        out = []
        for c in r["cards"]:
            fr = c["fr"]
            notes = "".join("<li>%s</li>" % esc(x) for x in c["notes"])
            out.append('<li><div class="cg-side"><div><small>English</small><h3>%s</h3><p>%s</p><p class="muted small">%s</p></div><div lang="fr-CA"><small lang="en">French · %s%s</small>%s</div></div>%s'
                       '<div class="ui-row"><button type="button" class="ui-btn sm" data-a="write" data-c="%s">%s</button>%s</div></li>' % (
                           esc(c["text"]), esc(c["answer"]), esc(c["explanation"]), STATUS[c["status"]], " · machine draft" if c["origin"] == "machine" else "",
                           ("<h3>%s</h3><p>%s</p><p class=\"muted small\">%s</p>" % (esc(fr["text"]), esc(fr["answer"]), esc(fr["explanation"]))) if fr else "<p class=\"muted\" lang=\"en\">Nothing yet.</p>",
                           '<ul class="cg-notes">%s</ul>' % notes if notes else "", esc(c["id"]), "Read and approve" if c["status"] in ("draft", "stale") else "Change the French" if fr else "Write the French",
                           '<button type="button" class="ui-btn sm ghost" data-a="hide" data-c="%s">Stop showing it</button>' % esc(c["id"]) if c["status"] == "approved" else ""))
        n["fr_cards"].innerHTML = "".join(out) or '<li class="cg-none">Nothing in this view.</li>'

    def mods_click(self, event):
        b = event.target.closest("button")
        if b:
            m = b.getAttribute("data-m")
            self.module = None if m == self.module else m
            self._draw_french()

    def filter_click(self, event):
        self.filter = event.currentTarget.getAttribute("data-v")
        self._draw_french()

    def cards_click(self, event):
        a, cid = event.target.getAttribute("data-a"), event.target.getAttribute("data-c")
        if a == "write":
            from ...Dialogs.French import French
            if alert(French(card=self.cards[cid]), buttons=[], large=True, role="app-dialog", dismissible=False):
                self._draw()
        elif a == "hide" and state.call("admin_french_unapprove", cid):
            self._draw()

    @handle("export_button", "click")
    def export_button_click(self, **event_args):
        r = state.call("admin_french_export", self.module)
        if not r:
            return
        if not r["count"]:
            state.toast("Every card here has a French version.")
            return
        anvil.media.download(anvil.BlobMedia("application/json", r["text"].encode("utf-8"), name="cards-without-french.json"))

    @handle("import_loader", "change")
    def import_loader_change(self, file, **event_args):
        if file is None:
            return
        try:
            r = state.call("admin_french_import", file.get_bytes().decode("utf-8"), bool(self.machine_box.checked))
        except UnicodeDecodeError:
            state.toast("That file isn't text.", "error")
            r = None
        self.import_loader.clear()
        if r:
            state.toast("%s saved, %d left out. Learners see none of them until you approve." % (state.plural(r["saved"], "draft"), r["skipped"]), "ok")
            self._draw()

    # ---- tips
    def _draw_tips(self):
        r = anvil.server.call("admin_tips")
        esc, tips = window.UI.esc, r.get("tips") or []
        if not tips:
            self._none("tips", r.get("error") or "No tips yet. Members can suggest one on the page \"What I wish I knew\".")
            return
        self.dom_nodes["tips"].innerHTML = "".join(
            '<li><small>%s · %s · %s</small><p>%s</p><div class="ui-row">%s</div></li>' % (
                "Waiting" if t["status"] == "waiting" else "Shown", esc(t["category"]), esc(state.fmt_date(t["created"])), esc(t["text"]),
                ('<button type="button" class="ui-btn sm" data-a="approved" data-t="%s">Show it</button><button type="button" class="ui-btn sm ghost" data-a="declined" data-t="%s">Decline</button>' % (esc(t["id"]), esc(t["id"])))
                if t["status"] == "waiting" else '<button type="button" class="ui-btn sm ghost" data-a="declined" data-t="%s">Take it down</button>' % esc(t["id"])) for t in tips)

    def tips_click(self, event):
        a = event.target.getAttribute("data-a")
        if a and state.call("admin_tip_set", event.target.getAttribute("data-t"), a):
            self._draw()
