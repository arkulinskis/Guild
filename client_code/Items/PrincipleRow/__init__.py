from anvil import *

from ._anvil_designer import PrincipleRowTemplate
from ... import principles


class PrincipleRow(PrincipleRowTemplate):
    """One principle: the sentence, and on opening why it holds, the rule sold in its place, how to train it and where.
    item = a row of principles_all."""

    def __init__(self, **properties):
        super().__init__(**properties)
        i, n = self.item, self.dom_nodes
        w = principles.words(i["lang"])
        n["row"].setAttribute("lang", i["lang"])
        n["n"].textContent = str(i["n"])
        for k in ("name", "say", "why", "rule", "breaks", "instead", "train", "ask"):
            n[k].textContent = i[k]
        for k in ("why", "rule", "instead", "train", "ask", "lessons"):
            n["h_" + k].textContent = w[k]
        if i["n"] == 1:
            n["row"].setAttribute("open", "")
        n["h_lessons"].hidden = not i["lessons"]
        self.lessons_panel.items = i["lessons"]
