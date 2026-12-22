import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.agent.safety import (  # noqa: E402
    STATE_AWAITING_CONFIRMATION,
    STATE_AWAITING_HIGH_VALUE_CONFIRMATION,
    STATE_BROWSING,
    is_explicit_order_confirmation,
)
from app.services.context import build_soft_context, get_meal_period  # noqa: E402

IST = ZoneInfo("Asia/Kolkata")


def test_multilingual_confirmation_safety():
    # Affirmative Hindi / Hinglish in awaiting state
    assert is_explicit_order_confirmation("Haan, order kar do", STATE_AWAITING_CONFIRMATION) is True
    assert is_explicit_order_confirmation("Haan, confirm karo.", STATE_AWAITING_CONFIRMATION) is True
    assert is_explicit_order_confirmation("Yes, place the order.", STATE_AWAITING_HIGH_VALUE_CONFIRMATION) is True

    # Never valid while browsing
    assert is_explicit_order_confirmation("Haan, order kar do", STATE_BROWSING) is False

    # Negations & conditionals rejected
    assert is_explicit_order_confirmation("Nahi", STATE_AWAITING_CONFIRMATION) is False
    assert is_explicit_order_confirmation("Abhi nahi", STATE_AWAITING_CONFIRMATION) is False
    assert is_explicit_order_confirmation("Haan, lekin quantity badal do", STATE_AWAITING_CONFIRMATION) is False
    assert (
        is_explicit_order_confirmation(
            "Agar 20 minute mein aaye tab order karo", STATE_AWAITING_CONFIRMATION
        )
        is False
    )


def test_meal_period_and_soft_context():
    assert get_meal_period(datetime(2026, 12, 22, 8, 30, tzinfo=IST)) == "breakfast"
    assert get_meal_period(datetime(2026, 12, 22, 13, 0, tzinfo=IST)) == "lunch"
    assert get_meal_period(datetime(2026, 12, 22, 17, 30, tzinfo=IST)) == "evening_snacks"
    assert get_meal_period(datetime(2026, 12, 22, 20, 30, tzinfo=IST)) == "dinner"
    assert get_meal_period(datetime(2026, 12, 22, 1, 0, tzinfo=IST)) == "late_night"

    ctx = build_soft_context("Hyderabad", language="hi-IN", now=datetime(2026, 12, 22, 13, 0, tzinfo=IST))
    assert ctx["timezone"] == "Asia/Kolkata"
    assert ctx["meal_period"] == "lunch"
    assert ctx["weather"] is None
