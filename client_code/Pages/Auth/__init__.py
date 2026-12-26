import re

from anvil import *
from anvil.js import window

from ._anvil_designer import AuthTemplate
from ... import auth, compare, legal, router, state

HEADINGS = {"login": ("Welcome back", "Sign in to continue where you left off.", "Sign in"),
            "signup": ("Create your account", "Your progress, streak and cards learned are saved to your profile.",
                       "Create account"),
            "reset": ("Reset your password", "We'll email you a link to choose a new one.", "Send reset link")}
DEMO_ANSWER = "The badges worn on uniforms that show a person's rank"
# The front page's rack: the real modules (number, title, cards) with a made-up learner's numbers (holding %, learned, due).
# It is labelled as an example on the page.
EXAMPLE = [
    (1, "Canadian Army at a Glance", 84, 68, 79, 6),
    (2, "Inflection Point 2025", 246, 0, 0, 0),
    (3, "Arctic Over-the-Horizon Radar", 52, 0, 0, 0),
    (4, "Our North, Strong and Free", 31, 12, 7, 2),
    (5, "NATO Multinational Brigade Latvia", 40, 0, 0, 0),
    (7, "Arbour Independent External Comprehensive Review", 91, 0, 0, 0),
    (8, "Fighting Spirit: The Profession of Arms in Canada", 38, 74, 38, 0),
    (9, "Operational and Tactical Planning in the CAF", 53, 0, 0, 0),
    (10, "DND/CAF Manual of Abbreviations", 107, 41, 66, 17),
    (11, "Canadian Army Capstone Operating Concept", 184, 0, 0, 0),
    (12, "Canada's Defence Industrial Strategy", 69, 0, 0, 0),
    (13, "CFJP 01: Canadian Military Doctrine", 23, 0, 0, 0),
    (14, "The Operational Planning Process handbook", 24, 0, 0, 0),
    (15, "Canadian Forces Intelligence Command", 29, 0, 0, 0),
    (16, "Ranks and appointments", 65, 93, 65, 0),
    (17, "Canadian Military Slang", 68, 60, 59, 0),
    (18, "IECR hub and External Monitor reports", 40, 0, 0, 0),
    (19, "Ombudsman 2025-26 Annual Report", 127, 0, 0, 0),
    (20, "DND/CAF 101: State of the Reconstitution", 80, 0, 0, 0),
    (21, "Commander Canadian Army Reading List 2025", 90, 0, 0, 0),
    (22, "CCA Reading List 2015: Canadian Perspectives on War", 343, 0, 0, 0),
    (23, "The Canadian Army in Afghanistan", 28, 0, 0, 0),
    (24, "Canadian Afghanistan book list", 39, 0, 0, 0),
    (25, "Line of Sight", 23, 0, 0, 0),
    (26, "Canadian Army Journal", 39, 0, 0, 0),
    (27, "Battle Rhythm podcast", 45, 0, 0, 0),
    (28, "CDA Institute publications", 20, 0, 0, 0),
    (29, "Canadian Global Affairs Institute", 15, 0, 0, 0),
    (30, "Canadian Defence Policy in Theory and Practice", 45, 0, 0, 0),
    (31, "Joining the CAF: recruiting and basic training", 53, 86, 53, 4),
    (32, "Military justice and the Code of Service Discipline", 67, 0, 0, 0),
    (33, "The Royal Canadian Navy", 52, 52, 38, 9),
    (34, "The Royal Canadian Air Force and NORAD", 67, 37, 41, 12),
    (35, "The Reserve Force and the Canadian Rangers", 52, 24, 21, 8),
    (36, "Indigenous peoples and the CAF", 43, 18, 15, 5),
    (37, "CAF operations today", 59, 0, 0, 0),
    (38, "Canada at war: key battles and missions", 59, 26, 24, 7),
]
EMAIL = re.compile(r"^\S+@\S+\.\S+$")


class Auth(AuthTemplate):
    """The front page (Persuade + a form): the hero with the civilian note, an example module rack (Components/Rack), a card
    to answer by typing, the review gaps and the module list; sign in (#auth), create an account
    (#auth/signup), reset the password (#auth/reset), Continue with Google, "Try it without signing in" (guest mode).
    Sign-up needs the Privacy & Terms tick box (the legal kit draws it)."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.dom_nodes["consent"].innerHTML = legal.consent_field()
        self._mode = args[0] if args and args[0] in ("signup", "reset") else "login"
        state.heading(self.heading, 2)
        state.set_control_attr(self.demo_box, "aria-label", "Your answer")
        self.rack.load([{"id": "m%d" % n, "number": n, "title": t, "card_count": cards, "hold": hold, "learned": learned, "due": due,
                         "new": cards - learned, "started": bool(learned)} for n, t, cards, hold, learned, due in EXAMPLE],
                       {"id": "m10", "why": "due"}, example=True)
        state.set_control_attr(self.name_box, "autocomplete", "name")
        state.set_control_attr(self.email_box, "autocomplete", "email")
        img = state.control(self.google_button).querySelector("img")
        if img:
            img.setAttribute("alt", "")  # decoration: the button says "Continue with Google"
        self._draw()

    def _draw(self, message=None, is_error=False):
        mode = self._mode
        heading, sub, action = HEADINGS[mode]
        self.heading.text, self.sub.text, self.submit_button.text = heading, sub, action
        self.mode_tabs.visible = mode != "reset"
        self.tab_login.classes["on"] = mode == "login"
        self.tab_signup.classes["on"] = mode == "signup"  # app-kit.js turns "on" into aria-pressed for .ui-seg buttons
        state.set_control_attr(self.password_box, "autocomplete", "new-password" if mode == "signup" else "current-password")
        self.name_field.visible = mode == "signup"
        self.password_field.visible = mode != "reset"
        self.pw_hint.visible = mode == "signup"
        self.forgot_row.visible = mode == "login"
        self.consent_box.visible = mode == "signup"
        self.back_row.visible = mode == "reset"
        self.guest_part.visible = mode != "reset"
        kept = state.kept_guest() is not None  # a guest on the way to an account: their progress comes along
        n = state.kept_count()
        self.kept_note.visible = kept and mode != "reset"
        self.kept_note.text = "Your guest progress%s will be added to the account you %s." % (
            (" (%s)" % state.plural(n, "card")) if n else "", "create" if mode == "signup" else "sign in to")
        self.guest_button.text = "Back to guest mode" if kept else "Try it without signing in"
        self.guest_note.visible = not kept
        self._say(message, is_error)

    def _say(self, message, is_error=True):
        self.message.visible = bool(message)
        self.message.text = message or ""
        self.message.role = "msg-error" if is_error else "msg-note"

    # ---- switching between Sign in / Create account / Reset
    def mode_click(self, event):
        event.preventDefault()
        self._mode = event.currentTarget.getAttribute("data-mode")
        router.replace("auth", "" if self._mode == "login" else self._mode)
        self._draw()
        (self.name_box if self._mode == "signup" else self.email_box).focus()

    @handle("show_button", "click")
    def show_button_click(self, **event_args):
        self.password_box.hide_text = not self.password_box.hide_text
        self.show_button.text = "Show" if self.password_box.hide_text else "Hide"

    # ---- submit (the button, or Enter in any box)
    @handle("name_box", "pressed_enter")
    def name_box_pressed_enter(self, **event_args):
        self.submit_button_click()

    @handle("email_box", "pressed_enter")
    def email_box_pressed_enter(self, **event_args):
        self.submit_button_click()

    @handle("password_box", "pressed_enter")
    def password_box_pressed_enter(self, **event_args):
        self.submit_button_click()

    @handle("submit_button", "click")
    def submit_button_click(self, **event_args):
        mode = self._mode
        name, email, password = (self.name_box.text or "").strip(), (self.email_box.text or "").strip(), self.password_box.text or ""
        problem = None
        if mode == "signup" and len(name) < 1:
            problem = "Please tell us your name."
        elif not EMAIL.match(email):
            problem = "Please enter a valid email address."
        elif mode == "signup" and len(password) < 8:
            problem = "Please choose a password of at least 8 characters."
        elif mode == "login" and not password:
            problem = "Please enter your password."
        if problem:
            self._say(problem)
            return
        if mode == "signup" and not legal.consent_ok(self.dom_nodes["consent"]):
            return  # the kit shows its own message next to the tick box
        self._say(None)
        self.submit_button.enabled = self.guest_button.enabled = False
        try:
            if mode == "login":
                r = auth.sign_in(email, password)
            elif mode == "signup":
                r = auth.sign_up(name, email, password)
            else:
                r = auth.reset(email)
        finally:
            self.submit_button.enabled = self.guest_button.enabled = True
        if not r["ok"]:
            self._say(r["error"])
        elif mode == "reset" or r.get("confirm"):
            self._mode = "login"
            router.replace("auth")
            self._draw(r["message"], False)
        else:
            state.toast(r.get("claimed") or ("Welcome to CAF Guide!" if mode == "signup" else "Welcome back!"), "ok")
            router.after_sign_in()

    @handle("google_button", "click")
    def google_button_click(self, **event_args):
        signup = self._mode == "signup"
        if signup and not legal.consent_ok(self.dom_nodes["consent"]):
            return
        self._say(None)
        r = auth.google((self.name_box.text or "").strip() if signup else "")
        if not r["ok"]:
            self._say(r["error"])
            return
        state.toast(r.get("claimed") or ("Welcome to CAF Guide!" if signup else "Welcome back!"), "ok")
        router.after_sign_in()

    @handle("demo_button", "click")
    @handle("demo_box", "pressed_enter")
    def demo_button_click(self, **event_args):
        typed = (self.demo_box.text or "").strip()
        r = compare.check(typed, DEMO_ANSWER)
        self.dom_nodes["demo_out"].innerHTML = '<p class="cg-a">%s</p><p>%s</p>' % (r["html"] if typed else compare.escape(DEMO_ANSWER), compare.escape(r["text"]))

    @handle("guest_button", "click")
    def guest_button_click(self, **event_args):
        self.guest_button.enabled = False
        try:
            auth.try_as_guest()
        finally:
            self.guest_button.enabled = True
        router.after_sign_in()

    @handle("", "show")
    def form_show(self, **event_args):
        if window.innerWidth > 860 or self._mode != "login":  # on a phone the form is below the heading: don't jump past it
            (self.name_box if self._mode == "signup" else self.email_box).focus()
