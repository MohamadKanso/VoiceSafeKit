"""Made-up short answers and controls, independent of the recording fixtures."""

import wave

import pytest

from voicesafekit import PrivacySession, analyze_transcript
from voicesafekit.audio import Word, bleep_file, bleep_wav, redact_audio_spans
from voicesafekit.context import asked_for


@pytest.mark.parametrize(("text", "piece"), [
    ("yeah, it's 7 . 5 . 2 .", "7 . 5 . 2"),
    ("3 double 6", "3 double 6"),
    ("and then, um, 37, 94.", "37, 94"),
    ("Yes, and then n a d i a.", "n a d i a"),
    ("The last digits should be 0 2 2.", "0 2 2"),
    ("It should be 6049.", "6049"),
    ("My ID number is 721.", "721"),
    ("My mobile number is 307.", "307"),
    ("Okay, it's 74625.", "74625"),
    ("Sure. One seven eight.", "One seven eight"),
    ("A 9 Z", "A 9 Z"),
    ("oh, five, six", "oh, five, six"),
])
def test_short_replies_mask_exact_source_span(text, piece):
    result = analyze_transcript(text)
    assert result.safe_transcript == text.replace(piece, "[detail removed]")
    assert result.findings[0].kind == "private_fragment"
    assert result.decision == "REDACT"
    session = PrivacySession(restore_credentials=True, call_aware=False)
    masked = session.protect(text)
    assert masked.text == text.replace(piece, "[DETAIL_1]")
    assert session.restore(masked.text) == masked.text


@pytest.mark.parametrize("text", [
    "The ticket number is 4 5 6", "The time is 9 1 5", "7 pm", "3 4 5 tickets",
    "12,000", "2028", "3.2.1", "1/2/2025", "two days", "five minutes later",
    "I paid 765 euros", "I have 3 guests at 7 pm", "7 a m", "Version 2.5.1",
    "I need a different room", "Hi, I am running late.", "Hey, I am feeling sick.",
    "the order number is 1 2 3", "How many?", "Oh, I see.",
])
def test_ordinary_reply_is_not_a_secret(text):
    assert analyze_transcript(text).safe_transcript == text


@pytest.mark.parametrize(("text", "name"), [
    ("Hello, this is marta fischer.", "marta fischer"),
    ("My name is . um, Salma Idris.", "Salma Idris"),
    ("my surname is .  ruiz .", "ruiz"),
])
def test_interrupted_intro(text, name):
    assert analyze_transcript(text).safe_transcript == " ".join(
        text.replace(name, "[name removed]").split()
    )


def test_context_takes_priority_over_fragment_inference():
    assert analyze_transcript("7 0 6", spoken=False).safe_transcript == "7 0 6"
    session = PrivacySession()
    session.agent_said("To finish, your ID number.")
    assert session.protect("Okay, 74, 98, 52, 60.").text == "Okay, [ID_1]."
    session.agent_said("Your booking is successful.")
    assert session.protect("Can I have a taxi for 4?").text == "Can I have a taxi for 4?"
    assert asked_for("We don't need your ID.") is None
    assert asked_for("Do you have a name for a restaurant?") is None


def test_recovery_after_half_a_question():
    session = PrivacySession()
    session.agent_said("Could I get your ...")
    assert session.protect("sorry, 03174").text == "sorry, [DETAIL_1]"
    session.agent_said("Go ahead.")
    assert session.protect("67239").text == "[DETAIL_2]"
    assert not session.mapping


def make_clip(path):
    with wave.open(str(path), "wb") as wav:
        wav.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        wav.writeframes(b"\x11\x33" * 16000)


def test_private_reply_covers_missing_edges_and_checks_duration(tmp_path):
    original, target = tmp_path / "answer.wav", tmp_path / "out.wav"
    make_clip(original)
    words = [Word("73", 0.7, 1.2)]
    precise = redact_audio_spans(words, expect="phone", padding=0)
    assert (precise.spans[0].start, precise.spans[0].end) == (0.7, 1.2)
    result = bleep_file(original, target, words=words, expect="phone",
                        private_reply=True, mode="silence")
    assert result.safe_transcript == "[private reply removed]"
    assert "73" not in str(result.to_dict())
    with wave.open(str(target), "rb") as wav:
        assert wav.readframes(16000) == bytes(32000)
    mismatch = redact_audio_spans(words, expect="phone", reply_duration=1)
    with pytest.raises(ValueError, match="does not match"):
        bleep_wav(original, target, mismatch)


def test_no_recognition_does_not_export_an_unmasked_file(tmp_path):
    original, target = tmp_path / "answer.wav", tmp_path / "out.wav"
    make_clip(original)
    with pytest.raises(ValueError, match="Withhold"):
        bleep_file(original, target, words=[], expect="phone", private_reply=True)
    assert not target.exists()
    with pytest.raises(ValueError, match="expected field"):
        redact_audio_spans([], reply_duration=2)


def test_spelling_after_a_masked_name_is_also_private():
    text = "My name is Nadia. Spelled n a d i a."
    assert analyze_transcript(text).safe_transcript == (
        "My name is [name removed]. Spelled [spelling removed]."
    )


def test_emergency_still_triggers_safety_signal():
    result = analyze_transcript("Hi, this is an emergency.")
    assert [f.kind for f in result.findings] == ["emergency"]
