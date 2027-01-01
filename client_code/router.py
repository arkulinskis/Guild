"""Page addresses: #name/arg1/arg2 -> a page Form (open_form), with sign-in rules.

Links in templates are plain <a href="#home">; code calls router.go("collection", id).

    PAGES[name] = (who may open it, browser-tab title)   who: None = anyone, "guest" = signed out only,
                  "user" = signed in or trying it as a guest, "admin"
The old JavaScript version had no addresses (one page that swapped its content), so these are new:
    #auth #auth/signup #auth/reset     sign in, create an account, reset the password (the front page)
    #home                              the learning path
    #collection/<id>                   one module and its parts
    #quiz/<id>                         study one part        #module/<id>  study a whole module
    #review                            the daily review of due cards from every module
    #tough                             the cards missed most often
    #rehearse #rehearse/<id>           a rehearsal: open questions against the clock (your track, or one module)
    #listen #listen/<id>               listen to cards hands-free
    #print/<id>                        printable cards for a module
    #try/<number>                      a public link: opens module <number>, as a guest when nobody is signed in
    #weak #today                       today's weak spots; the plan's set for today
    #ways                              every way to study on one page (anyone)
    #quick #sounds #packing #wish      quick-fire ranks, sound it out, the packing list, tips (anyone, also without a signal)
    #partner #partner/<code>           quiz a partner: your links; the shared deck (anyone with the link)
    #offline                           study without a signal; the home page while there is none
    #care #care/french #care/tips      card care (admins): reports, French beside English, tips
    #profile                           your profile           #curriculum   Manage curriculum (admins; #admin too)
New page: add it to PAGES and to _form().
"""
import anvil
import anvil.js
import anvil.server
from anvil.js import window

from . import offline, state

PAGES = {
    "auth": ("guest", "Sign in"),
    "home": ("user", "Your learning path"),
    "collection": ("user", "Module"),
    "quiz": ("user", "Study"),
    "module": ("user", "Study a module"),
    "review": ("user", "Daily review"),
    "tough": ("user", "Tough cards"),
    "rehearse": ("user", "Rehearsal"),
    "listen": ("user", "Listen"),
    "print": ("user", "Print cards"),
    "weak": ("user", "Weak spots"),
    "today": ("user", "Today's set"),
    "ways": (None, "All ways to study"),
    "quick": (None, "Quick-fire ranks"),
    "sounds": (None, "Sound it out"),
    "packing": (None, "Packing and papers"),
    "wish": (None, "What I wish I knew"),
    "partner": (None, "Quiz a partner"),
    "offline": (None, "Study without a signal"),
    "care": ("admin", "Card care"),
    "principles": (None, "First principles"),
    "audio": (None, "Listen to the course"),
    "profile": ("user", "Your profile"),
    "curriculum": ("admin", "Manage curriculum"),
    "admin": ("admin", "Manage curriculum"),
}
STUDY = ("quiz", "module", "review", "tough", "weak", "today")  # one page, six ways in
NAV = []  # no main menu: the header has the Lookup button and the account menu (as in the old app)
APP_NAME = "CAF Guide"
_r: dict = {"after": "", "listening": False, "page": None, "shell": None}


def _form(name):
    """The page's Form class (imported when first needed, so start-up stays quick)."""
    if name == "auth":
        from .Pages.Auth import Auth
        return Auth
    if name == "home":
        from .Pages.Home import Home
        return Home
    if name == "collection":
        from .Pages.Collection import Collection
        return Collection
    if name in STUDY:
        from .Pages.Study import Study
        return Study
    if name == "rehearse":
        from .Pages.Rehearse import Rehearse
        return Rehearse
    if name == "listen":
        from .Pages.Listen import Listen
        return Listen
    if name == "print":
        from .Pages.Print import Print
        return Print
    if name == "principles":
        from .Pages.Principles import Principles
        return Principles
    if name == "audio":
        from .Pages.Audio import Audio
        return Audio
    if name == "profile":
        from .Pages.Profile import Profile
        return Profile
    if name == "ways":
        from .Pages.Ways import Ways
        return Ways
    if name == "quick":
        from .Pages.Quick import Quick
        return Quick
    if name == "sounds":
        from .Pages.Sounds import Sounds
        return Sounds
    if name == "packing":
        from .Pages.Packing import Packing
        return Packing
    if name == "wish":
        from .Pages.Wish import Wish
        return Wish
    if name == "partner":
        from .Pages.Partner import Partner
        return Partner
    if name == "offline":
        from .Pages.Offline import Offline
        return Offline
    if name == "care":
        from .Pages.Care import Care
        return Care
    from .Pages.Curriculum import Curriculum
    return Curriculum


def _works_offline(name):
    return name in offline.PAGES and (name not in STUDY or (offline.on() and offline.kept()))


def parse(hash_text):
    h = (hash_text or "").lstrip("#").lstrip("!").lstrip("/").split("?")[0]
    parts = [window.decodeURIComponent(p) for p in h.split("/") if p]
    return (parts[0] if parts else ""), parts[1:]


def href(name, *args):
    """'#name/arg1/arg2' with every part URL-encoded (row ids contain brackets and commas)."""
    return "#" + "/".join([name] + [window.encodeURIComponent(str(a)) for a in args if a not in (None, "")])


def home_page():
    return "home" if state.me() else "auth"


def current():
    return _r["page"]


def _try(args):
    """#try/16, a link anyone can open: module 16, as a guest when nobody is signed in."""
    if not state.me():
        from . import auth
        auth.try_as_guest()
    col = anvil.server.call("module_id", args[0]) if args else None
    if args and not col:
        state.toast("That module isn't in the guide any more. Here is the whole learning path.", "error")
    name, args = ("collection", [col]) if col else ("home", [])
    window.history.replaceState(None, "", href(name, *args))
    return name, args


def show():
    """Open the page for the current address."""
    name, args = parse(window.location.hash)
    if offline.now() and not _works_offline(name) and not offline.probe():
        name, args = "offline", []  # the address stays, so the page opens by itself when the signal is back
    if name == "try":
        name, args = _try(args)
    if name not in PAGES:
        name, args = home_page(), []
    who = PAGES[name][0]
    if who == "guest" and state.me():
        name, args = "home", []
    elif who in ("user", "admin") and not state.me():
        _r["after"] = window.location.hash
        name, args = "auth", []
    elif who == "admin" and not state.is_admin():
        state.toast("That page is for admins only.", "error")
        name, args = "home", []
    window.document.title = PAGES[name][1] + " · " + APP_NAME
    window.UI_READY = False
    try:
        form = _form(name)
        page = form(args=args, mode=name) if name in STUDY else form(args=args)
    except anvil.server.AppOfflineError:  # the signal went away on the way here
        offline.lost()
        name = "offline"
        page = _form(name)(args=[])
        window.document.title = PAGES[name][1] + " · " + APP_NAME
    _r["page"] = name
    anvil.open_form(page)
    shell = getattr(page, "layout", None)
    if shell is not None and hasattr(shell, "refresh"):
        _r["shell"] = shell
        shell.refresh(name)  # Anvil reuses the layout between pages: tell it who is signed in and which page is open
    window.scrollTo(0, 0)
    window.UI_READY = True  # tests and screenshots wait for this


def go(name, *args):
    """Go to a page. Same address again = reload the page."""
    target = href(name, *args)
    if window.location.hash == target:
        show()
    else:
        window.location.hash = target


def replace(name, *args):
    """Change the address without opening anything (a page that switches its own view)."""
    window.history.replaceState(None, "", href(name, *args))


def after_sign_in():
    """Where to go once someone signs in: the page they were heading for, or home."""
    target = _r["after"]
    _r["after"] = ""
    if target and target != window.location.hash and not target.startswith("#auth"):
        window.location.hash = target
    else:
        go("home")


def remember_after(target):
    _r["after"] = target


def _signal(is_on):
    """The signal came back or went away: the header strip, and the page that had to wait for it."""
    page, wanted = _r["page"], parse(window.location.hash)[0]
    if page == "offline" or (is_on and page != wanted and wanted in PAGES and page not in ("home", "auth")):
        show()
    elif _r["shell"] is not None:
        _r["shell"].refresh(page)


def _on_hash(event):
    show()


def start():
    if not _r["listening"]:
        window.addEventListener("hashchange", anvil.js.report_exceptions(_on_hash))
        offline.listen(_signal)
        _r["listening"] = True
    show()
