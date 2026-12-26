from anvil import *
from anvil.js import window

from ._anvil_designer import PrintTemplate
from ... import lifetime, router, state
from ...compare import escape

PER_SHEET = 8  # two columns of four


class Print(PrintTemplate):
    """#print/<id>: a module's cards on paper. "Two-sided" prints a sheet of questions, then the matching answers with
    the columns swapped, so they line up when printed on both sides (flip on the long edge). "Fold" puts the answer next
    to its question. One sheet (8 cards) is free, whole modules belong to lifetime access (StudyExtras.print_cards)."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.data = {}
        try:
            self.data = state.learn("print_cards", args[0]) if args else {}
        except Exception as e:
            if "not found" not in str(e):
                raise
        self.found.visible, self.missing.visible = bool(self.data), not self.data
        self.style = "two"
        if self.data:
            state.set_attr(self.back_link, "href", router.href("collection", self.data["id"]))
            self._draw()

    def _cell(self, text, n, small=""):
        size = " long" if len(text) > 130 else ""
        return '<div class="pc%s"><small>%s</small><p>%s</p></div>' % (size, escape(small or "%d.%d" % (self.data["number"], n)), escape(text))

    def _draw(self):
        d, n = self.data, self.dom_nodes
        cards = d["cards"]
        n["title"].textContent = "Print: " + d["name"]
        n["note"].textContent = ("%s, %s." % (state.plural(len(cards), "card"), state.plural(self._pages(len(cards)), "page")))
        self.more_part.visible = not d["paid"] and d["total"] > len(cards)
        n["more"].textContent = "This is the free sheet: the first %d of %d cards." % (len(cards), d["total"])
        for el, s in ((self.st_two, "two"), (self.st_fold, "fold")):
            el.classes["on"] = s == self.style
        n["how"].textContent = ("Print on both sides, flipped on the long edge, then cut along the lines." if self.style == "two" else
                                "Print one side, cut along the lines across the page, then fold each strip down the middle.")
        foot = '<p class="pf">CAF Guide, unofficial study cards made by a civilian. Check the source for current information: %s</p>' % escape(d.get("source") or "canada.ca")
        out = []
        if self.style == "two":
            for i in range(0, len(cards), PER_SHEET):
                part = cards[i:i + PER_SHEET]
                q = [self._cell(c["text"], i + k + 1) for k, c in enumerate(part)]
                a = [self._cell(c["answer"], i + k + 1) for k, c in enumerate(part)]
                while len(a) < PER_SHEET:
                    q.append('<div class="pc"></div>')
                    a.append('<div class="pc"></div>')
                for k in range(0, PER_SHEET, 2):  # the back of a two-sided sheet is mirrored
                    a[k], a[k + 1] = a[k + 1], a[k]
                out += ['<section class="ps">%s%s</section>' % ("".join(x), foot) for x in (q, a)]
        else:
            for i in range(0, len(cards), PER_SHEET // 2):
                cells = "".join(self._cell(c["text"], i + k + 1) + self._cell(c["answer"], i + k + 1) for k, c in enumerate(cards[i:i + PER_SHEET // 2]))
                out.append('<section class="ps">%s%s</section>' % (cells, foot))
        n["sheets"].innerHTML = "".join(out)

    def _pages(self, n):
        per = PER_SHEET if self.style == "two" else PER_SHEET // 2
        sheets = (n + per - 1) // per
        return sheets * 2 if self.style == "two" else sheets

    def style_click(self, event):
        self.style = event.currentTarget.getAttribute("data-s")
        self._draw()

    @handle("print_button", "click")
    def print_button_click(self, **event_args):
        window.print()

    @handle("more_button", "click")
    def more_button_click(self, **event_args):
        lifetime.offer("Printing whole modules")
