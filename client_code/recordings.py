"""Playing the recorded lessons (server: Recordings.py, player: theme/assets/yv-player.js; same file in every course app).

    recordings.page(address)             what belongs to a page (Components/RecordingBar uses it)
    recordings.play(row)                 play or pause a row; a locked one shows the offer
    recordings.offer(info)               the way to buy, or "on sale soon" while there is no Stripe key
"""
import anvil.js
import anvil.server
from anvil.js import window

from . import lifetime, state

_s: dict = {"ready": False, "info": {}}


def _player():
    if not _s["ready"]:
        window.YV.setup(anvil.js.report_exceptions(_wanted))
        _s["ready"] = True
    return window.YV


def _wanted(rec_id, at=None):
    """The player needs a link: the next or previous lesson, or a new link for one that ran out."""
    _open(rec_id, at)


def _open(rec_id, at=None):
    r = state.call_quiet("recording_link", rec_id)
    if r is None:
        state.toast("We couldn't load that recording. Check your connection and try again.", "error")
    elif r["ok"]:
        _player().open(r, at)
        return
    elif r.get("locked"):
        offer(_s["info"])
    else:
        state.toast(r["error"], "error")
    _player().failed()


def play(row):
    if not row["open"]:
        offer(_s["info"])
    elif not _player().toggle(row["id"]):   # not the one in the player: fetch its link
        _open(row["id"])


def page(address):
    r = state.call_quiet("recordings_page", address) or {"rows": []}
    if r["rows"]:
        remember(r)
    return r


def remember(info):
    _s["info"] = info
    _player().allow(bool(info["access"]))   # someone signed out or lost access: a paid lesson stops


def paint():
    """After rows were drawn: mark the one that plays and the ones heard to the end."""
    _player().paint()


def money(info):
    p = float(info.get("price") or 0)
    p = "%d" % p if p == int(p) else "%.2f" % p
    return "$" + p if info.get("currency") == "USD" else "%s %s" % (info.get("currency"), p)


def terms(info):
    """One line on how to get them, in the words that are true today."""
    if info.get("sale"):
        return "The recordings come with lifetime access: %s, paid once." % money(info)
    return "The recordings go on sale soon. The free sample plays now."


def offer(info):
    if info.get("sale"):
        lifetime.offer("This recording")
    else:
        state.toast("The recordings go on sale soon. Until then you can play the free sample.")


def name(component, text):
    """What a screen reader calls a search box or a list."""
    node = anvil.js.get_dom_node(component)
    node = node if node.matches("input, select") else node.querySelector("input, select")
    getattr(node, "setAttribute")("aria-label", text)


def clock(secs):
    m, s = divmod(int(round(secs or 0)), 60)
    return "%d:%02d" % (m, s)
