"""Seven and eight digit phone numbers count when the words before them say phone."""

import pytest

from voicesafekit.engine import analyze_transcript


def kinds(text):
    return [(f.kind, text[f.start : f.end]) for f in analyze_transcript(text).findings]


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("My phone number is 2826-1107.", "2826-1107"),
        ("My phone number's 2826 1107.", "2826 1107"),
        ("Her mobile is 98261107, thanks.", "98261107"),
        ("The telephone number is 555-0142.", "555-0142"),
        ("Phone: 2826-1107", "2826-1107"),
        ("My number is 2826-1107.", "2826-1107"),
        ("You can call me on 2826 1107.", "2826 1107"),
        ("Text him at 555-0142 please.", "555-0142"),
        ("My phone number is 2026-1107.", "2026-1107"),
    ],
)
def test_short_number_after_a_phone_word_is_found(text, number):
    assert ("phone", number) in kinds(text)


@pytest.mark.parametrize(
    "text",
    [
        "My order number is 2826-1107.",
        "The ticket number is 28261107.",
        "My phone cost 1,250,000 rupees.",
        "My phone number is on the 2826-1107 form.",
        "The phone was released on 2026-11-07.",
        "Call me on 07/11/2026.",
        "Call me at 10 30 tomorrow.",
        "My mobile is 5 years old.",
    ],
)
def test_other_numbers_are_not_phones(text):
    assert not [k for k in kinds(text) if k[0] == "phone"]


def test_spoken_short_number_is_found():
    text = "my phone number is two eight two six one one oh seven"
    assert "phone" in [k for k, _ in kinds(text)]


def test_longer_numbers_are_found_once():
    found = kinds("My phone number is 07700 900123.")
    assert found == [("phone", "07700 900123")]
