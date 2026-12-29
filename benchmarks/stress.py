"""Measure the core without speech recognition. Use --source for another checkout."""

from __future__ import annotations

import argparse
import json
import platform
import sys
from concurrent.futures import ThreadPoolExecutor
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent


def measure(name, operation, repeats):
    operation()
    samples = []
    for _ in range(repeats):
        start = perf_counter_ns()
        operation()
        samples.append((perf_counter_ns() - start) / 1e6)
    print(f"{name}: median {median(samples):.3f} ms ({repeats} runs)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=HERE.parent)
    parser.add_argument("--quick", action="store_true", help="Smaller inputs for a smoke test")
    args = parser.parse_args()
    if not (args.source / "voicesafekit/__init__.py").is_file():
        parser.error("--source must contain a voicesafekit package")
    sys.path.insert(0, str(args.source.resolve()))
    from voicesafekit import PrivacySession, __version__, analyze_transcript, normalize_spoken
    from voicesafekit.audio import Word, redact_audio_spans

    quick = args.quick
    runs = 2 if quick else 7
    print(f"VoiceSafeKit {__version__} / {platform.python_version()} / {platform.machine()}")
    texts = [
        json.loads(line)["text"]
        for filename in ("spokenpii.jsonl", "everyday.jsonl")
        for line in (HERE / "data" / filename).read_text(encoding="utf-8").splitlines()
    ]
    for text in texts:
        analyze_transcript(text)
    times = []
    for _ in range(runs):
        for text in texts:
            start = perf_counter_ns()
            analyze_transcript(text)
            times.append((perf_counter_ns() - start) / 1e6)
    times.sort()
    print(f"{len(times)} turns: median {median(times):.4f} ms / "
          f"p95 {times[ceil(len(times) * .95) - 1]:.4f} ms / mean {sum(times) / len(times):.4f} ms")

    n = 100 if quick else 1000
    words = [Word(f"u{i}@example.org", i, i + .3) for i in range(n)]

    def dense():
        result = redact_audio_spans(words, padding=0)
        assert len(result.spans) == n and "@" not in result.safe_transcript
        for i, span in enumerate(result.spans):
            assert (span.start, span.end) == (i, i + .3)

    measure(f"{n} timed emails", dense, runs)
    for value in ("1 2 3 " * (20 if quick else 300), "at " + "j dot " * (30 if quick else 600)):
        def unchanged(text=value):
            assert normalize_spoken(text).text == text

        measure(f"Normalize {len(value.split())} tokens starting {value[:5]!r}", unchanged, runs)

    def isolate(i):
        address = f"unique{i}@example.org"
        session = PrivacySession()
        protected = session.protect(address)
        assert protected.text == "[EMAIL_1]"
        stream = session.stream()
        chunks = [stream.feed(char) for char in protected.text]
        assert "".join(chunks) + stream.flush() == address
        session.agent_said("Can I have your phone number?")
        assert session.protect("5 6 1.").text == "[PHONE_1]."
        assert session.protect("9 1 6.").text == "[PHONE_2]."
        session.clear()
        assert not session.mapping and session.restore(protected.text) == protected.text

    count = 100 if quick else 10000
    # Mix sessions to catch shared state. This is a correctness check, not a speed test.
    with ThreadPoolExecutor(max_workers=8) as pool:
        for start in range(0, count, 100):
            list(pool.map(isolate, range(start, start + 100)))
    print(f"{count} sessions on 8 workers passed, with character-by-character restoration")


if __name__ == "__main__":
    main()
