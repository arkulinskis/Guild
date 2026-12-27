import json

from anvil import *
import anvil.js
from anvil.js import window

from ._anvil_designer import SoundsTemplate
from ... import facts, state

TABS = ("letters", "ranks", "commands")
RATES = (0.7, 1, 1.2)


class Sounds(SoundsTemplate):
    """#sounds: hear and read how ranks, drill commands and the spelling alphabet sound, in English and Canadian French. The
    voice is the device's own (cg-listen.js); people pick one, because devices differ a lot. Every row also shows the sound in
    writing, so the page works without any voice. "Spell a word" turns a word into the alphabet."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.tab = args[0] if args and args[0] in TABS else "letters"
        self.lang = "fr" if state.store_get("soundLang") == "fr" else "en"
        self.rate = 1
        self.playing = None
        self._run, self._line = 0, []
        self.ok = bool(getattr(window, "CGListen", None) and window.CGListen.ok)
        self.no_voice.visible, self.voice_part.visible = not self.ok, self.ok
        state.set_control_attr(self.spell_box, "aria-label", "A word or a name to spell")
        state.set_control_attr(self.spell_box, "maxlength", "24")
        state.set_control_attr(self.spell_box, "autocomplete", "off")
        self._draw()

    # ---- what is on the page
    def _rows(self):
        """[(big, how it sounds, what the voice says)] for the open tab in the chosen language."""
        fr = self.lang == "fr"
        if self.tab == "letters":
            return [(a + " " + word, say_fr if fr else say_en, word) for a, word, say_en, say_fr in facts.LETTERS]
        if self.tab == "commands":
            return [(facts.shown(f if fr else e), facts.shown(e if fr else f), facts.spoken(f if fr else e)) for e, f in facts.COMMANDS]
        side = facts.NAVY if state.store_get("soundSide") == "navy" else facts.ARMY
        return [("%s (%s)" % ((r["fr"], r["fr_ab"]) if fr else (r["en"], r["en_ab"])), r["fr_say"] if fr else r["en_say"],
                 r["fr"].replace("(", ", ").replace(")", "") if fr else r["en"].replace("(N)", ", Navy").replace("(", ", ").replace(")", "")) for r in side]

    def _draw(self):
        n, fr = self.dom_nodes, self.lang == "fr"
        for el, t in ((self.t_letters, "letters"), (self.t_ranks, "ranks"), (self.t_commands, "commands")):
            el.classes["on"] = t == self.tab
        for el, v in ((self.l_en, "en"), (self.l_fr, "fr")):
            el.classes["on"] = v == self.lang
        for el, v in ((self.r_slow, 0.7), (self.r_mid, 1), (self.r_fast, 1.2)):
            el.classes["on"] = v == self.rate
        navy = state.store_get("soundSide") == "navy"
        self.side_part.visible = self.tab == "ranks"
        self.sd_army.classes["on"], self.sd_navy.classes["on"] = not navy, navy
        self.spell_part.visible = self.tab == "letters"
        esc = window.UI.esc
        lang = ' lang="fr-CA"' if fr else ""
        n["rows"].innerHTML = "".join(
            '<li><button type="button" data-i="%d"%s><i class="ic ic-volume" aria-hidden="true"></i><span><b%s>%s</b><small%s>%s</small></span></button></li>' % (
                i, "" if self.ok else " disabled", lang, esc(big), ' lang="fr-CA"' if (self.tab == "commands" and not fr) else "", esc(small))
            for i, (big, small, _) in enumerate(self._rows()))
        n["about"].innerHTML = {
            "letters": 'Each word with its official spoken form. The capitals show how to say it. From <a href="%s" target="_blank" rel="noopener">the government radio guide RIC-21</a>, read %s. Where the French page prints Zulu with an extra syllable, this list uses the plain form.' % (facts.RIC_FR if fr else facts.RIC_EN, facts.READ),
            "ranks": 'Ranks from <a href="%s" target="_blank" rel="noopener">canada.ca</a>, read %s. The small line is this app\'s own rough spelling of the sound, not an official one. For Lieutenant you will often hear "lef-TEN-ant" in the Canadian forces; no official page was found that settles it, so go with your instructors.' % (facts.RANKS_FR if fr else facts.RANKS_EN, facts.READ),
            "commands": 'The big line is the command, the small line is the same one in %s. A dash marks the pause: the part before it warns you, the part after it is when you move. From the public drill manual, <a href="%s" target="_blank" rel="noopener">chapter 2</a> and <a href="%s" target="_blank" rel="noopener">chapter 3</a>, read %s. On the square, your instructor\'s version counts.' % (
                "English" if fr else "French", facts.DRILL_FR if fr else facts.DRILL_EN, facts.DRILL3_FR if fr else facts.DRILL3_EN, facts.READ)}[self.tab]
        self._draw_voices()
        self._draw_spell()

    def _draw_voices(self, *args):
        if not self.ok:
            return
        vs = json.loads(str(window.CGListen.voices(self.lang)))
        want = "ca"
        items = [("%s · %s%s" % (v["name"].replace("Microsoft ", "").split(" - ")[0], v["lang"], "" if v["local"] else " · online"), v["id"]) for v in vs]
        chosen = state.store_get("voice_" + self.lang)
        self.voice_drop.items = items
        self.voice_drop.visible = bool(items)
        if items:
            self.voice_drop.selected_value = chosen if chosen in [i for _, i in items] else items[0][1]
        local_ca = [v for v in vs if v["lang"].lower().endswith(want)]
        name = "French" if self.lang == "fr" else "English"
        self.dom_nodes["voice_note"].textContent = (
            "This device has no %s voice. The written sounds still work, and most phones let you add a voice in their speech settings." % name if not vs else
            ("" if local_ca else "No Canadian %s voice here, so the accent will be a different one. " % name) +
            ("Voices marked online send the words to the voice's maker to be spoken." if [1 for v in vs if not v["local"]] else ""))

    @handle("voice_drop", "change")
    def voice_drop_change(self, **event_args):
        state.store_set("voice_" + self.lang, self.voice_drop.selected_value)
        self._say(["Bravo" if self.lang == "en" else "Bonjour"], [])

    # ---- speaking
    def _light(self, index):
        for el in getattr(window.Array, "from")(self.dom_nodes["rows"].querySelectorAll("button")):
            el.classList.toggle("on", el.getAttribute("data-i") == str(index))

    def _say(self, texts, indexes):
        """Say the texts one after another, lighting each row while it sounds."""
        if not self.ok:
            return
        self._run += 1
        run, line = self._run, list(texts)

        def step(k):
            if run != self._run:
                return
            if k >= len(line):
                self._light(-1)
                self.all_button.text = "Play them all"
                return
            self._light(indexes[k] if k < len(indexes) else -1)

            def done(result, *args):
                if run != self._run:
                    return
                if str(result) == "failed":
                    self._quiet()
                    state.toast("This device's voice didn't answer. Try another voice, or read the spelling.", "error")
                    return
                window.setTimeout(anvil.js.report_exceptions(lambda *a: step(k + 1)), 260)
            window.CGListen.say(line[k], self.lang, self.rate, anvil.js.report_exceptions(done))
        step(0)

    def _quiet(self):
        self._run += 1
        if self.ok:
            window.CGListen.hush()
        self._light(-1)
        self.all_button.text = "Play them all"

    def row_click(self, event):
        b = event.target.closest("button")
        if b:
            self.all_button.text = "Play them all"
            i = int(b.getAttribute("data-i"))
            self._say([self._rows()[i][2]], [i])

    @handle("all_button", "click")
    def all_button_click(self, **event_args):
        if self.all_button.text == "Stop":
            self._quiet()
            return
        rows = self._rows()
        self._say([r[2] for r in rows], list(range(len(rows))))
        self.all_button.text = "Stop"

    # ---- choices
    def tab_click(self, event):
        self.tab = event.currentTarget.getAttribute("data-v")
        self._quiet()
        self._draw()

    def lang_click(self, event):
        self.lang = event.currentTarget.getAttribute("data-v")
        state.store_set("soundLang", self.lang)
        self._quiet()
        self._draw()

    def side_click(self, event):
        state.store_set("soundSide", event.currentTarget.getAttribute("data-v"))
        self._quiet()
        self._draw()

    def rate_click(self, event):
        self.rate = float(event.currentTarget.getAttribute("data-v"))
        self._draw()

    # ---- spell a word
    def _spelled(self):
        from ...compare import plain
        by = {a: (word, en, fr) for a, word, en, fr in facts.LETTERS}
        return [by[ch] for ch in plain(self.spell_box.text or "").upper()[:24] if ch in by]

    @handle("spell_box", "change")
    def spell_box_change(self, **event_args):
        self._draw_spell()

    @handle("spell_box", "pressed_enter")
    @handle("spell_button", "click")
    def spell_button_click(self, **event_args):
        self._quiet()
        self._say([w for w, _, _ in self._spelled()], [])

    def _draw_spell(self):
        words = self._spelled()
        self.dom_nodes["spelled"].textContent = " ".join(w for w, _, _ in words) or "Type a word to see it spelled, for example your last name. It stays on this page."
        self.spell_button.enabled = bool(words) and self.ok

    @handle("", "show")
    def form_show(self, **event_args):
        if self.ok:
            window.CGListen.onVoices = anvil.js.report_exceptions(self._draw_voices)  # some browsers bring their list late

    @handle("", "hide")
    def form_hide(self, **event_args):
        self._quiet()
        if self.ok:
            window.CGListen.onVoices = None
