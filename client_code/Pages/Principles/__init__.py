import anvil.server
from anvil import *

from ._anvil_designer import PrinciplesTemplate
from ... import principles, state


class Principles(PrinciplesTemplate):
    """#principles: the few things that hold in every case of this field, the order to learn the rest in, and a drill that tells
    principles from rules and values. Server: principles_all."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        lang = getattr(state, "lang", None)   # only some courses have a second language
        d = self.data = anvil.server.call("principles_all", lang() if lang else "en")
        w = self.words = principles.words(d["lang"])
        n = self.dom_nodes
        n["page"].setAttribute("lang", d["lang"])
        for k in ("title", "intro", "wait", "tell"):
            n[k].textContent = d[k]
        for k in ("order", "tell", "list", "sort"):
            n["h_" + k].textContent = w[k]
        for k in ("principles", "systems", "methods", "tools"):
            n["l_" + k].textContent, n["w_" + k].textContent, n[k].textContent = w[k], w["when_" + k], d["layers"][k]
        for k, t in zip(("test0", "test1", "test2"), d["tests"]):
            n[k].textContent = t
        n["sort_lead"].textContent = w["sort_lead"]
        self.recording_bar.page = d["recordings"]
        self.principles_panel.items = d["principles"]
        self.value_button.text, self.rule_button.text, self.principle_button.text = w["value"], w["kind_rule"], w["kind_principle"]
        self._start()

    def _start(self):
        self._at, self._right, self._done = 0, 0, False
        self._ask()

    def _ask(self):
        rows, n, w = self.data["sort"], self.dom_nodes, self.words
        n["count"].textContent = w["count"] % (self._at + 1, len(rows))
        n["quote"].textContent = rows[self._at]["say"]
        n["back"].textContent = ""
        self.answers.visible, self.next_button.visible = True, False

    def _answer(self, kind):
        row, w = self.data["sort"][self._at], self.words
        good = kind == row["kind"]
        self._right += 1 if good else 0
        self.dom_nodes["back"].textContent = (w["right"] if good else w["wrong"] % w["k_" + row["kind"]]) + row["why"]
        last = self._at + 1 == len(self.data["sort"])
        self.next_button.text = w["see"] if last else w["next"]
        self.answers.visible, self.next_button.visible = False, True

    @handle("value_button", "click")
    def value_button_click(self, **event_args):
        self._answer("value")

    @handle("rule_button", "click")
    def rule_button_click(self, **event_args):
        self._answer("rule")

    @handle("principle_button", "click")
    def principle_button_click(self, **event_args):
        self._answer("principle")

    @handle("next_button", "click")
    def next_button_click(self, **event_args):
        rows, n, w = self.data["sort"], self.dom_nodes, self.words
        if self._done:
            self._start()
        elif self._at + 1 < len(rows):
            self._at += 1
            self._ask()
        else:
            self._done = True
            n["count"].textContent, n["back"].textContent = "", ""
            n["quote"].textContent = w["end"] % (self._right, len(rows))
            self.next_button.text = w["again"]
