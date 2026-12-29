"""Paired synthetic speech benchmark. See RESULTS-field-audio.md.

    python benchmarks/field_audio.py score
    python benchmarks/field_audio.py score --mode prompted
    python benchmarks/field_audio.py score --installed  # use the installed package
    python benchmarks/field_audio.py transcribe --weights ~/.cache/whisper/base.pt --out raw.jsonl

Scoring the frozen transcripts needs only Python and VoiceSafeKit. Re-transcription
needs macOS say, FFmpeg, openai-whisper and an existing local model file. Temporary
audio stays on-device. Inspect new recognition results and label spans before scoring.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import wave
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROMPTS = HERE / "data" / "field-audio-prompts.jsonl"
TRANSCRIPTS = HERE / "data" / "field-audio-asr.jsonl"
CHANNELS = ("clean", "phone")

# Additional diagnostic only. An idealised form knows which field it asks about.
# Use synthetic agent turns for these fake examples. A control follows *every*
# agent question in turn to expose false alarms on unexpected replies.
QUESTIONS = {
    "name": "Could I have your full name, please?",
    "dob": "Can you confirm your date of birth?",
    "pin": "Please enter your PIN on the keypad.",
    "otp": "Please enter your verification code.",
    "phone": "What is the best phone number to reach you on?",
    "email": "What email address should I use?",
    "card": "Please enter your card number.",
}


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def render(script: str, voice: str, wav: Path) -> None:
    subprocess.run(
        ["say", "-v", voice, "-o", str(wav), "--data-format=LEI16@16000", script],
        check=True,
    )
    with wave.open(str(wav)) as clip:
        if (clip.getframerate(), clip.getnchannels(), clip.getsampwidth()) != (16000, 1, 2):
            raise ValueError("Expected mono 16-bit PCM at 16 kHz")
        if clip.getnframes() < 5000:
            raise ValueError(f"Missing or truncated audio for {voice}")


def pcm(wav: Path, channel: str) -> bytes:
    if channel == "clean":
        with wave.open(str(wav)) as clip:
            return clip.readframes(clip.getnframes())
    # Use precisely the same utterance, passed through a narrow-band phone simulation.
    ffmpeg = ["ffmpeg", "-nostdin", "-v", "error"]
    encoded = subprocess.run(
        [
            *ffmpeg,
            "-i",
            str(wav),
            "-af",
            "highpass=f=300,lowpass=f=3400",
            "-ar",
            "8000",
            "-f",
            "mulaw",
            "-",
        ],
        stdout=subprocess.PIPE,
        check=True,
    )
    return subprocess.run(
        [*ffmpeg, "-f", "mulaw", "-ar", "8000", "-i", "-", "-ar", "16000", "-f", "s16le", "-"],
        input=encoded.stdout,
        stdout=subprocess.PIPE,
        check=True,
    ).stdout


def transcribe(weights: Path, out: Path) -> None:
    import numpy as np
    import torch
    import whisper

    if not weights.is_file():
        raise FileNotFoundError(weights)
    torch.set_num_threads(4)
    model = whisper.load_model(str(weights.resolve()), device="cpu")
    with tempfile.TemporaryDirectory() as tmp, out.open("x", encoding="utf-8") as dest:
        for i, prompt in enumerate(rows(PROMPTS)):
            wav = Path(tmp) / f"{i}.wav"
            render(prompt["script"], prompt["voice"], wav)
            for channel in CHANNELS:
                audio = np.frombuffer(pcm(wav, channel), dtype="<i2").astype("float32") / 32768
                result = model.transcribe(
                    audio,
                    language="en",
                    fp16=False,
                    temperature=0,
                    condition_on_previous_text=False,
                )
                entry = {"id": prompt["id"], "condition": channel, "asr": result["text"].strip()}
                print(json.dumps(entry, ensure_ascii=False), file=dest, flush=True)


def positions(text: str, target: str, kind: str) -> set[int]:
    """Letters and digits within the annotated sensitive span, including ASR errors."""
    if not target or text.count(target) != 1:
        raise ValueError(f"Expected one exact span for {target!r} in {text!r}")
    start = text.index(target)
    # Date articles and connectors by themselves do not disclose a date.
    if kind == "dob":
        target = re.sub(r"\b(?:the|of)\b", lambda m: " " * len(m[0]), target, flags=re.I)
    expected = {start + k for k, char in enumerate(target) if char.isalnum()}
    if not expected:
        raise ValueError(f"No scorable characters in {target!r}")
    return expected


def score(data: Path, installed: bool, details: bool, mode: str) -> None:
    if not installed:
        sys.path.insert(0, str(HERE.parent))
    from voicesafekit import PrivacySession, __version__, analyze_transcript
    from voicesafekit.rules import INTENT_RULES

    intents = {rule.kind for rule in INTENT_RULES}
    prompts = rows(PROMPTS)
    recordings = rows(data)
    keyed = {(r["id"], r["condition"]): r for r in recordings}
    expected = {(p["id"], c) for p in prompts for c in CHANNELS}
    if len(keyed) != len(recordings) or len(keyed) != len(prompts) * 2 or set(keyed) != expected:
        raise ValueError("Expected exactly one clean and one phone recording per prompt")
    print(f"VoiceSafeKit {__version__} — {mode} — complete coverage of annotated spans")
    if mode == "prompted":
        print("Known field for positives. Each control follows all seven questions separately.")
    counts: dict[tuple[str, str], Counter] = {}
    paired: dict[tuple[str, str], set[str]] = {}
    for condition in ("script", *CHANNELS):
        for p in prompts:
            item = p if condition == "script" else keyed[p["id"], condition]
            text = item["script" if condition == "script" else "asr"]
            target, kind = item["target"], p["type"]
            if not kind and target is not None:
                raise ValueError(f"Unexpected target for control {p['id']}")
            questions = ("",)
            if mode == "prompted":
                questions = (QUESTIONS[kind],) if kind else tuple(QUESTIONS.values())
            for question in questions:
                if kind and target is None:
                    if condition == "script" or not item.get("omitted"):
                        raise ValueError(f"Missing annotation for {p['id']}")
                    outcome = "omitted"
                else:
                    if mode == "single":
                        matches = analyze_transcript(text).findings
                    else:
                        session = PrivacySession()
                        if question:
                            session.agent_said(question)
                        matches = session.protect(text).result.findings
                    spans = [(f.start, f.end) for f in matches if f.kind not in intents]
                    if kind:
                        required = positions(text, target, kind)
                        covered = {i for start, end in spans for i in range(start, end)}
                        outcome = "protected" if required <= covered else "missed"
                    else:
                        outcome = "alarm" if spans else "clear"
                if condition in CHANNELS:
                    paired.setdefault((p["id"], question), set()).add(outcome)
                if details and outcome in {"missed", "alarm", "omitted"}:
                    print(condition, p["id"], kind, outcome, question, text, file=sys.stderr)
                for group in ("all", p["voice"], kind or "controls"):
                    counts.setdefault((condition, group), Counter())[outcome] += 1
    # Count each distinct prompt/question pair once. Both renditions must be fully covered,
    # whereas a false alarm in either rendition counts against the control.
    joint = Counter()
    for outcomes in paired.values():
        if "omitted" in outcomes:
            joint["omitted"] += 1
        elif "alarm" in outcomes or "clear" in outcomes:
            joint["alarm" if "alarm" in outcomes else "clear"] += 1
        else:
            joint["missed" if "missed" in outcomes else "protected"] += 1
    counts["both channels", "all"] = joint
    print("| Input | Group | Fully covered | False alarms | Omitted by ASR |")
    print("|---|---|---:|---:|---:|")
    for (condition, group), c in counts.items():
        if group != "all" and not details:
            continue
        n = c["protected"] + c["missed"]
        m = c["alarm"] + c["clear"]
        hits = f"{c['protected']}/{n} ({c['protected'] / n:.1%})" if n else "—"
        alarms = f"{c['alarm']}/{m} ({c['alarm'] / m:.1%})" if m else "—"
        print(f"| {condition} | {group} | {hits} | {alarms} | {c['omitted']} |")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="action", required=True)
    scoring = sub.add_parser("score")
    scoring.add_argument("--data", type=Path, default=TRANSCRIPTS, help="Labelled ASR JSONL")
    scoring.add_argument("--details", action="store_true")
    scoring.add_argument(
        "--mode",
        choices=("single", "session", "prompted"),
        default="single",
        help="Single turn (primary), fresh session, or the known-field diagnostic",
    )
    scoring.add_argument("--installed", action="store_true")
    rebuild = sub.add_parser("transcribe")
    rebuild.add_argument("--weights", type=Path, required=True)
    rebuild.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "score":
        score(args.data, args.installed, args.details, args.mode)
    else:
        transcribe(args.weights, args.out)


if __name__ == "__main__":
    main()
