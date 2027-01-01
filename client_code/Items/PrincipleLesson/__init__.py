from anvil import *

from ._anvil_designer import PrincipleLessonTemplate


class PrincipleLesson(PrincipleLessonTemplate):
    """One lesson that trains a principle. item = {title, address}; no address = the title only."""

    def __init__(self, **properties):
        super().__init__(**properties)
        i, n = self.item, self.dom_nodes
        n["link"].hidden, n["plain"].hidden = not i["address"], bool(i["address"])
        if i["address"]:
            n["link"].textContent = i["title"]
            n["link"].setAttribute("href", i["address"])
        else:
            n["plain"].textContent = i["title"]
