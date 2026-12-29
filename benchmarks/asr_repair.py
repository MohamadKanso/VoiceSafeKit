"""Score redaction after short card numbers and spoken email addresses pass through ASR.

    python benchmarks/asr_repair.py
    python benchmarks/asr_repair.py --source ../other-checkout --details
    python -I benchmarks/asr_repair.py --installed
    python benchmarks/asr_repair.py --transcribe raw.jsonl --weights ~/.cache/whisper/base.pt

Each test is a single transcript. A positive requires full coverage of the exact
recognised substring, including spaces and punctuation. Also report full coverage
under the intended data type. The paired result requires success in both channels.
Each control is a false alarm if either channel triggers a personal-data finding.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "asr-repair.jsonl"
CHANNELS = ("clean", "phone")
KINDS = {"card": {"payment_card", "payment_card_partial"}, "email": {"email"}}


def transcribe(out: Path, weights: Path, data: Path = DATA) -> None:
    """Optional offline rebuild. New transcripts need new labels before scoring."""
    import numpy as np
    import torch
    import whisper

    sys.path.insert(0, str(ROOT))
    from field_audio import pcm, render, rows

    if not weights.is_file():
        raise FileNotFoundError(weights)
    torch.set_num_threads(4)
    model = whisper.load_model(str(weights.resolve()), device="cpu")
    with tempfile.TemporaryDirectory() as tmp, out.open("x", encoding="utf-8") as dest:
        for i, row in enumerate(rows(data)):
            if row["channel"] != "clean":
                continue
            wav = Path(tmp) / f"{i}.wav"
            render(row["script"], row["voice"], wav)
            for channel in CHANNELS:
                audio = np.frombuffer(pcm(wav, channel), dtype="<i2").astype("float32") / 32768
                result = model.transcribe(
                    audio,
                    language="en",
                    fp16=False,
                    temperature=0,
                    condition_on_previous_text=False,
                )
                raw = {k: row[k] for k in ("id", "type", "voice", "script")}
                raw.update(channel=channel, text=result["text"].strip())
                print(json.dumps(raw, ensure_ascii=False), file=dest, flush=True)


def cases(data: Path):
    """Reject incomplete pairs and ambiguous or missing labels."""
    seen = {}
    for line in data.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        key, channel = row["id"], row["channel"]
        kind, text, target = row["type"], row["text"], row["target"]
        if channel not in CHANNELS or (key, channel) in seen or not text.strip():
            raise ValueError(f"Invalid, empty or duplicate channel for {key}")
        seen[key, channel] = (kind, row["voice"], row["script"])
        if kind is None and target is None:
            yield key, channel, kind, text, set()
        elif kind in KINDS and target and target.strip() and text.count(target) == 1:
            start = text.index(target)
            yield key, channel, kind, text, set(range(start, start + len(target)))
        else:
            raise ValueError(f"Invalid target for {key} in {channel}")
    if not seen:
        raise ValueError("No benchmark cases")
    for (key, _), source in seen.items():
        if any(seen.get((key, channel)) != source for channel in CHANNELS):
            raise ValueError(f"Missing or mismatched pair for {key}")


def score(data: Path, details: bool) -> None:
    from voicesafekit import __version__, analyze_transcript
    from voicesafekit.rules import INTENT_RULES

    intents = {r.kind for r in INTENT_RULES}
    counts = {key: Counter() for key in (*CHANNELS, "paired")}
    pairs = defaultdict(list)
    for key, channel, kind, text, target in cases(data):
        covered, typed = set(), set()
        for f in analyze_transcript(text).findings:
            if f.kind in intents:
                continue
            covered.update(range(f.start, f.end))
            if kind and f.kind in KINDS[kind]:
                typed.update(range(f.start, f.end))
        if kind:
            hit, exact = target <= covered, target <= typed
            row = Counter(positive=1, covered=int(hit), typed=int(exact))
            row[kind] = int(hit)
            row[kind + "_total"] = 1
            error = "" if exact else "wrong type" if hit else "miss or partial"
        else:
            row = Counter(controls=1, alarms=int(bool(covered)))
            error = "false alarm" if covered else ""
        if details and error:
            print(f"{key} {channel} {error} | {text}", file=sys.stderr)
        counts[channel].update(row)
        pairs[key].append(row)
    for a, b in pairs.values():
        # Each prompt appears once. Intersection for hits, union for alarms.
        joint = a & b
        joint["alarms"] = max(a["alarms"], b["alarms"])
        counts["paired"].update(joint)

    print(f"VoiceSafeKit {__version__}")
    print("| Audio | Cards | Emails | All covered | Correct type | False alarms |")
    print("|---|---:|---:|---:|---:|---:|")
    for name, c in counts.items():
        print(
            f"| {name} | {c['card']}/{c['card_total']} | {c['email']}/{c['email_total']} "
            f"| {c['covered']}/{c['positive']} | {c['typed']}/{c['positive']} "
            f"| {c['alarms']}/{c['controls']} |"
        )


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    versions = parser.add_mutually_exclusive_group()
    versions.add_argument("--source", type=Path, help="VoiceSafeKit checkout to score")
    versions.add_argument("--installed", action="store_true", help="Use installed package")
    versions.add_argument(
        "--transcribe", type=Path, help="Write fresh, unlabelled ASR to a new file"
    )
    parser.add_argument("--weights", type=Path, help="Local Whisper weights for --transcribe")
    parser.add_argument("--data", type=Path, default=DATA, help="Labelled JSONL to score")
    parser.add_argument("--details", action="store_true", help="Print misses to stderr")
    args = parser.parse_args()
    if args.transcribe:
        if not args.weights:
            parser.error("--transcribe requires --weights")
        transcribe(args.transcribe, args.weights, args.data)
        return
    if args.weights:
        parser.error("--weights is only used with --transcribe")
    if not args.installed:
        source = (args.source or ROOT.parent).resolve()
        if not (source / "voicesafekit" / "__init__.py").is_file():
            parser.error("Expected a checkout with voicesafekit/__init__.py")
        sys.path.insert(0, str(source))
    score(args.data, args.details)


if __name__ == "__main__":
    main()
