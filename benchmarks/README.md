# SpokenPII

[Compare five tools on call transcripts](https://mohamadkanso.github.io/VoiceSafeKit/benchmarks.html) · [Reproduce the comparison](COMPARISON.md)

[0.9.0 recording tests](RESULTS-0.9.0.md) cover 40 new call recordings, 6,000
spoken digit clips and checks on the samples in the exported WAV files.

[0.8.3 recording tests](RESULTS-0.8.3.md) cover the 12 previous misses, two
new batches of human calls, recognition of both speakers and a separate
[split-number test](speech_commands.py) built from recorded digits.

[0.8.2 recorded speech results](RESULTS-0.8.2.md) include human digit recordings,
fresh transcriptions of phone calls and a separate test of damaged number cues.

[0.8.1 speech regression results](RESULTS-asr-repair.md) cover incomplete card
numbers and damaged email addresses on two audio channels. Run
`python benchmarks/asr_repair.py` and `python benchmarks/stress_asr.py`.

[0.8.0 results and reproduction steps](RESULTS-0.8.0.md) cover call context,
strict transcript masking, synthetic speech and stress tests.

| File | What it is |
|---|---|
| `recorded_digits.py` | Verify the Python and browser WAV outputs with labelled recordings, including late starts and early ends. |
| `strict_everyday.py` | Checks full coverage of the annotated excerpts in `data/everyday-spans.json`. |
| `field_audio.py` | [Paired clean and simulated phone recordings](RESULTS-field-audio.md), with and without the agent’s question. |
| `stress.py` | Warm transcript timings, long repeated inputs, dense timestamps and concurrent sessions. |
| `parity.py` | Checks browser and Python output using Node.js. After a rule change run `python benchmarks/sync_browser_rules.py` first. |
| `data/spokenpii.jsonl` | 580 synthetic sentences: 270 written PII, 270 spoken PII, 40 tricky no-PII. Gold spans included. All values are fake. |
| `data/spokenpii-asr.jsonl` | 148 of those scripts read aloud by a TTS voice and transcribed by Whisper `base.en`. |
| `generate.py` | Rebuilds `spokenpii.jsonl` (seeded, deterministic). |
| `run.py` | Scores detectors on the synthetic set. `--presidio` adds Microsoft Presidio. |
| `asr.py` | `transcribe` rebuilds the ASR set (macOS + faster-whisper), `score` evaluates it. |
| `human/SCRIPT.md` | SpokenPII-Human: 44 numbered lines (36 with fake PII, 8 without) for a real person to read aloud in one take. |
| `human.py` | `transcribe memo.m4a --speaker s1 --accent "..."` splits a recording on its "Line N" markers and transcribes it (ffmpeg + faster-whisper); `score` evaluates every speaker so far. |
| `spokenwoz.py` | Real phone calls: `download DIR` fetches the SpokenWOZ test split (1,000 recorded calls, 250 callers, CC BY-NC 4.0, not copied here); `score DIR` scores the dataset's own transcripts; `transcribe DIR` runs faster-whisper on the real audio, then `score DIR --asr whisper`. `score DIR --dev` scores the 500 dev calls instead (needs `train.json` and `valListFile.json` from SpokenWOZ-Train-Text); `--additional` selects the remaining 4,200 training calls. Add `--export` for the public call export API. |
| `data/everyday.jsonl`, `everyday.py` | Everyday wording: 138 caller sentences (108 with a fake detail, 30 without) written without looking at the rules, scored one at a time. `--presidio` adds Presidio. |
| `RESULTS.md`, `RESULTS-asr.md`, `RESULTS-spokenwoz.md`, `RESULTS-everyday.md` | Earlier comparisons, with version numbers in each report. |

Scoring rules:

- **Synthetic:** a gold span is protected only if 90% or more of its non-space characters are redacted.
- **ASR:** a sample leaks if the value can still be recovered from the redacted transcript
  after spoken-form normalisation (any 4 consecutive digits of a number, the email's local
  part plus `@`, the surname, or the birth year).
- **Human:** as ASR, except a surname also leaks when Whisper misspells it (70% or more similar).
- **Real calls (SpokenWOZ):** each caller turn that the dataset marks as giving a profile
  detail counts if any 3+ character piece of the caller's (generated) name, phone number,
  ID number, email or number plate is in its transcript, spelled-out letters included. It
  is protected when no such piece can be read back after redaction. Call-aware redaction
  replays each call through one `PrivacySession`: agent turns go to `agent_said`, caller
  turns to `protect`. Ordinary turns are caller turns with no profile act and no profile
  value; turns where the caller introduces themself ("hello, my name is sam") are left out
  of them, because that is a real name the dataset didn't label.
- **False alarms:** a no-PII sentence counts as a false alarm if anything in it was redacted.

The synthetic set was written by the same author as the detector, so treat it as a
regression suite. The ASR set is closer to real use. Transcripts from other STT engines
(Deepgram, Vosk, Parakeet, Moonshine, cloud APIs) are very welcome.
