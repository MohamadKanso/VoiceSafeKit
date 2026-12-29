# Paired speech test with three voices and two audio channels

On 29 December 2026 we generated **120 synthetic utterances** with fictional
details and ordinary requests, then transcribed the same recordings twice with
Whisper. We froze the prompts and labelled transcripts before the first evaluation.
After reviewing the results we revised the detector and ran the same test again.
**These are regression results.** An independent evaluation of the final release
would require new recordings.

VoiceSafeKit 0.8.0 covered the full sensitive span on both audio channels for
**55 of 84 prompts**, up from 50 with 0.7.3. **29 prompts still had a miss on
at least one channel.** No control triggered redaction in this single-turn test.
When the agent had just requested a specific detail, ordinary replies were much
more likely to be redacted. See the [context diagnostic](#context-diagnostic).

| Input | 0.7.3 fully covered | 0.8.0 fully covered | False alarms in each version |
|---|---:|---:|---:|
| Original text before speech synthesis | 70/84 (83.3%) | 79/84 (94.0%) | 0/36 |
| Whisper on clean audio | 54/84 (64.3%) | 59/84 (70.2%) | 0/36 |
| Whisper on simulated phone audio | 55/84 (65.5%) | 60/84 (71.4%) | 0/36 |
| Same prompt covered on both channels | 50/84 (59.5%) | 55/84 (65.5%) | 0/36 |

These are **paired observations**. The two channels share the same 120 recordings.
Whisper produced different text for 50 of them. In the single-turn test, five
additional prompts gained coverage on both channels and none lost coverage on
either channel. No transcript was excluded. The 36 controls are too few to rule
out false alarms in other conversations.

## Where recognition still matters

| Detail | 0.7.3 clean | 0.8.0 clean | 0.7.3 phone | 0.8.0 phone |
|---|---:|---:|---:|---:|
| Name | 6/12 | 9/12 | 6/12 | 9/12 |
| Date of birth | 8/12 | 9/12 | 8/12 | 9/12 |
| PIN | 11/12 | 11/12 | 10/12 | 10/12 |
| Verification code | 8/12 | 9/12 | 7/12 | 8/12 |
| Telephone number | 10/12 | 10/12 | 10/12 | 10/12 |
| Email address | 5/12 | 5/12 | 4/12 | 4/12 |
| Card number or last four digits | 6/12 | 6/12 | 10/12 | 10/12 |

The clearest gains came from names. The largest remaining gap was email addresses.
Whisper sometimes merged the local part, “at” and domain into a single word, as in
`fa-068`. Repeated card digits also produced extra digits or long strings of
letters, as in `fa-074` and `fa-081`. A clean audio feed can still yield a bad
transcript. These are tests of transcript redaction, and do not assess whether a
recording itself was bleeped.

## What the test measures

The source [prompts](data/field-audio-prompts.jsonl) contain 12 examples per category
and 36 everyday requests without personal details. Each prompt uses one of three
macOS voices, Karen (Australia), Moira (Ireland) and Rishi (India), rotating within
each category. Each voice reads 28 examples with a detail and 12 controls. These are
computer voices reading invented examples. They cannot establish how well the system
works across populations, accents, background noise or overlapping human speech.

The 120 clips totalled 411 seconds before channel processing. Each recording was
transcribed twice. The clean input is 16 kHz mono PCM. The simulated phone channel
applies 300 Hz high-pass and 3,400 Hz low-pass filters,
encodes G.711 μ-law at 8 kHz, then decodes back to 16 kHz. Both channels come from
the same audio. The paired result counts a prompt once and requires complete
coverage on **both** channels. A control fails if either transcript triggers
redaction. The original script is a separate text-only reference.

[Recognised spans](data/field-audio-asr.jsonl) were labelled before detector scoring.
Each target is the exact substring heard by Whisper, including misspellings,
substitutions and repeated digits. A hit requires redaction of **every letter and
digit** within that span, ignoring the date connectors “the” and “of”. A wrong
category can still protect the value. A control fails on any personal-data finding.
Safety intents are excluded. The score tests coverage and false alarms on controls.
It does not measure transcription correctness, over-redaction within a positive
sentence or the accuracy of the predicted data type. All turns are scored separately,
without agent context.

## Context diagnostic

We ran this **additional diagnostic after the primary test** on the same transcripts.
Each row below requires complete coverage on both audio channels. A false alarm
means a redaction on either channel.

| Input to the detector | 0.7.3 covered | 0.8.0 covered | 0.7.3 false alarms | 0.8.0 false alarms |
|---|---:|---:|---:|---:|
| Single turn, primary test | 50/84 (59.5%) | 55/84 (65.5%) | 0/36 | 0/36 |
| Fresh session, no agent question | 56/84 (66.7%) | 59/84 (70.2%) | 2/36 (5.6%) | 2/36 (5.6%) |
| Fresh session, known field requested | 76/84 (90.5%) | 76/84 (90.5%) | 134/252 (53.2%) | 101/252 (40.1%) |

The first 0.8.0 candidate flagged 133 of the 252 unexpected replies. After
reviewing the results, we tightened the checks for unrelated answers. One
intermediate change left the verification code in `fa-047` exposed on both channels.
The corrected version protects that example again. Compared with 0.7.3, the
final run removed 33 false alarms and introduced no new misses in this test.
**Eight of the 84 expected answers still had an unmasked detail on at least
one channel.** The 101 remaining false alarms also matter when callers change topics.

The primary test uses `analyze_transcript`. A fresh `PrivacySession` can also infer
a field from the caller's own words. For example, it treated a complaint about a
name tag as personal data on both channels.

In the last row we selected an agent question using the known category of the
answer. For instance, an email response followed “What email address should I use?”
The scorer passes the question through `agent_said()`, then the transcript through
`protect()`. It does not pass an explicit `expect` value. This models a form that
already knows which field it requested and a caller who provides that field.

To stress-test unexpected replies, each of the same 36 controls followed **all
seven questions** in separate sessions, giving 252 question and reply pairs. This
deliberately difficult mix includes replies with dates, prices and unrelated numbers.
A high false-alarm rate here shows the cost of assuming that the caller answered
the question. It is not an estimate of how often ordinary callers change topics.

## Reproduce

The prompts and transcripts are unchanged across all runs. Their SHA-256 checksums
are listed below.

| File | SHA-256 |
|---|---|
| `field-audio-prompts.jsonl` | `566c2b26d4cbe327d244a53177ec90089882398430c4f8762663d6c3700cb5b2` |
| `field-audio-asr.jsonl` | `7e77d6709da80df011910d92d923195ca34258c0cdf790a14441e527ab4627f2` |

From the repository root, run the scorer with the checked-in transcripts. To compare
versions, use the same scorer and data with a separate environment that has the other
version installed.

```bash
python benchmarks/field_audio.py score
python benchmarks/field_audio.py score --details
python benchmarks/field_audio.py score --mode session
python benchmarks/field_audio.py score --mode prompted
python -m venv /tmp/vsk-073
/tmp/vsk-073/bin/python -m pip install --no-deps voicesafekit==0.7.3
/tmp/vsk-073/bin/python -I benchmarks/field_audio.py score --installed
/tmp/vsk-073/bin/python -I benchmarks/field_audio.py score --installed --mode session
/tmp/vsk-073/bin/python -I benchmarks/field_audio.py score --installed --mode prompted
```

To regenerate audio locally, the original run used macOS 27.0, FFmpeg 8.0,
openai-whisper 20250625, PyTorch 2.7.1 and the multilingual `base.pt` weights.
The model ran on CPU using English, temperature zero, FP32 and four threads.
The optional command requires those voices, tools and weights already available.
It writes raw transcripts to a new file and removes temporary audio on exit.

```bash
python benchmarks/field_audio.py transcribe --weights ~/.cache/whisper/base.pt --out raw.jsonl
```

Speech engines and audio software can change the recognised text. Compare by
`id` and `condition` before reusing labels. To score a new transcription, add a
`target` substring to each record, using `null` for controls. For an entirely dropped
detail, use `target: null` and `omitted: true` to exclude it explicitly. Use
`score --data labelled.jsonl` to run the same test.
