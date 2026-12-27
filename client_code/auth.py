"""Sign in, create an account, reset a password, Continue with Google, try it as a guest, sign out.

Each returns {"ok": True, "message"?} or {"ok": False, "error": "..."} for the expected problems (wrong password,
account exists ...), so the Auth page can show them next to the form. On success the signed-in learner is stored in
state and the Privacy & Terms kit is told.
"""
import anvil.server
import anvil.users

from . import legal, offline, state

AUTH_ERRORS = [
    (anvil.users.UserExists, "An account with that email already exists. Try signing in."),
    (anvil.users.EmailNotConfirmed, "Please confirm your email first. Check your inbox for the link."),
    (anvil.users.AccountIsNotEnabled, "This account is disabled. Contact the app owner."),
    (anvil.users.TooManyPasswordFailures, "Too many wrong attempts. Wait a while, or reset your password."),
    (anvil.users.PasswordNotAcceptable, None),  # Anvil's own message says what's wrong
    (anvil.users.AuthenticationFailed, "That email and password don't match."),
]

# What signing in or up can raise for ordinary reasons (some aren't AuthenticationFailed subclasses everywhere).
EXPECTED = tuple(cls for cls, _ in AUTH_ERRORS)


def _problem(e):
    for cls, msg in AUTH_ERRORS:
        if isinstance(e, cls):
            return {"ok": False, "error": msg or str(e) or "Please choose a stronger password."}
    return {"ok": False, "error": str(e)}


def _end_guest():
    if state.is_guest():
        try:
            anvil.server.call("end_guest")  # guest progress is discarded
        except Exception:
            pass
        state.set_me(None)


def leave_guest_keep():
    """Leave guest mode for the sign-in page WITHOUT discarding the progress: the server session keeps it, and
    claim_guest moves it into the account signed in to or created next. (Exit guest mode = sign_out still discards.)
    A copy goes into this tab's storage in case the server session doesn't survive signing in."""
    if not state.is_guest():
        return
    try:
        data = anvil.server.call_s("guest_export")
    except Exception:
        data = None
    state.keep_guest(data if isinstance(data, dict) else {})
    state.set_me(None)  # no end_guest: the data stays in the server session
    legal.signed_out()


def _claim():
    """Guest progress kept by leave_guest_keep joins this account. The direct call (not state.learn): the client
    no longer counts as a guest, and claim_guest needs the signed-in user."""
    kept = state.kept_guest()
    if kept is None:
        return None
    try:
        res = anvil.server.call("claim_guest", state.today(), kept or None)
    except Exception as e:
        # Keep this tab's copy so signing in again retries (claim_guest adds nothing twice).
        print("claim_guest failed: %r" % (e,))
        return {"error": "Your guest progress could not be moved to your account yet. Sign out and back in "
                         "in this tab to try again."}
    state.keep_guest(None)
    return res if isinstance(res, dict) else None


def claim_message(claimed):
    """'Your 23 cards and today's streak are now saved to your account.' (None when nothing came across.)"""
    if not claimed or not (claimed.get("cards") or claimed.get("sessions")):
        return None
    n, streak = claimed.get("cards") or 0, claimed.get("streak") or 0
    what = ("Your card" if n == 1 else "Your %d cards" % n) if n else "Your guest sessions"
    if streak == 1:
        what += " and today's streak"
    elif streak > 1:
        what += " and your %d-day streak" % streak
    return what + (" is" if (n == 1 and not streak) else " are") + " now saved to your account."


def _signed_in():
    """After sign-in or sign-up: guest progress from this tab joins the account (claim_guest), then the learner,
    with the name typed at sign-up if the account still has the made-up one (as the old app did)."""
    claimed = _claim()
    _end_guest()
    me = anvil.server.call("get_me", state.today())
    name = state.pending_name()
    if name and me.get("default_name"):
        me = anvil.server.call("update_profile", display_name=name)["me"]
    state.pending_name(clear=True)
    state.set_me(me)
    offline.start(me)
    offline.flush_soon()
    legal.refresh_soon()  # records the sign-up tick box, or reminds people to review new terms
    return {"ok": True, "claimed": (claimed or {}).get("error") or claim_message(claimed)}


def sign_in(email, password):
    try:
        anvil.users.login_with_email(email.strip(), password, remember=True)
    except EXPECTED as e:
        return _problem(e)
    return _signed_in()


def sign_up(name, email, password):
    state.pending_name(name.strip())
    try:
        anvil.users.signup_with_email(email.strip(), password, remember=True)
    except EXPECTED as e:
        state.pending_name(clear=True)
        return _problem(e)
    if anvil.users.get_user() is None:
        # "Require email confirmation" is on: the name waits for the first sign-in.
        return {"ok": True, "message": "Account created. Check your email for a confirmation link, then sign in.",
                "confirm": True}
    return _signed_in()


def reset(email):
    try:
        anvil.users.send_password_reset_email(email.strip())
    except anvil.users.AuthenticationFailed:
        pass  # same answer either way, so nobody can find out which emails have accounts
    return {"ok": True, "message": "If that email has an account, a reset link is on its way."}


def _google_step_done():
    """After login_with_google() gave None: did the person finish the Google window (they just have no account yet)?"""
    try:
        import anvil.google.auth
        return bool(anvil.google.auth.get_user_email())
    except Exception:
        return True  # can't tell: go on to sign-up, which asks Google again if needed


def google(name=""):
    """Sign in with Google, or create the account on the first visit (login_with_google gives None then). Guest progress
    joins the account as with a password (_signed_in); a name typed on the sign-up form is used for a new account."""
    state.pending_name(clear=True)
    try:
        if anvil.users.login_with_google(remember=True) is None:
            if not _google_step_done() or anvil.users.signup_with_google(remember=True) is None:
                return {"ok": False, "error": "Google sign-in was cancelled."}
            if name:
                state.pending_name(name)
    except EXPECTED as e:
        return _problem(e)
    return _signed_in()


def try_as_guest():
    """Try the app without an account: progress is kept for this browser session only. Progress kept on the way
    to the sign-in page comes back (start_guest resumes the session's data)."""
    state.keep_guest(None)
    state.set_me(anvil.server.call("start_guest", state.today()))
    return {"ok": True}


def sign_out():
    """Sign out, or leave guest mode (guest progress is discarded). Signing out clears what this device kept, after sending
    the answers that still wait. False = the learner chose to stay."""
    if state.is_guest():
        _end_guest()
        state.keep_guest(None)
    else:
        if not offline.sign_out():
            return False
        try:
            anvil.users.logout()
        except anvil.server.AppOfflineError:
            offline.lost()
        state.set_me(None)
    legal.signed_out()
    return True
