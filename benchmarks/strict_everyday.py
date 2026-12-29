"""Score complete masking of every annotated detail in everyday.jsonl.

    python benchmarks/strict_everyday.py
    python benchmarks/strict_everyday.py --source ../baseline073

The annotations are literal excerpts in speaking order. Every character in
every excerpt, including accents, punctuation and internal spaces, must be
covered by privacy findings. Extra coverage outside an excerpt is allowed.
Masking a number as a different type still counts toward privacy coverage.

A sentence with a correction, spelling, expiry, extension or repeated fragment
must hide all of them to pass. Controls fail if anything is redacted. These
are known development examples, scored one sentence at a time without context.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def cases():
    gold = json.loads((ROOT / "data/everyday-spans.json").read_text(encoding="utf-8"))
    data = (ROOT / "data/everyday.jsonl").read_text(encoding="utf-8")
    for line in data.splitlines():
        row = json.loads(line)
        key, text, kind = row["id"], row["text"], row["type"]
        parts = gold.pop(key)
        if not isinstance(parts, list) or bool(parts) != bool(kind):
            raise ValueError(f"{key} annotation disagrees with the original label")
        end = 0
        ranges = []
        for part in parts:
            if not part.strip():
                raise ValueError(f"{key} contains an empty excerpt")
            start = text.find(part, end)
            if start < 0:
                raise ValueError(f"{key} excerpt missing or out of order")
            end = start + len(part)
            ranges.append(range(start, end))
        yield key, text, kind, ranges
    if gold:
        raise ValueError(f"Unknown source rows in annotations: {sorted(gold)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT.parent, help="VoiceSafeKit checkout")
    source = parser.parse_args().source.resolve()
    if not (source / "voicesafekit/__init__.py").is_file():
        parser.error("The selected checkout must contain voicesafekit/__init__.py")
    sys.path.insert(0, str(source))
    from voicesafekit import __version__, analyze_transcript
    from voicesafekit.rules import INTENT_RULES

    intents = {rule.kind for rule in INTENT_RULES}
    totals: Counter[str] = Counter()
    passed: Counter[str] = Counter()
    controls = spans = hidden = 0
    alarms = []
    misses = []
    for key, text, kind, ranges in cases():
        covered = set()
        for finding in analyze_transcript(text).findings:
            if finding.kind not in intents:
                covered.update(range(finding.start, finding.end))
        if not ranges:
            controls += 1
            if covered:
                alarms.append(key)
            continue
        totals[kind] += 1
        spans += len(ranges)
        missing = [n for n, span in enumerate(ranges, 1) if not covered.issuperset(span)]
        hidden += len(ranges) - len(missing)
        if missing:
            misses.append(f"{key} ({kind}), unmasked or partial excerpts {missing}")
        else:
            passed[kind] += 1

    print(f"VoiceSafeKit {__version__}, strict everyday coverage")
    print(f"Fully masked sentences: {passed.total()}/{totals.total()} "
          f"({passed.total() / totals.total():.1%})")
    print(f"Fully masked excerpts: {hidden}/{spans}")
    print(f"False alarms: {len(alarms)}/{controls}", *alarms)
    for kind in sorted(totals):
        print(f"  {kind}: {passed[kind]}/{totals[kind]}")
    for miss in misses:
        print(miss)


if __name__ == "__main__":
    main()
