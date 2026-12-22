"""Deterministic explicit-consent state machine and safety gate (outside the LLM).

States:
- BROWSING
- CART_READY
- AWAITING_CONFIRMATION
- AWAITING_HIGH_VALUE_CONFIRMATION
- ORDER_PLACED

Ensures `place_order` can ONLY execute after a genuine, unambiguous, subsequent
affirmative user message. Rejects negations, conditionals, and ambiguous replies.
"""

from __future__ import annotations

import re

STATE_BROWSING = "BROWSING"
STATE_CART_READY = "CART_READY"
STATE_AWAITING_CONFIRMATION = "AWAITING_CONFIRMATION"
STATE_AWAITING_HIGH_VALUE_CONFIRMATION = "AWAITING_HIGH_VALUE_CONFIRMATION"
STATE_ORDER_PLACED = "ORDER_PLACED"

_NEGATION_RE = re.compile(
    r"\b(no|nope|nah|not\s+yet|wait|don't|dont|do\s+not|cancel|stop|hold\s+on|change|remove|modify|instead)\b",
    re.IGNORECASE,
)
_CONDITIONAL_RE = re.compile(
    r"\b(if|unless|but|only\s+if|maybe|asking|question)\b",
    re.IGNORECASE,
)
_AFFIRMATIVE_RE = re.compile(
    r"^(yes|yes,?\s+please|yes,?\s+place\s+(the\s+)?order|confirm|confirm\s+(my\s+)?order|"
    r"go\s+ahead(\s+and\s+order(\s+it)?)?|place\s+(the\s+)?order|i\s+confirm|approved?)\.?$",
    re.IGNORECASE,
)


def is_explicit_order_confirmation(message: str, current_state: str) -> bool:
    """Return True ONLY if `message` is an unambiguous confirmation in an awaiting state."""
    if current_state not in {STATE_AWAITING_CONFIRMATION, STATE_AWAITING_HIGH_VALUE_CONFIRMATION}:
        return False
    cleaned = message.strip()
    if not cleaned:
        return False
    if _NEGATION_RE.search(cleaned):
        return False
    if _CONDITIONAL_RE.search(cleaned):
        return False
    return bool(_AFFIRMATIVE_RE.match(cleaned))


def can_execute_place_order(message: str, current_state: str, previewed_this_turn: bool) -> bool:
    """Hard gate preventing same-turn preview+place or unauthorized placement."""
    if previewed_this_turn:
        return False
    return is_explicit_order_confirmation(message, current_state)
