"""SpokenPII-Human: real people reading fake personal data aloud.

The TTS sets (``asr.py``) use a computer voice. This one uses people: a reader
records the numbered lines in ``human/SCRIPT.md`` in one take (a phone voice memo
is fine), Whisper transcribes the recording, and each line is scored the same way
as SpokenPII-ASR. Every value in the script is fake (test card numbers, Ofcom
drama phone numbers, published sample SSNs).

Readers say the values however they naturally would ("forty-two forty-two",
"double seven", "oh one one three"); that variation is the point.

    python benchmarks/human.py script > benchmarks/human/SCRIPT.md
    python benchmarks/human.py transcribe memo.m4a --speaker s1 --accent "British English"
    python benchmarks/human.py score [--presidio]

``transcribe`` needs ffmpeg and faster-whisper. Audio is never stored in the repo,
only the transcripts.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
sys.path.insert(0, str(ROOT))

from asr import leaked as _exact_leak  # noqa: E402

DATA = ROOT / "data" / "spokenpii-human.jsonl"

# (type, line as shown to the reader, gold value). type None = no PII in the line.
LINES: list[tuple[str | None, str, str]] = [
    ("card", "My card number is 4242 4242 4242 4242.", "4242424242424242"),
    ("phone", "You can call me back on 07700 900123.", "07700900123"),
    ("email", "My email is daniel.okafor@gmail.com.", "daniel.okafor@gmail.com"),
    ("pin", "My PIN is 4821.", "4821"),
    ("otp", "The code you just texted me is 482 917.", "482917"),
    ("dob", "My date of birth is the 4th of March 1991.", "1991"),
    ("passport", "My passport number is 532 847 196.", "532847196"),
    ("ssn", "My social security number is 078-05-1120.", "078051120"),
    ("name", "My name is Daniel Okafor.", "okafor"),
    (None, "I'd like to book a table for four at half past seven.", ""),
    ("card", "Can you charge it to 5105 1051 0510 5100 please?", "5105105105105100"),
    ("phone", "My mobile is 07700 900982.", "07700900982"),
    ("email", "Send it to priya_shah92@outlook.com please.", "priya_shah92@outlook.com"),
    ("pin", "The PIN for that card is 0937.", "0937"),
    ("otp", "My verification code is 305 664.", "305664"),
    ("dob", "I was born on 17 July 1985.", "1985"),
    ("passport", "Passport number 120 384 756.", "120384756"),
    ("ssn", "My social is 219-09-9999.", "219099999"),
    ("name", "Hi, this is Priya Shah calling about my order.", "shah"),
    (None, "The parcel was meant to arrive between 9 and 11 this morning.", ""),
    ("card", "The long number on the front is 4012 8888 8888 1881.", "4012888888881881"),
    ("phone", "The office number is 020 7946 0018.", "02079460018"),
    ("email", "Email the receipt to sam.reed@icloud.com.", "sam.reed@icloud.com"),
    ("pin", "Set the new PIN to 1964.", "1964"),
    ("otp", "The one-time passcode says 771 209.", "771209"),
    ("dob", "Date of birth, 22 November 2001.", "2001"),
    ("passport", "The passport number is 948 271 036.", "948271036"),
    ("ssn", "Social security number 457-55-5462.", "457555462"),
    ("name", "It's Tom Whitfield, I spoke to you yesterday.", "whitfield"),
    (None, "Can you move my appointment from Tuesday to Thursday?", ""),
    ("card", "It's an Amex, 3782 822463 10005.", "378282246310005"),
    ("phone", "Ring my landline, 0113 496 0542, after six.", "01134960542"),
    ("email", "It's jess.morgan@yahoo.co.uk.", "jess.morgan@yahoo.co.uk"),
    ("pin", "My bank PIN is 2580.", "2580"),
    ("otp", "It's asking for a code, it's 618453.", "618453"),
    ("dob", "I was born on the 9th of January 1978.", "1978"),
    ("passport", "My passport is 305 118 642.", "305118642"),
    ("ssn", "The last one I gave them was 512-43-8790.", "512438790"),
    ("name", "The account is under the name Grace Mbeki.", "mbeki"),
    (None, "I ordered 3 shirts and only 2 arrived.", ""),
    (None, "The total came to 249 pounds 99.", ""),
    (None, "My flight is BA 117 to New York.", ""),
    (None, "I want to start an emergency fund for savings.", ""),
    (None, "Please call me back in about 20 minutes.", ""),
]

_UNITS = ["", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
          "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
          "seventeen", "eighteen", "nineteen"]
_TENS = {20: "twenty", 30: "thirty", 40: "forty"}


def _number_words(n: int) -> str:
    if n < 20:
        return _UNITS[n]
    tens, unit = divmod(n, 10)
    return _TENS[tens * 10] + (f"[- ]?{_UNITS[unit]}" if unit else "")


_WORDS = {n: _number_words(n) for n in range(1, len(LINES) + 1)}
_MARKER = re.compile(
    r"\bline[\s,.:]*(\d{1,2}|"
    + "|".join(sorted(_WORDS.values(), key=len, reverse=True))
    + r")\b[\s.,:;!-]*",
    re.IGNORECASE,
)


def _marker_number(token: str) -> int:
    if token.isdigit():
        return int(token)
    token = re.sub(r"[- ]", "", token.lower())
    for n, pattern in _WORDS.items():
        if re.fullmatch(pattern.replace("[- ]?", ""), token):
            return n
    raise ValueError(token)


def split_lines(transcript: str) -> dict[int, str]:
    """Cut one long transcript into {line number: what was said} using "Line N" markers."""
    marks = list(_MARKER.finditer(transcript))
    out: dict[int, str] = {}
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(transcript)
        n = _marker_number(m.group(1))
        text = transcript[m.end():end].strip()
        if 1 <= n <= len(LINES) and text and n not in out:
            out[n] = text
    return out


def print_script() -> None:
    print("# SpokenPII-Human: recording script\n")
    print("Every value below is fake. Read each line out loud **with its number first**, "
          "for example: *\"Line one. My card number is four two four two...\"*\n")
    print("- Say the numbers however you naturally would. There is no right way.")
    print("- Pause for a second between lines. Mistakes are fine: just carry on.")
    print("- Record it all in one go on your phone (Voice Memos works). About 4 minutes.")
    print("- Then open an issue saying you have a recording, and we'll arrange how to send it. "
          "Only the transcript is published, never the audio.\n")
    for n, (_, text, _) in enumerate(LINES, 1):
        print(f"{n}. {text}")


def _decode(path: Path):
    import numpy as np

    pcm = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
        check=True, capture_output=True,
    ).stdout
    return np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0


def transcribe(audio: Path, speaker: str, accent: str, model_name: str) -> None:
    from faster_whisper import WhisperModel

    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(_decode(audio), language="en", beam_size=5,
                                   condition_on_previous_text=False)
    full = " ".join(s.text.strip() for s in segments)
    said = split_lines(full)
    missing = [n for n in range(1, len(LINES) + 1) if n not in said]
    if missing:
        print(f"warning: no 'Line N' marker found for lines {missing}", file=sys.stderr)

    rows = []
    for n, text in sorted(said.items()):
        kind, script, value = LINES[n - 1]
        row = {"id": f"h-{speaker}-{n:02d}", "speaker": speaker, "accent": accent,
               "line": n, "script": script, "asr": text,
               "form": "spoken" if kind else "negative", "model": model_name}
        if kind:
            row["type"], row["value"] = kind, value
        rows.append(row)
        print(f"[{n:2d}] {text}", file=sys.stderr)

    kept = []
    if DATA.exists():
        kept = [json.loads(x) for x in DATA.read_text().splitlines() if x]
        kept = [r for r in kept if r["speaker"] != speaker]
    DATA.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in kept + rows))
    print(f"{len(rows)}/{len(LINES)} lines saved for speaker {speaker}", file=sys.stderr)


def leaked(kind: str, value: str, redacted: str) -> bool:
    """As SpokenPII-ASR, except a surname also leaks when Whisper misspells it
    ("Okafor" written as "Ockefor" is still the caller's name)."""
    if kind == "name":
        words = re.findall(r"[a-z]+", redacted.lower())
        return any(SequenceMatcher(None, value, w).ratio() >= 0.7 for w in words)
    return _exact_leak(kind, value, redacted)


def _redact(text: str, spans) -> str:
    for s, e in sorted(spans, reverse=True):
        text = text[:s] + "[X]" + text[e:]
    return text


def score(use_presidio: bool) -> None:
    from run import presidio_detector, vsk_detector

    from voicesafekit import __version__

    rows = [json.loads(x) for x in DATA.read_text().splitlines() if x]
    pii = [r for r in rows if r["form"] == "spoken"]
    neg = [r for r in rows if r["form"] == "negative"]
    speakers = sorted({(r["speaker"], r["accent"]) for r in rows})
    models = sorted({r["model"] for r in rows})
    detectors = [(f"VoiceSafeKit {__version__}", vsk_detector(True))]
    if use_presidio:
        detectors.append(("Microsoft Presidio", presidio_detector()))

    print(f"SpokenPII-Human: {len(pii)} PII lines + {len(neg)} no-PII lines from "
          f"{len(speakers)} reader(s) ({', '.join(a for _, a in speakers)}), "
          f"transcribed by faster-whisper `{', '.join(models)}`.\n")
    print("| Detector | PII protected (not leaked) | False alarms on no-PII |")
    print("|---|---:|---:|")
    misses: dict[str, list[dict]] = {}
    by_type: dict[str, Counter] = defaultdict(Counter)
    for name, detect in detectors:
        safe = 0
        misses[name] = []
        for r in pii:
            ok = not leaked(r["type"], r["value"], _redact(r["asr"], detect(r["asr"])))
            safe += ok
            by_type[r["type"]][name] += ok
            if not ok:
                misses[name].append(r)
        alarms = [r for r in neg if detect(r["asr"])]
        print(f"| {name} | {safe / len(pii):.0%} ({safe}/{len(pii)}) | "
              f"{len(alarms) / len(neg):.0%} ({len(alarms)}/{len(neg)}) |")

    totals = Counter(r["type"] for r in pii)
    print("\n| Type | " + " | ".join(n for n, _ in detectors) + " |")
    print("|---|" + "---:|" * len(detectors))
    for kind in sorted(totals):
        cells = " | ".join(f"{by_type[kind][n]}/{totals[kind]}" for n, _ in detectors)
        print(f"| {kind} | {cells} |")

    first = detectors[0][0]
    if misses[first]:
        print(f"\n{first} missed:\n")
        for r in misses[first]:
            print(f"- `{r['id']}` ({r['type']}): {r['asr']}")


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("script")
    t = sub.add_parser("transcribe")
    t.add_argument("audio")
    t.add_argument("--speaker", required=True, help="Anonymous id, e.g. s1. Never a real name.")
    t.add_argument("--accent", required=True, help='e.g. "British English"')
    t.add_argument("--model", default="small.en")
    s = sub.add_parser("score")
    s.add_argument("--presidio", action="store_true")
    args = parser.parse_args()
    if args.cmd == "script":
        print_script()
    elif args.cmd == "transcribe":
        transcribe(Path(args.audio), args.speaker, args.accent, args.model)
    else:
        score(args.presidio)


if __name__ == "__main__":
    main()
