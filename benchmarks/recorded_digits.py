r"""Check default number masking on human digit recordings with known boundaries.

Clone the CC BY-SA 4.0 Free Spoken Digit Dataset by Zohar Jackson and contributors.

    git clone --depth 1 --branch v1.0.10 \
        https://github.com/Jakobovski/free-spoken-digit-dataset.git /tmp/fsdd
    python benchmarks/recorded_digits.py /tmp/fsdd/recordings
    python benchmarks/recorded_digits.py /tmp/fsdd/recordings --browser

For a previous release, run the same script with that environment's Python
and pass --installed. The --browser option runs the local demo code under
Node.js 18+ on the same cases. The corpus stays local. No WAVs are distributed.

This test isolates detection and audio masking by supplying known labels
and word times. Only the digits are speech. The cue is supplied as transcript
context. Each sequence uses seven recordings from one speaker, grouped as
two recognised tokens.
The same sequence is tested with both cues, with accurate and shortened
timestamps, in both silence and beep modes. Counts are paired.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import struct
import subprocess
import sys
import wave
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

# v1.0.10, commit d6938f9bf1545aa66d8489fc9f1385a7abd64282
CORPUS_SHA256 = "6b1a8e30f4df78a933fe25cf1ca0140c8c6f169c0a83649a15b70a5ae7407014"
RATE = 8000
CUES = ("my card number is", "my number is")
OFFSETS = {"exact": (0.0, 0.0), "clipped": (0.400, 0.300)}


def read_pcm(path: Path) -> bytes:
    with wave.open(str(path), "rb") as wav:
        if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, RATE):
            raise ValueError(f"Expected 8 kHz mono PCM16 in {path}")
        return wav.readframes(wav.getnframes())


def corpus(folder: Path) -> dict[str, dict[str, bytes]]:
    digest = hashlib.sha256()
    speakers = defaultdict(dict)
    for path in sorted(folder.glob("*.wav")):
        digest.update(path.name.encode() + b"\0" + path.read_bytes())
        _, speaker, _ = path.stem.split("_")
        speakers[speaker][path.name] = read_pcm(path)
    if digest.hexdigest() != CORPUS_SHA256:
        raise ValueError("Expected all 3,000 original FSDD v1.0.10 WAVs in the recordings folder")
    return speakers


def sequences(samples: dict[str, bytes]):
    # Three reproducible permutations. The first two use every take once each.
    names = []
    for cycle in range(3):
        def key(name: str, index: int = cycle) -> bytes:
            return hashlib.sha256(f"{index}/{name}".encode()).digest()

        names.extend(sorted(samples, key=key))
    for i in range(0, 1400, 7):
        group = names[i:i + 7]
        yield "".join(name[0] for name in group), [samples[name] for name in group]


def tone(hz: int, peak: float, frames: int) -> bytes:
    return b"".join(
        struct.pack("<h", round(peak * math.sin(2 * math.pi * hz * i / RATE)))
        for i in range(frames)
    )


def run_browser(recordings: dict[str, dict[str, bytes]]) -> bool:
    runner = Path(__file__).with_suffix(".mjs")
    config = json.dumps({"cues": CUES, "offsets": OFFSETS, "rate": RATE})
    with subprocess.Popen(
        ["node", str(runner), config], stdin=subprocess.PIPE, text=True, encoding="ascii"
    ) as process:
        assert process.stdin is not None
        with process.stdin as stream:
            for samples in recordings.values():
                for digits, pieces in sequences(samples):
                    split_frame = sum(map(len, pieces[:4])) // 2
                    pcm = base64.b64encode(b"".join(pieces)).decode("ascii")
                    print(json.dumps([digits, split_frame, pcm]), file=stream)
        return process.wait() == 0


def run(recordings: dict[str, dict[str, bytes]], tmp: Path) -> bool:
    from voicesafekit import __version__
    from voicesafekit.audio import Word, bleep_wav, redact_audio_spans

    print(f"VoiceSafeKit {__version__}, FSDD v1.0.10, {len(recordings)} speakers")
    src, out = tmp / "digits.wav", tmp / "masked.wav"
    # A second of non-sensitive audio on each side prevents file boundaries
    # from hiding a timing mistake. Preserve at least the outermost 250 ms.
    guard = tone(330, 4000, RATE)
    edge = len(guard) // 4
    # The default 1 kHz beep repeats every eight frames, starting at phase
    # zero at the first digit. Even the clipped case should have its fades
    # outside the target. Check every frame, including inter-digit silence.
    period = tone(1000, 32767 * 0.25, 8)
    scores = defaultdict(Counter)
    for samples in recordings.values():
        for digits, pieces in sequences(samples):
            target = b"".join(pieces)
            middle = 1 + sum(map(len, pieces[:4])) / (2 * RATE)
            end = 1 + len(target) / (2 * RATE)
            pcm = guard + target + guard
            with wave.open(str(src), "wb") as wav:
                wav.setparams((1, 2, RATE, 0, "NONE", "none"))
                wav.writeframes(pcm)
            reference = {
                "silence": bytes(len(target)),
                "beep": (period * (1 + len(target) // len(period)))[:len(target)],
            }
            for cue in CUES:
                context = [Word(w, i / 5, (i + 1) / 5) for i, w in enumerate(cue.split())]
                for condition, (late, early) in OFFSETS.items():
                    counts = scores[cue, condition]
                    counts["total"] += 1
                    redaction = redact_audio_spans([
                        *context, Word(digits[:4], 1 + late, middle),
                        Word(digits[4:], middle, end - early),
                    ])
                    if redaction.spans and not any(c.isdigit() for c in redaction.safe_transcript):
                        counts["text"] += 1
                    for mode, expected in reference.items():
                        applied = bleep_wav(src, out, redaction, mode=mode)
                        result = read_pcm(out)
                        if (len(result) != len(pcm) or result[:edge] != pcm[:edge]
                                or result[-edge:] != pcm[-edge:]):
                            raise ValueError(f"Duration or guard audio changed for {cue} / {mode}")
                        if (any(a <= 1 and b >= end for a, b in applied)
                                and result[len(guard):-len(guard)] == expected):
                            counts[mode] += 1
    passed = True
    for (cue, condition), score in scores.items():
        summary = "  ".join(f"{k} {score[k]}/{score['total']}" for k in ("text", "silence", "beep"))
        print(f"{cue:<18} {condition:<8} {summary}")
        passed &= all(score[k] == score["total"] for k in ("text", "silence", "beep"))
    return passed


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("recordings", type=Path)
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--installed", action="store_true", help="Test a pip-installed version")
    target.add_argument("--browser", action="store_true", help="Test demo code with Node.js")
    args = parser.parse_args()
    recordings = corpus(args.recordings)
    if args.browser:
        if not run_browser(recordings):
            raise SystemExit(1)
        return
    if not args.installed:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    with TemporaryDirectory() as tmp:
        if not run(recordings, Path(tmp)):
            raise SystemExit(1)


if __name__ == "__main__":
    main()
