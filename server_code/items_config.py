"""What THIS app sells one at a time (Items.py is the same in every app; this file is the app's own).

PRODUCTS = {code: {...}}:
    name         shown on the offer and on Stripe       price     USD, once
    description  one short line for the offer            per_ref   True: bought for one thing (a book, a job)
    days         lasts this many days (boosts)           kind      "unlock" (default) or "support" (unlocks nothing)
    capture      "manual" (held for review) / "automatic"; default manual from $10, automatic below
    guest        True: no account needed (supporter buttons in apps without sign-in)
Written by tools/payments_rollout.py; edit freely afterwards.
"""

APP_NAME = "CAF Guide"
PRODUCTS = {
    "thanks5": {"name": "Say thanks", "price": 5, "kind": "support",
                "description": "Helps keep CAF Guide free for everyone. Unlocks nothing."},
    "lunch15": {"name": "Buy us lunch", "price": 15, "kind": "support",
                "description": "Helps keep CAF Guide free for everyone. Unlocks nothing."},
}
# Optional supporter payments only: nothing in the app is locked (plan.json: never gate anything).
