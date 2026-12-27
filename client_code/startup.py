"""The app starts here (anvil.yaml: startup module). Who is signed in (Anvil's loading spinner shows meanwhile), the
Privacy & Terms kit, then the page for the address in the browser bar.

get_me needs a signed-in user (require_user), so it is only called when there is one. A tab that was trying the app
as a guest before a reload resumes its guest session (start_guest resumes it while the browser session lasts)."""
import anvil.server
import anvil.users

from . import legal, offline, router, state
from . import session_guard

session_guard.start()  # an expired server session reloads quietly instead of "Session expired, refresh now"

LEGAL_THEME = {"accent": "#1a7f37", "accentDark": "#39D353"}  # colours for the Privacy & Terms page (match --c-brand in app.css)

legal.setup(LEGAL_THEME)
offline.watch()
try:
    signed_in = bool(anvil.users.get_user())
    if signed_in:
        state.set_me(anvil.server.call("get_me", state.today()))
except anvil.server.AppOfflineError:  # no signal: open as the member who used this device last (#offline)
    signed_in = None
    offline.open_saved()
if signed_in:
    offline.start(state.me())
    legal.refresh_soon()
elif signed_in is None:
    offline.lost()
elif state.guest_tab():
    try:
        state.set_me(anvil.server.call("start_guest", state.today()))
    except Exception:
        state.set_me(None)
from . import lifetime  # one-time unlock: free until the App Secret stripe_secret_key is set
if not offline.now():
    lifetime.handle_return()
router.start()
offline.flush_soon()  # answers from the last visit that are still on this device
