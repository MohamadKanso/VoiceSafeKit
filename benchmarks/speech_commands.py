"""Split-number replies assembled from Pete Warden's Speech Commands test set v0.02
(CC BY 4.0). Provide the archive in DIR and cache faster-whisper base.en locally.
https://storage.googleapis.com/download.tensorflow.org/data/speech_commands_test_set_v0.02.tar.gz

    python benchmarks/speech_commands.py prepare DIR
    python benchmarks/speech_commands.py score DIR
    path/to/venv/bin/python -I benchmarks/speech_commands.py score DIR --installed

These are concatenated words from multiple speakers. The metric checks transcript
tokens, not edited audio or the accuracy of an ASR system on natural calls.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
import tarfile
import wave
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path

ARCHIVE = "speech_commands_test_set_v0.02.tar.gz"
ARCHIVE_SHA = "cc2a00c1147c2254e9be3fa0f779d8c17421dc349b86366567a8edfa9acd51df"
SCHEDULE_SHA = "2ab86acade151c1a4b1e1ca62fa95d20d818592ef35450cfc7dd5f78d7bb2894"
NAMES = "zero one two three four five six seven eight nine".split()
PAT = re.compile(r"\./_unknown_/(" + "|".join(NAMES) + r")_([a-f0-9]+)_nohash_.*\.wav")
DIGITS = {w: str(i) for i, w in enumerate(NAMES)}
DIGITS.update(oh="0", o="0", nought="0", naught="0", nil="0")
WORDS = ("ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty "
         "thirty forty fourty fifty sixty seventy eighty ninety hundred thousand million billion "
         "double triple").split()
SIGNAL = re.compile(r"\d|\b(?:" + "|".join([*DIGITS, *WORDS]) + r")\b", re.I)
PLACEHOLDER = re.compile(r"\[(?:[A-Z][A-Z0-9_]*_\d+|TURN_BLOCKED)\]")
PROMPTS = {"phone": "Could I have your phone number, please?",
           "id": "Can you give me your 16-digit ID number?"}
ACK = ("Okay.", "Go on.", "Mm-hmm.", "And the rest?")
CONTROL = (
    ("How many tickets do you want?", "Three tickets for Friday, please."),
    ("Where are you going?", "To the city centre."),
    ("How long will you stay?", "Two nights."),
    ("What time should I book?", "Seven in the morning, please."),
    ("Would you like any help with that?", "No, thanks."),
    ("Do you have any children?", "I have two children."),
)


def recordings(path: Path) -> dict[str, bytes]:
    if (path.stat().st_size != 112563277
            or hashlib.sha256(path.read_bytes()).hexdigest() != ARCHIVE_SHA):
        raise ValueError("Expected the original Speech Commands v0.02 test archive")
    audio = {}
    with tarfile.open(path) as archive:
        for member in archive:
            if not member.isfile() or not PAT.fullmatch(member.name):
                continue
            with wave.open(io.BytesIO(archive.extractfile(member).read()), "rb") as wav:
                if wav.getparams()[:3] != (1, 2, 16000):
                    raise ValueError("Expected mono 16-bit PCM at 16 kHz")
                audio[member.name] = wav.readframes(wav.getnframes())
    print("Archive SHA256", ARCHIVE_SHA, "unique recordings", len(set(audio.values())))
    return audio


def schedule(audio: dict[str, bytes]) -> bytes:
    """Use each clip exactly once per permutation, ten times in total."""
    order = []
    for i in range(10):
        prefix = f"voice-test-083/{i}/".encode()
        order.extend(sorted(audio, key=lambda n, p=prefix: hashlib.sha256(p + n.encode()).digest()))
    plans = []
    for i in range(96):
        plans.append(("phone", (3, 3, 4)))
        if i < 90:
            plans.append(("id", (4, 4, 4, 4)))
    chunks, pos = [], 0
    for call, (kind, widths) in enumerate(plans):
        for turn, size in enumerate(widths):
            files = order[pos:pos + size]
            pos += size
            labels = [PAT.fullmatch(name)[1] for name in files]
            chunks.append(dict(call=call, turn=turn, kind=kind, files=files,
                               reference=" ".join(labels), digits="".join(map(DIGITS.get, labels))))
    return (json.dumps(chunks, sort_keys=True, indent=2) + "\n").encode()


def prepare(base: Path, model: str) -> None:
    import numpy as np
    from faster_whisper import WhisperModel

    audio = recordings(base / ARCHIVE)
    frozen = schedule(audio)
    if hashlib.sha256(frozen).hexdigest() != SCHEDULE_SHA:
        raise ValueError("Unexpected clip sequence")
    print("Schedule SHA256", SCHEDULE_SHA)
    whisper = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=2,
                           local_files_only=True)
    with (base / "schedule.json").open("xb") as schedule_file:
        schedule_file.write(frozen)
    with (base / "asr.jsonl").open("x", encoding="utf-8", newline="\n") as output:
        for row in json.loads(frozen):
            pcm = b"".join(audio[f] for f in row["files"])
            x = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
            segments, _ = whisper.transcribe(x, language="en", beam_size=1, temperature=0.0,
                                              max_new_tokens=32, condition_on_previous_text=False)
            row["asr"] = " ".join(s.text.strip() for s in segments)
            output.write(json.dumps(row, sort_keys=True) + "\n")
    print("ASR SHA256", hashlib.sha256((base / "asr.jsonl").read_bytes()).hexdigest())


def turns(group, field):
    ix = group[0]["call"]
    yield "agent", PROMPTS[group[0]["kind"]], False
    for row in group:
        if row["turn"] and ix % 3:
            yield "agent", ACK[(ix + row["turn"]) % len(ACK)], False
        if row[field].strip():
            yield "caller", row[field], False
    question, reply = CONTROL[ix % len(CONTROL)]
    yield "agent", question, False
    yield "caller", reply, True


def render(script, mode):
    import voicesafekit as vsk

    if mode == "session":
        session = vsk.PrivacySession()
        for who, text, control in script:
            if who == "agent":
                session.agent_said(text)
            else:
                yield control, text, session.protect(text).text
        session.clear()
    else:
        results = vsk.redact_call([(who, t) for who, t, _ in script])
        for (who, text, control), result in zip(script, results, strict=True):
            if who == "caller":
                yield control, text, result.text


def numeric(text: str) -> bool:
    return bool(SIGNAL.search(PLACEHOLDER.sub(" ", text)))


def score(base: Path, installed: bool) -> None:
    if not installed:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import voicesafekit as vsk

    print("Version", vsk.__version__, "from", vsk.__file__)
    frozen = (base / "schedule.json").read_bytes()
    if hashlib.sha256(frozen).hexdigest() != SCHEDULE_SHA:
        raise ValueError("Unexpected clip schedule")
    data = (base / "asr.jsonl").read_bytes()
    rows = [json.loads(line) for line in data.splitlines()]
    for row, expected in zip(rows, json.loads(frozen), strict=True):
        if not isinstance(row.get("asr"), str) or row != dict(expected, asr=row["asr"]):
            raise ValueError("Transcript does not match its scheduled reply")
    print("ASR sha256", hashlib.sha256(data).hexdigest())
    for field in ("reference", "asr"):
        initial = Counter(replies=len(rows))
        for row in rows:
            text = row[field]
            tokens = re.findall(r"\d+|[a-z]+", text.lower())
            if not numeric(text):
                initial["no_numeric_token" if text.strip() else "empty"] += 1
            else:
                exact = "".join(DIGITS.get(t, t) for t in tokens) == row["digits"]
                initial["exact" if exact else "numeric_other"] += 1
        print(field, "input", dict(initial))
        for mode in ("session", "export"):
            events = defaultdict(Counter)
            for _, replies in groupby(rows, key=lambda r: r["call"]):
                group = list(replies)
                counts = Counter(calls=1, all_replies=len(group))
                for control, raw, txt in render(list(turns(group, field)), mode):
                    if control:
                        counts["control_alarm"] += raw != txt
                        continue
                    counts["nonempty"] += 1
                    counts["any_redaction"] += raw != txt
                    counts["with_numbers"] += numeric(raw)
                    counts["any_residual_number"] += numeric(txt)
                    counts["unchanged_number"] += numeric(raw) and raw == txt
                counts["calls_with_residual_numbers"] += counts["any_residual_number"] > 0
                counts["calls_with_numeric_dropout"] += counts["with_numbers"] != len(group)
                events["all"].update(counts)
                events[group[0]["kind"]].update(counts)
            print(field, mode, json.dumps(events, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("prepare", help="Transcribe in a fresh directory containing the archive")
    prep.add_argument("dir", type=Path)
    prep.add_argument("--model", default="base.en", help="Cached model name or local path")
    replay = sub.add_parser("score", help="Evaluate the same frozen transcripts offline")
    replay.add_argument("dir", type=Path)
    replay.add_argument("--installed", action="store_true", help="Use installed package with -I")
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.dir, args.model)
    else:
        score(args.dir, args.installed)
