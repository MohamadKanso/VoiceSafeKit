"""Everyday one-sentence phrasings of PINs, codes, birth dates and names.

0.7.0 caught these only with fixed wording ("PIN is", "my name is"). Each case
here is a way people really say the detail, or a lookalike that must stay.
"""

import pytest

from voicesafekit.engine import analyze_transcript


def _caught(text: str, kind: str, value: str) -> None:
    result = analyze_transcript(text)
    kinds = {f.kind for f in result.findings}
    assert kind in kinds, f"{kind} not found in {text!r}: {kinds}"
    assert value not in result.safe_transcript, result.safe_transcript


def _not_flagged_as(text: str, kind: str) -> None:
    result = analyze_transcript(text)
    hits = [text[f.start : f.end] for f in result.findings if f.kind == kind]
    assert not hits, f"{kind} wrongly found in {text!r}: {hits}"


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("My PIN's 7392.", "7392"),
        ("I changed my PIN to 6029 last week.", "6029"),
        ("It keeps saying wrong PIN but I'm typing 4410.", "4410"),
        ("PIN, 8263.", "8263"),
        ("I'd like to reset my pin, the old one was 7741.", "7741"),
        ("it's 2468, that's my pin", "2468"),
        ("The four digit PIN I use is 9135.", "9135"),
        ("my pin's four four one zero", "four four one zero"),
    ],
)
def test_pin_in_everyday_wording(text: str, value: str) -> None:
    _caught(text, "pin", value)


@pytest.mark.parametrize(
    "text",
    [
        "Can you pin it to the top of the page?",
        "Pin this message, the meeting is at 1430.",
        "I've had the same PIN since 2015.",
        "My PIN is fine, I just need to send 2500 pounds.",
        "My PIN is fine, I just need to send £2500.",
    ],
)
def test_pin_lookalikes_stay(text: str) -> None:
    _not_flagged_as(text, "pin")


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("I got a text with 284 931.", "284 931"),
        ("The code is 552 017.", "552 017"),
        ("The security code on my phone says 40 91 37.", "40 91 37"),
        ("Okay, I've got the code, it's 905 113.", "905 113"),
        ("It's asking me to enter 827 640, is that right?", "827 640"),
        ("Your app gave me 61 05 72.", "61 05 72"),
        ("Code's 448 209.", "448 209"),
        ("the code is five five two zero one seven", "five five two zero one seven"),
        ("The one-time passcode says 771-209.", "771-209"),
    ],
)
def test_code_in_everyday_wording(text: str, value: str) -> None:
    _caught(text, "otp", value)


@pytest.mark.parametrize(
    "text",
    [
        "The area code is 0207.",
        "Error code 4004 keeps popping up.",
        "There's a 20 percent discount code on the website.",
        "Use the promo code SAVE20 for 1500 points.",
        "I got 250 000 points on the app.",
        "The dress code changed in 2019.",
    ],
)
def test_code_lookalikes_stay(text: str) -> None:
    _not_flagged_as(text, "otp")


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("Date of birth is the 14th of February, 1979.", "1979"),
        ("My birthday's the 2nd of August 1995.", "1995"),
        ("DOB, 11/09/1983.", "11/09/1983"),
        ("I'm born the 7th of December, 1990.", "1990"),
        ("I was born on March 3rd, 1987.", "1987"),
    ],
)
def test_birth_date_in_everyday_wording(text: str, value: str) -> None:
    _caught(text, "dob", value)


@pytest.mark.parametrize(
    "text",
    [
        "The delivery is booked for the 14th of March, 2027.",
        "My birthday party is on the 3rd of June.",
        "I was born in 1990.",
    ],
)
def test_birth_date_lookalikes_stay(text: str) -> None:
    _not_flagged_as(text, "dob")


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("Hi, it's Sarah Collins.", "Sarah Collins"),
        ("This is Fatima Hassan, I'm calling about a refund.", "Fatima Hassan"),
        ("Yeah hi, Mark Thompson here.", "Mark Thompson"),
        ("I'm Chen Wei, I called earlier.", "Chen Wei"),
        ("Speaking, this is Rosa Delgado.", "Rosa Delgado"),
        ("Can you put it under the name Liam Byrne?", "Liam Byrne"),
        ("The booking's under Anna Kowalski.", "Anna Kowalski"),
        ("It's for my husband, David Okonkwo.", "David Okonkwo"),
        ("um yeah it's Hannah Fischer", "Hannah Fischer"),
        ("Tom Whitfield speaking.", "Tom Whitfield"),
    ],
)
def test_name_in_everyday_wording(text: str, value: str) -> None:
    _caught(text, "person_name", value)


@pytest.mark.parametrize(
    "text",
    [
        "This is British Airways, how can I help?",
        "It's New York in the spring.",
        "I'm Not Sure about that.",
        "It's under Settings, then Privacy.",
        "It's Monday Morning already.",
        "This is Customer Services.",
        "I'm in London until Friday.",
    ],
)
def test_name_lookalikes_stay(text: str) -> None:
    _not_flagged_as(text, "person_name")
