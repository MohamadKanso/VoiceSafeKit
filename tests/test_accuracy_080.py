"""Regression cases for identifying the right value in everyday call transcripts."""

import pytest

from voicesafekit import PrivacySession, analyze_transcript


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("Hi, my full name is Niamh O’Brien thanks.", "Niamh O’Brien"),
        ("My name is Thomas J. Lane and I'm calling for help.", "Thomas J. Lane"),
        ("The name on my booking is daria smirnova please.", "daria smirnova"),
        ("Her name's Inés Álvarez-Cruz.", "Inés Álvarez-Cruz"),
        ("I’m Saskia van den Broek.", "Saskia van den Broek"),
        ("you're speaking with Léa O'Rourke", "Léa O'Rourke"),
        ("This is sam hall calling to change a delivery.", "sam hall"),
        ("My first name is Trần.", "Trần"),
        ("My full name is J.P. Daniels.", "J.P. Daniels"),
        ("It'll be under Roy, Riya Roy.", "Roy, Riya Roy"),
        ("Uh, Ari Chen, that’s me.", "Ari Chen"),
        ("My wife’s name, Soraya Rahman.", "Soraya Rahman"),
        ("my name is lucas marin um can you hear me", "lucas marin"),
    ],
)
def test_name_boundaries(text: str, name: str) -> None:
    result = analyze_transcript(text)
    assert result.decision == "REDACT"
    assert result.safe_transcript == text.replace(name, "[name removed]")
    assert result.redaction_map == ((name, "[name removed]"),)


def test_separate_name_fields_round_trip() -> None:
    session = PrivacySession()
    source = "First name kali, surname o'brien."
    safe = session.protect(source)
    assert safe.text == "First name [NAME_1], surname [NAME_2]."
    assert session.restore(safe.text) == source


@pytest.mark.parametrize(
    ("text", "private"),
    [
        ("The DOB on my file is 09.05.1996.", "09.05.1996"),
        ("I was born in 1986, on the 11th of August.", "1986, on the 11th of August"),
        (
            "My birthday is April fourth two thousand and nine.",
            "April fourth two thousand and nine",
        ),
        ("DOB? Yes, it's May tenth nineteen ninety.", "May tenth nineteen ninety"),
        ("She’s a July baby, ninth of July 1985.", "ninth of July 1985"),
        ("14/08/1988, that's my birth date.", "14/08/1988"),
        (
            "DOB, third of the second, two thousand and six",
            "third of the second, two thousand and six",
        ),
    ],
)
def test_date_requires_a_birth_cue_and_masks_the_full_value(text: str, private: str) -> None:
    result = analyze_transcript(text)
    assert [finding.kind for finding in result.findings] == ["dob"]
    assert private in result.redaction_map[0][0]
    assert not any(c.isdigit() for c in result.safe_transcript)


@pytest.mark.parametrize(
    ("text", "kind", "value"),
    [
        ("My PIN? It’s nine two three one.", "pin", "nine two three one"),
        ("The 4-digit number I use at the ATM is 8910.", "pin", "8910"),
        ("The OTP? 601 778.", "otp", "601 778"),
        ("The code by SMS. It says 920453.", "otp", "920453"),
        ("Your text message says 7943.", "otp", "7943"),
        ("It's 0812, that's the code my bank sent.", "otp", "0812"),
        ("Just came through, 7 8 6 9 1 3.", "otp", "7 8 6 9 1 3"),
        ("The last four digits of my account are 8810.", "id_number", "8810"),
        ("My passport's 3 2 1 7 8 5 4 5 8.", "passport", "3 2 1 7 8 5 4 5 8"),
        ("You need my SSN? 1 2 3 5 6 7 8 0 9.", "ssn", "1 2 3 5 6 7 8 0 9"),
    ],
)
def test_explicit_cues_outweigh_number_shape(text: str, kind: str, value: str) -> None:
    result = analyze_transcript(text)
    assert [f.kind for f in result.findings] == [kind]
    assert result.redaction_map[0][0] == value
    assert result.decision == ("BLOCK" if kind in {"ssn", "passport"} else "REVIEW")


@pytest.mark.parametrize(
    "text",
    [
        "The file name is minutes.txt",
        "The hotel name is River View.",
        "The restaurant name is Pepper Tree.",
        "Its name is Grand Central.",
        "This name is incorrect.",
        "My name is spelled wrong.",
        "The surname is missing on my ticket.",
        "First name is required.",
        "I go by train.",
        "I'm just calling to check.",
        "My passport is being renewed in 2028.",
        "The birthday party is on April 2, 2027.",
        "We moved on 04/08/1997.",
        "The last four years were quiet.",
        "A text from my bank said 3400 pounds.",
        "His promo code is 345607.",
        "My app is showing 124500 steps.",
    ],
)
def test_ordinary_call_language_stays_intact(text: str) -> None:
    assert analyze_transcript(text).findings == ()


@pytest.mark.parametrize(
    ("text", "kind", "private"),
    [
        ("My card expires 03/30.", "expiry", "03/30"),
        ("My driver's license expires on 24 June 2032.", "expiry", "24 June 2032"),
        ("My passport expires in 2031.", "expiry", "2031"),
        ("My passport is expiring in 2028.", "expiry", "2028"),
        ("My ID expires on 2033-07-22.", "expiry", "2033-07-22"),
        ("The debit card expiry date is oh six thirty-one.", "expiry", "oh six thirty-one"),
        ("Card expires oh six slash thirty-one.", "expiry", "oh six slash thirty-one"),
        ("My card is valid until next April.", "expiry", "next April"),
        ("The card expires at the end of March 2029.", "expiry", "March 2029"),
        ("Dial extension forty-one.", "phone_extension", "forty-one"),
        ("My desk extension is 3 4.", "phone_extension", "3 4"),
        ("My extension is zero five.", "phone_extension", "zero five"),
        ("My surname is L-I-N.", "name_spelling", "L-I-N"),
        ("My last name is spelt S - H - A - H.", "name_spelling", "S - H - A - H"),
    ],
)
def test_secondary_details_keep_their_own_spans(text: str, kind: str, private: str) -> None:
    result = analyze_transcript(text)
    assert [(f.kind, text[f.start:f.end]) for f in result.findings] == [(kind, private)]


@pytest.mark.parametrize(
    ("text", "values"),
    [
        ("Dial 555-0182 ext. 72.", ["555-0182", "72"]),
        ("Try 020 7946 0111x005.", ["020 7946 0111", "005"]),
        ("Call 212-555-0178, extension twenty-three.", ["212-555-0178", "twenty-three"]),
        ("My passport number is 832516277, expires 06/2030.", ["832516277", "06/2030"]),
        ("My name is Leona Hall, H-A-L-L.", ["Leona Hall", "H-A-L-L"]),
        ("This is Paul Lin, L-I-N.", ["Paul Lin", "L-I-N"]),
        (
            "My card is 4242 4242 4242 4242 and the expiry's next April.",
            ["4242 4242 4242 4242", "next April"],
        ),
    ],
)
def test_primary_and_secondary_details_both_masked(text: str, values: list[str]) -> None:
    session = PrivacySession()
    safe = session.protect(text)
    assert [original for original, _ in safe.result.redaction_map] == values
    assert session.restore(safe.text) == text


@pytest.mark.parametrize(
    "text",
    [
        "That library card expires in 2030.",
        "The gift card expires 02/29.",
        "The ticket expires on 03/31/2027.",
        "The package ID expires in 2028.",
        "My ID expires in three weeks.",
        "I bought a card in January 2028.",
        "My extension is twenty-two minutes.",
        "My extension is 3 metres long.",
        "We requested a building extension 11 weeks ago.",
        "The order is 12345678 x 3.",
        "I downloaded a P-D-F.",
        "My name is on the A-B-C list.",
    ],
)
def test_secondary_details_need_personal_context(text: str) -> None:
    assert analyze_transcript(text).findings == ()
