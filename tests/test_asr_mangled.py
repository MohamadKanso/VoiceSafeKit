"""Details that speech-to-text writes in the wrong shape (issue #9).

Whisper hears "four nine nine zero" and writes "$4,990", or drops a dash from a
date so it looks like a phone number.
"""

import pytest

from voicesafekit.engine import analyze_transcript


def _found(text: str, kind: str) -> list[str]:
    return [text[f.start : f.end] for f in analyze_transcript(text).findings if f.kind == kind]


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("My card pin is $4,990.", "$4,990"),
        ("My PIN is £7,392.", "£7,392"),
        ("my pin number is 4,990", "4,990"),
        ("The PIN was $4990, I think.", "$4990"),
        ("My PIN's $4,990.", "$4,990"),
        ("The pin code is $482,913.", "$482,913"),
    ],
)
def test_pin_written_as_money(text: str, value: str) -> None:
    assert _found(text, "pin") == [value]


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("My verification code is $482,913.", "$482,913"),
        ("The one-time code is £4,990.", "£4,990"),
    ],
)
def test_code_written_as_money(text: str, value: str) -> None:
    assert _found(text, "otp") == [value]


@pytest.mark.parametrize(
    "text",
    [
        "My PIN is fine, I just need to send $4,990.",
        "I forgot my PIN and the balance is $4,990.",
        "My PIN is $1,250,000.",
        "The access code is fine and rent is $1,200.",
        "The promo code is $1,500 off.",
    ],
)
def test_real_money_stays(text: str) -> None:
    assert _found(text, "pin") == []
    assert _found(text, "otp") == []


@pytest.mark.parametrize(
    "text",
    [
        "Add a meeting on 2026-1107 at the office.",
        "Add a meeting on 202611-07 at the office.",
        "The invoice is dated 1999-1231.",
    ],
)
def test_date_with_a_dropped_dash_is_not_a_phone(text: str) -> None:
    assert _found(text, "phone") == []


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("You can reach me on 2026-1107.", "2026-1107"),
        ("Call me on 2026-1107.", "2026-1107"),
        ("It's 2026-1399 if you need it.", "2026-1399"),
        ("It's 2826-1107 if you need it.", "2826-1107"),
    ],
)
def test_phone_shaped_like_a_date_is_still_a_phone(text: str, value: str) -> None:
    assert _found(text, "phone") == [value]
