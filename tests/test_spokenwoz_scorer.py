import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmarks"))

from spokenwoz import _redact, leaked  # noqa: E402

PHONE = "5527091019"


def test_a_chunk_of_a_number_is_a_leak() -> None:
    assert leaked("phonenumber", PHONE, "okay , it's . 5 , 5 . 2 7 0 9 .")
    assert leaked("phonenumber", PHONE, "and then followed by 1019.")
    assert leaked("phonenumber", PHONE, "five five two seven")


def test_unrelated_digits_are_not_a_leak() -> None:
    assert not leaked("phonenumber", PHONE, "a table for 3 at 8 pm .")
    assert not leaked("phonenumber", PHONE, "")


def test_spelled_out_details_are_leaks() -> None:
    assert leaked("name", "hugh grover", "h u g h .")
    assert leaked("name", "hugh grover", "sure , my name is hugh global .")
    assert leaked("email", "hjoneswvge@outlook.com", "um yeah , my email address is . h j o n e .")
    assert leaked("platenumber", "xw54nvh", "4 , n v h .")


def test_redaction_placeholder_cannot_rebuild_a_spelled_run() -> None:
    text = "it's r c 3 7 ."
    spans = [(5, 6), (7, 8), (9, 10), (11, 12)]
    assert not leaked("platenumber", "rc37iyw", _redact(text, spans))


def test_ordinary_words_are_not_name_leaks() -> None:
    assert not leaked("name", "karen davis", "i need a taxi to the station please .")


def test_two_sided_asr_never_uses_a_reference_prompt(tmp_path):
    import json

    import pytest
    from spokenwoz import call_aware_texts, load_turns

    data = {"one": {"goal": {}, "log": [
        {"tag": "system", "text": "May I have your ID number?"},
        {"tag": "user", "text": "825"},
        {"tag": "system", "text": "Okay."},
    ]}}
    (tmp_path / "data.json").write_text(json.dumps(data))
    path = tmp_path / "both.jsonl"
    rows = [json.dumps({"call": "one", "turn": i, "asr": value})
            for i, value in enumerate(["How many tickets?", "825", "Okay."])]
    path.write_text("\n".join(rows[:2]))
    with pytest.raises(ValueError, match="Incomplete"):
        load_turns(tmp_path, "both")
    path.write_text("\n".join(rows))
    calls, texts, _, _, skipped = load_turns(tmp_path, "both")
    assert not skipped
    assert calls["one"]["log"][0]["text"] == "How many tickets?"
    assert call_aware_texts(calls, texts, skipped)["one", 1] == "825"
