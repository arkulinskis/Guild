"""The first principles of this course (one shared file, APP_MAKER/principles/kit). The texts are in content_principles.py, which
is generated: edit APP_MAKER/principles/content/<course>.json and run rollout.py, so the page and its recordings stay the same."""
import anvil.server

from . import Recordings
from .content_principles import SETS

AT: dict = {page: (s, v) for s in SETS for page, v in s["pages"].items()}


def _principle(s, pid):
    return next(p for p in s["principles"] if p["id"] == pid)


@anvil.server.callable
def principle_for(page):
    """The principle behind one lesson page (its address without the #, or the name the page gave itself), with its recording."""
    page = str(page or "")[:200]
    parts = page.split("/")
    for want in (page, "/".join(parts[:2]), parts[0]):
        if want in AT:
            s, (pid, here, _title) = AT[want]
            return {"found": True, "lang": s["lang"], "id": pid, "say": _principle(s, pid)["say"], "here": here,
                    "recording": Recordings.recordings_page("pr:" + want)}
    return {"found": False}


@anvil.server.callable
def principles_all(lang="en"):
    """Everything on #principles in one language (the course's first one when it doesn't have that language)."""
    s = next((x for x in SETS if x["lang"] == lang), SETS[0])
    rows = []
    for n, p in enumerate(s["principles"]):
        lessons = [{"title": v[2], "address": "" if ":" in page else "#" + page} for page, v in s["pages"].items() if v[0] == p["id"]]
        rows.append(dict(p, n=n + 1, lang=s["lang"], lessons=lessons))
    return {"lang": s["lang"], "title": s["title"], "intro": s["intro"], "layers": s["layers"], "wait": s["wait"], "tell": s["tell"],
            "tests": s["tests"], "principles": rows, "sort": s["sort"], "recordings": "principles" if s is SETS[0] else "principles/" + s["lang"]}
