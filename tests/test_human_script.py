import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmarks"))

from human import LINES, leaked, split_lines  # noqa: E402


def test_every_gold_value_matches_its_script_line() -> None:
    for kind, text, value in LINES:
        if kind in {"card", "phone", "pin", "otp", "passport", "ssn"}:
            assert re.sub(r"\D", "", text) == value, text
        elif kind:
            assert value in text.lower(), text


def test_split_lines_reads_digit_and_word_markers() -> None:
    said = split_lines(
        "Line one. My PIN is 4821. Line 2, call me on 07700 900123. "
        "Line twenty-three: hello. My landline is fine. line forty four. bye."
    )
    assert said == {
        1: "My PIN is 4821.",
        2: "call me on 07700 900123.",
        23: "hello. My landline is fine.",
        44: "bye.",
    }


def test_misspelled_surname_still_counts_as_a_leak() -> None:
    assert leaked("name", "okafor", "My name is Daniel Ockefor.")
    assert not leaked("name", "okafor", "My name is [X].")
