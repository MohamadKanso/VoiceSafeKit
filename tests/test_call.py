"""Turn boundaries, read-backs, non-retention, command output and input errors."""

import io
import json
from dataclasses import asdict

import pytest

from voicesafekit import PrivacySession, redact_call
from voicesafekit.cli import main
from voicesafekit.spoken import normalize_spoken


def test_split_answer_readback_and_new_call():
    turns = [
        ("Assistant", "Can I have your phone number?"),
        ("user", "5 6 1."),
        ("Agent", "5 6 1, right?"),
        ("customer", "4 4 0 2."),
    ]
    assert [t.text for t in redact_call(turns)] == [
        turns[0][1], "[PHONE_1].", "[PHONE_1], right?", "[PHONE_2]."
    ]
    assert next(redact_call([turns[1]])).text == "[DETAIL_1]."
    assert list(redact_call(turns))[1].text == "[PHONE_1]."


def test_is_lazy_and_clears_session_when_closed(monkeypatch):
    session = PrivacySession()
    monkeypatch.setattr("voicesafekit.calls.PrivacySession", lambda **kwargs: session)

    def turns():
        yield "caller", "Email alex@example.org."
        raise AssertionError("iterator read ahead")

    stream = redact_call(turns())
    row = next(stream)
    assert session.mapping
    assert "alex" not in repr(row)
    assert set(asdict(row)) == {"speaker", "text", "decision", "kinds"}
    stream.close()
    assert not session.mapping


@pytest.mark.parametrize("value", ["Amélie-Rose O’Neill", "Zoë D'Angelo", "Anne-Marie García"])
def test_name_answer_and_agent_repeat(value):
    _, caller, agent = redact_call([
        ("agent", "Can I have your full name?"),
        ("caller", value),
        ("agent", f"Thanks, {value}."),
    ])
    assert caller.text == "[NAME_1]"
    assert agent.text == "Thanks, [NAME_1]."
    assert agent.decision == "REDACT"


def test_initial_inside_word_does_not_corrupt_next_question():
    turns = list(redact_call([
        ("agent", "Can you spell your name?"), ("caller", "C"),
        ("agent", "Can you tell me your PIN?"), ("caller", "2456"),
    ]))
    assert turns[2].text == "Can you tell me your PIN?"
    assert turns[3].text == "[PIN_1]"


@pytest.mark.parametrize("kind, value", [
    ("otp", "1 2 3 4 5 6"), ("otp", "The confirmation code was 245163."),
    ("pin", "3 1 4 2"), ("private_fragment", "1 8 2 4 9 1"),
])
def test_short_codes_never_become_restorable_numbers(kind, value):
    session = PrivacySession()
    protected = session.protect(value, expect=kind)
    assert [f.kind for f in protected.result.findings] == [kind]
    assert not any(c.isdigit() for c in protected.text.split("[")[0])
    assert not session.mapping and not session._by_key
    assert session.restore(protected.text) == protected.text


def test_readback_in_same_turn_as_new_question():
    turns = list(redact_call([
        ("agent", "Your verification code?"), ("caller", "123456"),
        ("agent", "Got 123456. Can you give me your name?"), ("caller", "Rita Perez"),
    ]))
    assert turns[2].text == "Got [OTP_2]. Can you give me your name?"
    assert turns[3].text == "[NAME_1]"


def test_unclear_question_before_digits_and_readback():
    _, answer, repeat = redact_call([
        ("agent", "Hello"), ("caller", "1 2 3"), ("agent", "1 2 3?"),
    ])
    assert answer.text == "[DETAIL_1]"
    assert repeat.text == "[DETAIL_2]?"


@pytest.mark.parametrize("message", [
    "We paid £420.", "10:20 works.", "A table for 2.", "The flight leaves on 2027-10-10.",
    "My order number is 412.", "I would rather not.", "Can you help me?",
])
def test_unrelated_answer(message):
    _, reply = redact_call([("agent", "Can I have your name?"), ("caller", message)])
    assert reply.text == message


def test_context_does_not_join_across_another_secret():
    session = PrivacySession()
    protected = session.protect("5 6 1, my PIN is 4821 and then 4 5 6", expect="phone")
    assert "4821" not in str(session.mapping)
    assert "4821" not in session.restore(protected.text)
    hits = protected.result.findings
    assert len(hits) == 3
    assert all(a.end <= b.start for a, b in zip(hits, hits[1:], strict=False))


def test_corrected_question_wins():
    _, answer = redact_call([
        ("agent", "Your ID number? Sorry, your full name?"), ("caller", "Rita Perez"),
    ])
    assert answer.text == "[NAME_1]"


def test_demo(capsys):
    assert main(["call", "--demo"]) == 0
    result = capsys.readouterr()
    assert "Caller: [OTP_1]." in result.out
    assert "Agent: [PHONE_1], okay." in result.out
    assert "alex" not in result.out
    assert "9 turns" in result.err


def test_block_and_summary_are_separate_from_jsonl(tmp_path, capsys):
    path = tmp_path / "transcript.txt"
    path.write_text("\ufeffAgent: Hello!\n\nCaller: My SSN is 123-45-6789.\n", encoding="utf-8")
    assert main(["call", str(path), "--jsonl", "--summary"]) == 1
    result = capsys.readouterr()
    assert "123-45" not in result.out + result.err
    assert "2 turns · 1 flagged · 1 blocked" in result.err
    assert [json.loads(row) for row in result.out.splitlines()][1] == {
        "speaker": "caller", "text": "[TURN_BLOCKED]", "decision": "BLOCK", "kinds": ["ssn"]
    }


@pytest.mark.parametrize("source", ["", "alex@example.org", "alex@example.org: hello", "caller: "])
def test_bad_input_never_echoes_the_line(source, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO(source))
    assert main(["call"]) == 2
    result = capsys.readouterr()
    assert not result.out and result.err and "alex" not in result.err


def test_invalid_file_encoding(tmp_path, capsys):
    path = tmp_path / "bad.txt"
    path.write_bytes(b"Caller: secret\xff")
    assert main(["call", str(path)]) == 2
    result = capsys.readouterr()
    assert not result.out and "UTF-8" in result.err and "secret" not in result.err


@pytest.mark.parametrize("turn", [None, ("caller",), ("caller", 4), ("speaker", "x"), ("user", "")])
def test_invalid_python_turn(turn):
    with pytest.raises(ValueError, match="Turn 1"):
        list(redact_call([turn]))


def test_normalization_boundaries_and_long_false_starts():
    assert normalize_spoken("March firstK").text == "March 1stK"
    assert normalize_spoken("SSNİ12.345").text == "SSNİ12345"
    prefix = "at " + "j dot " * 4000
    value = normalize_spoken(prefix + "home, alex dot b at example dot org")
    assert value.text == prefix + "home, alex.b@example.org"
    start, end = value.to_original(len(prefix) + 6, len(value.text))
    assert value.original[start:end] == "alex dot b at example dot org"
