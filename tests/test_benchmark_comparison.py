"""The public table and filters must agree with the scorer's aggregate output."""

import csv
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "benchmarks"))

from compare import counts, mask  # noqa: E402
from spokenwoz import TYPES  # noqa: E402


def test_overlap_does_not_swallow_unrelated_text():
    assert mask("1234567abcd", [(2, 7), (0, 5), (1, 4)]) == "[]abcd"


def test_counts_include_misses_and_keep_ordinary_replies_separate():
    pii = [
        {"type": "phonenumber", "value": "1234567", "text": "123"},
        {"type": "phonenumber", "value": "1234567", "text": "4567"},
    ]
    clean = [{"text": "yes"}, {"text": "thanks"}]
    result = counts(pii, clean, lambda r: "[]" if r["text"] in ("yes", "123") else r["text"])
    assert result[:6] == [1, 2, 1, 2, 1, 2]
    assert not any(result[6:])


class ComparisonPage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.totals = {}

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if tag == "option":
            self.totals[data["value"]] = int(data["data-total"])
        if tag == "table":
            self.ordinary = int(data["data-ordinary"])
        if tag == "tr" and "data-label" in data:
            self.rows.append((data, []))

    def handle_data(self, text):
        if self.rows and text.strip():
            self.rows[-1][1].append(text.strip())


def test_benchmark_page_matches_csv():
    docs = ROOT / "docs"
    page = ComparisonPage()
    page.feed((docs / "benchmarks.html").read_text())
    with (docs / "benchmarks.csv").open() as stream:
        results = {(r["tool"], r["input"]): r for r in csv.DictReader(stream)}
    assert len(results) == len(page.rows) == 6
    assert {tool for tool, mode in results if mode == "One reply"} == {
        "VoiceSafeKit", "Microsoft Presidio", "scrubadub", "Mozilla Smart PII", "Piiranha",
    }
    assert ("VoiceSafeKit", "Call history") in results
    assert set(page.totals) == {"hidden", *TYPES}
    for attrs, cells in page.rows:
        mode = "Call history" if attrs["class"] == "session" else "One reply"
        record = results.pop((cells[0], mode))
        assert cells[1] == record["version"]
        assert int(record["ordinary_replies"]) == page.ordinary
        assert attrs["data-alarms"] == record["false_alarms"]
        assert attrs["data-hidden"] == record["hidden"]
        hits = int(record["hidden"])
        total = int(record["details"])
        alarms = int(record["false_alarms"])
        assert hits == sum(int(record[f"{kind}_hidden"]) for kind in TYPES)
        assert total == page.totals["hidden"] == sum(page.totals[kind] for kind in TYPES)
        assert cells[2:4] == [f"{hits / total:.1%}", f"{hits:,} / {total:,}"]
        assert cells[5] == f"{alarms:,} / {page.ordinary:,}"
        assert abs(float(cells[4].rstrip("%")) - 100 * alarms / page.ordinary) < 0.005
        assert 0.01 <= 100 * alarms / page.ordinary <= 30  # Log axis limits
        for kind in TYPES:
            assert attrs[f"data-{kind}"] == record[f"{kind}_hidden"]
            assert 0 <= int(record[f"{kind}_hidden"]) <= page.totals[kind]
            assert page.totals[kind] == int(record[f"{kind}_total"])
