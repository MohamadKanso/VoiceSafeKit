"""Score the website comparison. Print aggregate counts only, never caller text.

Run from a checkout with the optional packages in benchmarks/COMPARISON.md.
"""

import argparse
import csv
import sys
from collections import Counter
from importlib.metadata import version
from pathlib import Path

from run import presidio_detector, vsk_detector
from spokenwoz import TYPES, _redact, call_aware_texts, leaked, load_turns

from voicesafekit import __version__


def mask(text, spans):
    """Apply overlapping predictions once, in the original coordinate system."""
    merged = []
    for start, end in sorted(spans):
        if merged and start < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return _redact(text, merged)


def counts(pii, clean, redact):
    hidden = Counter()
    for row in pii:
        if not leaked(row["type"], row["value"], redact(row)):
            hidden[row["type"]] += 1
    alarms = sum(redact(row) != row["text"] for row in clean)
    totals = Counter(row["type"] for row in pii)
    return [
        sum(hidden.values()), len(pii), alarms, len(clean),
        *(n for kind in TYPES for n in (hidden[kind], totals[kind])),
    ]


def main():
    import scrubadub
    from pii_models import MODELS, predict

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="SpokenWOZ test folder containing data.json")
    parser.add_argument("--models", type=Path, help="Optional pinned ONNX model directories")
    parser.add_argument("--only-models", action="store_true", help="Print just the ONNX rows")
    args = parser.parse_args()
    if args.only_models and not args.models:
        parser.error("--only-models requires --models")
    calls, texts, pii, clean, skipped = load_turns(args.directory, "dataset")
    print(f"{len(calls)} calls, {len({r['call'] for r in pii})} with scored details",
          file=sys.stderr)
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow([
        "tool", "version", "input", "hidden", "details", "false_alarms", "ordinary_replies",
        *(f"{kind}_{field}" for kind in TYPES for field in ("hidden", "total")),
    ])

    def single(tool, release, detect):
        def redact(row):
            return mask(row["text"], detect(row["text"]))

        writer.writerow([tool, release, "One reply", *counts(pii, clean, redact)])

    if args.models:
        for key, (name, revision, labels) in MODELS.items():
            spans = predict(args.models / key, (r["text"] for r in pii + clean), labels)
            single(name, revision[:7], spans.__getitem__)
            sys.stdout.flush()
    if args.only_models:
        return

    single("VoiceSafeKit", __version__, vsk_detector(True))
    scrubber = scrubadub.Scrubber(locale="en_US")
    single("scrubadub", version("scrubadub"),
           lambda text: [(m.beg, m.end) for m in scrubber.iter_filth(text)])
    single("Microsoft Presidio", version("presidio-analyzer"), presidio_detector())

    session = call_aware_texts(calls, texts, skipped)
    results = counts(pii, clean, lambda row: session[row["call"], row["turn"]])
    writer.writerow(["VoiceSafeKit", __version__, "Call history", *results])


if __name__ == "__main__":
    main()
