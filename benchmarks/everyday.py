"""Everyday wording: one sentence at a time, with no call around it.

`data/everyday.jsonl` holds 138 caller sentences the way people say details on the phone
("My PIN's 7392", "Code's 448 209", "Hi, it's Sarah Collins"): 108 with a fake detail and
30 with none. It was written without looking at VoiceSafeKit's rules. The 0.7.1 rules were
tuned on a separate set of 115 sentences, then this set was scored once.

    python benchmarks/everyday.py [--presidio]

A detail leaks if it can still be read after redaction (the same rule as the Whisper sets:
any 4 digits in a row of a number, an email's name part with "@", a surname, a birth year).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
sys.path.insert(0, str(ROOT))

from human import _redact, leaked  # noqa: E402
from run import presidio_detector, vsk_detector  # noqa: E402

from voicesafekit import __version__  # noqa: E402

DATA = ROOT / "data" / "everyday.jsonl"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--presidio", action="store_true")
    parser.add_argument("--data", type=Path, default=DATA)
    args = parser.parse_args()

    rows = [json.loads(line) for line in args.data.read_text().splitlines() if line.strip()]
    pii = [r for r in rows if r["type"]]
    clean = [r for r in rows if not r["type"]]
    detectors = [(f"VoiceSafeKit {__version__}", vsk_detector(True))]
    if args.presidio:
        detectors.append(("Microsoft Presidio", presidio_detector()))

    print(f"Everyday wording: {len(pii)} sentences with a detail, {len(clean)} without.\n")
    print("| Detector | Details protected | False alarms on sentences with none |")
    print("|---|---:|---:|")
    by_type: dict[str, Counter[str]] = defaultdict(Counter)
    misses: dict[str, list[dict]] = {}
    for name, detect in detectors:
        missed = [
            r for r in pii if leaked(r["type"], r["value"], _redact(r["text"], detect(r["text"])))
        ]
        alarms = [r for r in clean if detect(r["text"])]
        for r in pii:
            by_type[r["type"]][name] += r not in missed
        misses[name] = missed
        kept = len(pii) - len(missed)
        print(
            f"| {name} | {kept / len(pii):.0%} ({kept}/{len(pii)}) "
            f"| {len(alarms) / len(clean):.0%} ({len(alarms)}/{len(clean)}) |"
        )

    totals = Counter(r["type"] for r in pii)
    print("\n| Type | " + " | ".join(n for n, _ in detectors) + " |")
    print("|---|" + "---:|" * len(detectors))
    for kind in sorted(totals):
        cells = " | ".join(f"{by_type[kind][n]}/{totals[kind]}" for n, _ in detectors)
        print(f"| {kind} | {cells} |")

    name = detectors[0][0]
    print(f"\n{name} missed:")
    for r in misses[name]:
        print(f"- `{r['id']}` ({r['type']}): {r['text']}")


if __name__ == "__main__":
    main()
