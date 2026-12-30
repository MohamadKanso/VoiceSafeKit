"""A sensitive number may survive recognition even when 'card' does not."""

from itertools import product

import pytest

from voicesafekit import PrivacySession, analyze_transcript, redact_call
from voicesafekit.audio import Word, redact_audio_spans


@pytest.mark.parametrize(
    ("cue", "number"),
    [
        ("Okay, my number is", "9476 205"),
        ("My number's", "9476 205"),
        ("Her number was", "94, um, 76205"),
        ("My car number is", "9476 205"),
        ("My number is, um,", "9476 205"),
        ("Number is", "9476 205"),
        ("My number is", "9476 20"),
        ("My number is", "3215 986 1021 3114"),
        ("My number:", "94 uh 76205"),
        ("Your number is", "nine four, uh, seven six two oh five"),
    ],
)
def test_uncertain_personal_number_with_damaged_email(cue, number):
    text = f"{cue} {number}. My email is river9edexample.com. Thanks."
    result = analyze_transcript(text)
    assert [(f.kind, text[f.start:f.end]) for f in result.findings] == [
        ("private_fragment", number), ("email", "river9edexample.com")
    ]
    assert result.safe_transcript == f"{cue} [detail removed]. My email is [email removed]. Thanks."


def test_unknown_number_cannot_be_restored_even_if_credential_storage_is_enabled():
    for enabled in (False, True):
        session = PrivacySession(restore_credentials=enabled)
        for index in (1, 2):
            safe = session.protect("My number is 9476 205.")
            assert safe.text == f"My number is [DETAIL_{index}]."
            assert session.restore(safe.text) == safe.text
        assert not session.mapping
        assert not session._by_key


def test_call_export_does_not_treat_number_as_part_of_following_email():
    text = "My number is 9476 205. My email is river9edexample.com."
    (turn,) = redact_call([("Caller", text)])
    assert turn.text == "My number is [DETAIL_1]. My email is [EMAIL_1]."


@pytest.mark.parametrize(
    ("cue", "kind"),
    [
        ("My mobile is", "phone"),
        ("My phone number is", "phone"),
        ("Call me at", "phone"),
        ("My contact number is", "phone"),
        ("My card number is", "payment_card_partial"),
        ("The OTP is", "otp"),
    ],
)
def test_specific_cues_win(cue, kind):
    text = f"{cue} 9476 205."
    result = analyze_transcript(text)
    assert [(f.kind, text[f.start:f.end]) for f in result.findings] == [(kind, "9476 205")]


@pytest.mark.parametrize("digits", ["8  4632398199709", "29156027164430, uh, 0"])
def test_valid_card_substring_cannot_leave_a_digit_at_the_edge(digits):
    text = f"My number is {digits}."
    assert analyze_transcript(text).safe_transcript == "My number is [detail removed]."


def test_recognized_full_card_keeps_its_more_specific_kind():
    (f,) = analyze_transcript("My number is 4242 4242 4242 4242.").findings
    assert f.kind == "payment_card"


def test_spoken_mode_still_controls_full_verbal_sequences():
    text = "My number is nine four seven six two oh five. I'll call in 2 days."
    assert analyze_transcript(text, spoken=False).safe_transcript == text
    assert "nine" not in analyze_transcript(text).safe_transcript


def test_numeric_groups_survive_normalization_and_awkward_splits():
    for digits in ("9476205", "38952617"):
        for split, cue, sep in product(
            range(1, len(digits)), ("My number is", "My phone number is", "My car number is"),
            (" ", "-", ", ", ". ", " uh ", "  ", " — "),
        ):
            value = digits[:split] + sep + digits[split:]
            text = f"{cue} {value}. Thanks."
            for spoken in (True, False):
                result = analyze_transcript(text, spoken=spoken)
                assert [text[f.start:f.end] for f in result.findings] == [value], (text, spoken)


def test_audio_covers_both_groups_without_swallowing_the_next_sentence():
    words = [
        Word(word, i, i + 0.5)
        for i, word in enumerate("My number is 9476 205. My email is river9edexample.com.".split())
    ]
    spans = redact_audio_spans(words, padding=0).spans
    assert [(s.kind, s.start, s.end) for s in spans] == [
        ("private_fragment", 3, 4.5), ("email", 8, 8.5)
    ]


@pytest.mark.parametrize(
    "text",
    [
        "My invoice number is 9476 205.",
        "My order number is 9476 205.",
        "Your ticket number is 9476 205.",
        "Our reference number is 9476 205.",
        "The error number is 9476 205.",
        "I bought my phone in 2024.",
        "My number is 16 digits long.",
        "My number is 9476 205 points.",
        "My number is 9,476,205 dollars.",
        "My number is listed on form 9476 205.",
        "Call me on 04/11/2026.",
        "My number is 04/11/2026.",
        "My number is unchanged. The order is 9476 205.",
        "The car number is painted on the 9476 205 form.",
        "I lost my card. My invoice number is 9476 205.",
    ],
)
def test_numbers_without_a_personal_cue_and_ordinary_amounts_stay_visible(text):
    assert analyze_transcript(text).findings == ()


def test_later_valid_cue_after_repeated_missing_values():
    text = "my number is missing. " * 1000 + "My number is 9476 205."
    assert analyze_transcript(text).redaction_map == (("9476 205", "[detail removed]"),)


@pytest.mark.parametrize("cue", ["My mail is", "Her e male is", "My ammo is", "Your e mill is"])
def test_distorted_email_cue_needs_a_fused_address(cue):
    item = "cedar73gml.com"
    text = f"My number is 9476 205. {cue} {item}."
    result = analyze_transcript(text)
    assert result.safe_transcript == f"My number is [detail removed]. {cue} [email removed]."
    assert text[result.findings[-1].start:result.findings[-1].end] == item
    for control in ("on its way", "delayed", "example.org", "stored in 25 boxes"):
        assert not analyze_transcript(f"{cue} {control}.").findings


@pytest.mark.parametrize("text", [
    "My website is cedar73gml.com.",
    "My mail is hosted by cedar73gml.com.",
    "Visit cedar73gml.com.",
    "My model number is 3910 7852.",
    "My number is 3910 7852 points.",
])
def test_public_information_is_not_a_damaged_contact_detail(text):
    assert not analyze_transcript(text).findings
