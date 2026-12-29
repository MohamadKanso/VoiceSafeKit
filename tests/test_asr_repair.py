"""Redact what survived ASR. Never guess missing digits or address characters."""

import json

import pytest

from voicesafekit import PrivacySession, analyze_transcript, redact_call
from voicesafekit.audio import Word, redact_audio_spans
from voicesafekit.cli import main

SAMPLE = (
    "Okay, my name is Cameron. I'm a card number is 6382 519. "
    "My email is falcon82gm.com. Thank you."
)


def test_transcript_has_three_separate_masks_and_no_dangling_characters():
    result = analyze_transcript(SAMPLE)
    assert [(f.kind, SAMPLE[f.start:f.end]) for f in result.findings] == [
        ("person_name", "Cameron"),
        ("payment_card_partial", "6382 519"),
        ("email", "falcon82gm.com"),
    ]
    assert result.safe_transcript == (
        "Okay, my name is [name removed]. I'm a card number is "
        "[partial card reference removed]. My email is [email removed]. Thank you."
    )
    assert result.decision == "REVIEW"


@pytest.mark.parametrize(
    ("text", "fragment"),
    [
        ("Card number is 714 2953. I can repeat it.", "714 2953"),
        ("The number on my card is 5 4 2 0, 8 3 7.", "5 4 2 0, 8 3 7"),
        ("My credit card number's 786-52-97.", "786-52-97"),
        ("Card no. is 7342 903 and I'll wait.", "7342 903"),
        ("💳 My debit card is 72O4 1I3.", "72O4 1I3"),
        ("My card number is four two uh eight three four.", "four two uh eight three four"),
        ("My card number is 873, double 1, weight 3.", "873, double 1, weight 3"),
        ("My card number is 7610, um, 321.", "7610, um, 321"),
        ("My card number is 872-B-9642.", "872-B-9642"),
        ("My card number is 7682 for 5 dollars.", "7682"),
        ("Card number: 741, 928, 300, 215, 71.", "741, 928, 300, 215, 71"),
        ("Last four digits on my card are 4 6 9 2.", "4 6 9 2"),
        ("The last 4 of the credit card at 3198.", "3198"),
    ],
)
def test_filter_covers_complete_original_card_span(text, fragment):
    result = analyze_transcript(text)
    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding.kind in ("payment_card", "payment_card_partial")
    assert text[finding.start:finding.end] == fragment
    assert result.safe_transcript == text.replace(fragment, finding.replacement)


@pytest.mark.parametrize(
    ("text", "fragment"),
    [
        ("My email is example229gm.com.", "example229gm.com"),
        ("My e-mail address is chris42gmal.net, thanks.", "chris42gmal.net"),
        ("My e mail is mira fox g mail dot com.", "mira fox g mail dot com"),
        ("Email me at Ash.Blue63 example.org please.", "Ash.Blue63 example.org"),
        ("My email address is ana_7outlookcom.", "ana_7outlookcom"),
        ("My email is alice r, hotmail dot com.", "alice r, hotmail dot com"),
        ("My email is Zoë Paige gmail dot com.", "Zoë Paige gmail dot com"),
        ("My email is rose dot me gmail dot com.", "rose dot me gmail dot com"),
        ("Email is e l i . z e n 3 8 outlook.com.", "e l i . z e n 3 8 outlook.com"),
        ("Email address: ellis @ work . co . uk", "ellis @ work . co . uk"),
        ("My email is sky @ demo.", "sky @ demo"),
        ("My email is dale at gmail.", "dale at gmail"),
        ("My email is faye@example.org.", "faye@example.org"),
        ("My email is jules nine nine at example dot org.", "jules nine nine at example dot org"),
    ],
)
def test_mask_whole_heard_email_including_suffix(text, fragment):
    result = analyze_transcript(text)
    assert [f.kind for f in result.findings] == ["email"]
    assert result.safe_transcript == text.replace(fragment, "[email removed]")


@pytest.mark.parametrize(
    "text",
    [
        "The office number on the sign is 6543 219.",
        "The gift card number is 7749.",
        "My card is valid until further notice.",
        "The library card number is 3894.",
        "My debit card is 1000 points short.",
        "The card number is 16 digits long.",
        "The card number is printed next to order 284199.",
        "My card number is missing. I paid 1289 dollars.",
        "My card was charged 50,000 pounds.",
        "My email is offline. Try gmail.com.",
        "My email is on gmail.com.",
        "The email failed because example.org is down.",
        "Look up the email settings for outlook.com.",
        "My email is hosted by example.com.",
        "My email is listed on example.com.",
        "My email is down. Is gmail.com offline?",
        "Email bounced on example.org.",
        "I received an email from example.com.",
        "Please visit lena87gm.com for the demo.",
        "I lost my card. The invoice number is 6382 519.",
        "My email is not working. My meeting is at noon.",
    ],
)
def test_nearby_websites_and_ordinary_numbers_are_left_alone(text):
    assert analyze_transcript(text).safe_transcript == text


def test_changing_credentials_does_not_convert_pin_to_card_fragment():
    session = PrivacySession()
    protected = session.protect("The PIN for my card is 7362.")
    assert "[PIN_" in protected.text
    assert not session.mapping


def test_card_fragment_does_not_claim_to_be_last_four():
    session = PrivacySession()
    text = "My card number is 7351 802."
    assert session.protect(text).text == "My card number is [CARD_FRAGMENT_1]."
    assert session.protect("My card ends in 1802.").text == "My [CARD_LAST4_1]."
    assert session.restore("[CARD_FRAGMENT_1]") == "7351 802"


def test_two_details_survive_call_export_as_masks(tmp_path, capsys):
    call = [("Agent", "Hello."), ("Caller", SAMPLE)]
    answer = list(redact_call(call))[-1]
    assert "[CARD_FRAGMENT_1]" in answer.text and "[EMAIL_1]" in answer.text
    path = tmp_path / "test.txt"
    path.write_text("\n".join(f"{role}: {text}" for role, text in call), encoding="utf-8")
    assert main(["call", str(path), "--jsonl"]) == 0
    stdout = capsys.readouterr().out
    assert json.loads(stdout.splitlines()[-1])["text"] == answer.text
    for value in ("Cameron", "6382", "519", "falcon82", "gm.com"):
        assert value not in stdout


def test_word_times_include_both_digit_groups_and_email_ending():
    words = [
        Word(word, i, i + .5) for i, word in enumerate([
            "My", "card", "number", "is", "6521", "738.", "My", "email", "is",
            "brook81gm", ".com.", "Bye.",
        ])
    ]
    result = redact_audio_spans(words, padding=0)
    assert [(s.kind, s.start, s.end) for s in result.spans] == [
        ("payment_card_partial", 4, 5.5), ("email", 9, 10.5)
    ]
    assert "brook" not in result.safe_transcript


def test_invalid_long_prefix_does_not_consume_later_valid_cue():
    text = "my email is " + ("spell " * 3000) + "my email is frost82gm.com."
    expected = text.replace("frost82gm.com", "[email removed]")
    assert analyze_transcript(text).safe_transcript == expected
