"""Audit the output WAV samples for human digits transcribed by Whisper.

Prepare locally with pyarrow, then transcribe with faster-whisper base.en.
No input audio or recognised text is included in the repository.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import tempfile
import wave
from collections import Counter, defaultdict
from pathlib import Path

SHA = "70b6b42207b6b425dd379850b901bfc7e112fa22ebe4d75003b005e6de938b5e"


def write_wav(path, rate, samples):
    with wave.open(str(path), "wb") as wav:
        wav.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        wav.writeframes(samples)


def prepare(folder):
    import pyarrow.parquet as pq

    data = folder / "test.parquet"
    with data.open("rb") as stream:
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != SHA:
        raise ValueError("Expected the pinned AudioMNIST test parquet")
    clips, seen, plans = defaultdict(list), set(), []
    for batch in pq.ParquetFile(data).iter_batches(128, columns=["speaker_id", "audio"]):
        for row in batch.to_pylist():
            with wave.open(io.BytesIO(row["audio"]["bytes"])) as wav:
                if wav.getparams()[:3] != (1, 2, 48000):
                    raise ValueError("Expected 48 kHz mono PCM16")
                raw = wav.readframes(wav.getnframes())
            seen.add(hashlib.sha256(raw).hexdigest())
            clips[row["speaker_id"]].append(raw)
    if len(seen) != 6000 or len(clips) != 12 or any(len(v) != 500 for v in clips.values()):
        raise ValueError("Expected 6,000 distinct clips and 12 speakers")
    for speaker in sorted(clips):
        for start in range(0, 500, 10):
            group = clips[speaker][start:start + 10]
            bounds, pos = [], 0
            for clip in group:
                bounds.append((pos, pos + len(clip)))
                pos += len(clip)
            name = f"sequence-{len(plans):04d}.wav"
            write_wav(folder / name, 48000, b"".join(group))
            plans.append(dict(name=name, bounds=bounds))
    (folder / "plans.json").write_text(json.dumps(plans))
    print("Prepared", len(plans), "sequences from", len(seen), "unique recordings")


def transcribe(folder, plans):
    from faster_whisper import WhisperModel

    from voicesafekit.audio import _read_wav_float, words_from_whisper

    model = WhisperModel("base.en", device="cpu", compute_type="int8", cpu_threads=1,
                         local_files_only=True)
    for i, plan in enumerate(plans):
        target = folder / (plan["name"] + ".json")
        if target.exists():
            continue
        audio = _read_wav_float(folder / plan["name"])
        segments, _ = model.transcribe(audio, language="en", beam_size=1, temperature=0.0,
                                       condition_on_previous_text=False, word_timestamps=True)
        words = [[w.text, w.start, w.end] for w in words_from_whisper(segments)]
        tmp = target.with_suffix(".tmp")
        tmp.write_text(json.dumps(words))
        tmp.replace(target)
        if i % 50 == 49:
            print("Transcribed", i + 1, flush=True)


def audit(folder, plans, mode):
    from voicesafekit.audio import Word, bleep_wav, redact_audio_spans

    report = Counter()
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp) / "masked.wav"
        for plan in plans:
            path = folder / plan["name"]
            words = [Word(*w) for w in json.loads((folder / (path.name + ".json")).read_text())]
            duration = plan["bounds"][-1][-1] / 96000
            options = {} if mode == "single" else {"expect": "phone"}
            if mode == "reply":
                options["reply_duration"] = duration
            try:
                redaction = redact_audio_spans(words, **options)
                bleep_wav(path, dest, redaction, mode="silence")
            except ValueError:
                # Fail closed. Count every digit as unresolved instead of dropping this row.
                report["errors"] += 1
                report["unresolved"] += 10
                continue
            report["no_spans"] += int(not redaction.spans)
            with wave.open(str(dest)) as wav:
                pcm = wav.readframes(wav.getnframes())
            if len(pcm) != plan["bounds"][-1][-1]:
                raise ValueError("Length changed")
            with wave.open(str(path), "rb") as wav:
                original = wav.readframes(wav.getnframes())
            report["unchanged_digits"] += sum(
                pcm[a:b] == original[a:b] for a, b in plan["bounds"]
            )
            # A single nonzero sample is sufficient to fail the digit, including room noise.
            left = sum(bool(pcm[a:b].strip(b"\0")) for a, b in plan["bounds"])
            report["unresolved"] += left
            report["silent_sequences"] += int(left == 0)
    print(mode, "sequences", len(plans), dict(report))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("prepare", "transcribe", "single", "field", "reply"))
    p.add_argument("dir", type=Path)
    p.add_argument("--installed", action="store_true")
    args = p.parse_args()
    if not args.installed:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    if args.action == "prepare":
        return prepare(args.dir)
    plans = json.loads((args.dir / "plans.json").read_text())
    if args.action == "transcribe":
        return transcribe(args.dir, plans)
    audit(args.dir, plans, args.action)


if __name__ == "__main__":
    main()
