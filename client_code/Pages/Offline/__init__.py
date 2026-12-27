from anvil import *
import anvil.js
import anvil.server
from anvil.js import window

from ._anvil_designer import OfflineTemplate
from ... import offline, router, state


def size(chars):
    return "%.1f MB" % (chars / 1000000.0) if chars > 100000 else "%d KB" % max(1, chars // 1000)


class Offline(OfflineTemplate):
    """#offline: studying without a signal. With a signal: keep the cards on this device or take them off, what exactly is
    saved, how many answers still wait. Without one: this is the home page, with today's reviews and every saved module.
    What moves where is in client_code/offline.py. Guests: their progress lives in the tab, so the page explains that."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self._draw()

    def _draw(self):
        n, me, gone = self.dom_nodes, state.me(), offline.now()
        member = bool(me) and not me.get("guest")
        ready = member and offline.on()
        kept = ready and offline.kept()
        self.study_part.visible = kept
        self.start_part.visible = ready and not kept and not gone
        self.saved_part.visible = ready
        self.guest_part.visible = not ready
        self.manage_part.visible = kept
        self.update_button.visible = not gone
        n["title"].textContent = "No signal, keep going" if gone else "Study without a signal"
        w = offline.waiting() if ready else {"rate": 0, "session": 0, "others": 0}
        if gone:
            n["lead"].textContent = ("Your cards are on this device. Rate them as always; every answer is sent when the signal is back."
                                     if kept else "The cards aren't saved on this device yet. These still work:")
        else:
            n["lead"].textContent = "Trains, basements, long drives: study there too. Answers given without a signal join your account later, each at its own time, also when you used two devices."
        self.public_part.visible = gone
        if not ready:
            n["guest_text"].textContent = ("Open the app with a signal and sign in once to save cards here." if gone else
                                           "Offline study is still being set up for accounts. Please look again later." if member else
                                           "This needs an account, because the answers have to come together somewhere. A guest's progress lives in this tab only.")
            self.guest_link.visible = not gone and not member
            return
        # what is saved here
        m, s = offline.meta(), None
        items = ["Your name, email, streak and XP, to open the app without a signal"]
        if kept:
            s = offline.summary()
            items.insert(0, "%s in %s (%s), saved %s" % (state.plural(s["cards"], "card"), state.plural(len(s["modules"]), "module"), size(s["size"]),
                                                         state.ago(anvil.js.new(window.Date, m["saved_at"] * 1000).toISOString())))
            items.insert(1, "Your own progress on each card, and your plan")
        n["saved"].innerHTML = "".join("<li>%s</li>" % window.UI.esc(x) for x in items)
        total = w["rate"] + w["session"]
        n["wait"].textContent = ("Everything you answered has reached your account." if not total else
                                 "%s still on this device, waiting for a signal." % (state.plural(w["rate"], "answer") if w["rate"] else "A finished session is"))
        n["wait"].className = "cg-wait" + (" on" if total else "")
        n["others"].hidden = not w["others"]
        n["others"].textContent = "%s from another account also wait here. They go out when that person signs in on this device." % state.plural(w["others"], "answer")
        self.send_button.visible = bool(total) and not gone
        if s:
            self._draw_study(s)

    def _draw_study(self, s):
        n, esc = self.dom_nodes, window.UI.esc
        rows = []
        t = s["today"]
        if t and t["size"]:
            rows.append(("#today", "Today's set", "%d to review and %d new, %s to go" % (t["due"], t["new"], state.plural(t["days"], "day"))))
        if s["due"]:
            rows.append(("#review", "Review %s" % state.plural(s["due"], "due card"), "From all your modules"))
        if s["weak"]:
            rows.append(("#weak", "Weak spots today", state.plural(s["weak"], "card")))
        if s["tough"]:
            rows.append(("#tough", state.plural(s["tough"], "tough card"), "Missed three times or more"))
        n["sets"].innerHTML = "".join('<a href="%s"><i class="ic ic-play"></i><span><strong>%s</strong><small>%s</small></span></a>' % tuple(esc(x) for x in r) for r in rows)
        n["sets"].hidden = not rows
        n["mods"].innerHTML = "".join('<li><a href="%s"><b>%s</b><span>%s</span><small>%s</small></a></li>' % (
            esc(router.href("module", m["id"])), state.pad(m["number"]), esc(m["title"]),
            " · ".join(x for x in ("%d due" % m["due"] if m["due"] else "", "%d new" % m["new"] if m["new"] else "", "" if m["due"] or m["new"] else "nothing due") if x))
            for m in s["modules"])

    def _fetch(self, button):
        button.enabled = False
        bar = self.dom_nodes["progress"]
        bar.hidden = False

        def tell(done, total):
            bar.textContent = "Saving module %d of %d" % (min(done + 1, total), total)
        try:
            window.CGStore.keep()  # ask the browser not to throw it away when space gets tight
            good = offline.refresh(tell)
            state.toast("Saved. You can study here without a signal now." if good else "That didn't finish. What arrived is kept; try again to complete it.",
                        "ok" if good else "error")
        except anvil.server.AppOfflineError:
            offline.lost()
            state.toast("The signal went away. Try again when it is back.", "error")
        finally:
            button.enabled = True
            bar.hidden = True
        self._draw()

    @handle("keep_button", "click")
    def keep_button_click(self, **event_args):
        self._fetch(self.keep_button)

    @handle("update_button", "click")
    def update_button_click(self, **event_args):
        if offline.now():
            state.toast("There is no signal right now.", "error")
            return
        self._fetch(self.update_button)

    @handle("remove_button", "click")
    def remove_button_click(self, **event_args):
        if confirm("Take the cards off this device? Your progress is safe in your account.", title="Remove the saved cards?", role="app-dialog", buttons=[("Keep them", False), ("Remove them", True, "primary")]):
            offline.forget_cards()
            self._draw()

    @handle("send_button", "click")
    def send_button_click(self, **event_args):
        if offline.flush():
            state.toast("Your answers are in your account.", "ok")
        else:
            state.toast("They couldn't be sent yet. They stay here and go out later.", "error")
        self._draw()
