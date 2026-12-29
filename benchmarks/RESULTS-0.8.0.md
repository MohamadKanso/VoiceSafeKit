# VoiceSafeKit 0.8.0 evaluation

Measured 29 December 2026 against 0.7.3. The main test uses **recorded human
calls** and the speech recogniser output supplied by [SpokenWOZ](https://spokenwoz.github.io/).
The callers read fictional information. The separate audio tests use synthetic voices.
All results below are regression measurements. We ran the test split more than once.

## Recorded calls

The 1,000-call test split has 723 calls with scorable personal details.
An additional 4,200 calls from the training archive, excluding the development
and test IDs, contain 2,990 such calls. The 500 development calls were used
for tuning and are shown separately. These are calls from the same corpus.
They can share speakers and scripts.

| Split and input | 0.7.3 protected | 0.8.0 protected | 0.7.3 false alarms | 0.8.0 false alarms |
|---|---:|---:|---:|---:|
| Test, call-aware | 2,074/2,220 | **2,137/2,220** | 218/13,906 | **210/13,906** |
| Additional, call-aware | 8,660/9,301 | **8,915/9,301** | 866/58,012 | **842/58,012** |
| Test, single turn | 128/2,220 | 402/2,220 | 29/13,906 | 49/13,906 |
| Additional, single turn | 602/9,301 | 1,703/9,301 | 80/58,012 | 146/58,012 |
| Development, call-aware | 1,063/1,136 | 1,103/1,136 | 94/7,172 | 80/7,172 |

A call-aware run sends the agent’s words to `PrivacySession.agent_said` and each
caller response to `protect`. Across the two non-development splits this protected
**318 additional details** with **32 fewer false alarms**. It still missed 469
of 11,521 scored details. On the test split it covered 98% of phone and ID
details, 94% of names, 86% of email details and 98% of vehicle plates.
Single-turn coverage improved but false alarms increased. Use conversation context
when processing split answers.

The new `redact_call` export also masks the agent’s side before it becomes context
and withholds blocked turns. On the same caller rows it protected 2,137/2,220
(test) and 8,914/9,301 (additional), with 209 and 842 false alarms respectively.
These scores do not measure coverage of agent speech.

A scored detail is one labelled profile value in a caller turn where at least
a three-character piece can be found in the transcript. The scorer checks that
no tracked piece survives. Several turns can refer to one value. Transcription
loss, very short pieces and unrelated private details may escape the measure.
False alarms count ordinary caller turns where the detector changed the text.
See [scoring rules](README.md) and [the scorer](spokenwoz.py).

## Speech and text checks

- [Strict everyday wording](RESULTS-everyday-strict.md) requires full coverage of
  every annotated excerpt. Coverage rose from 81/108 to 105/108 on this development
  set. Both versions flagged 0/30 ordinary sentences.
- [Paired speech test](RESULTS-field-audio.md) uses 120 synthetic clips and 240
  Whisper transcripts. Single-turn coverage on **both** clean and phone channels
  rose from 50/84 to 55/84. Both versions left all 36 controls alone. With the
  right question, both covered 76/84. Unexpected replies were incorrectly
  redacted in 101/252 cases, down from 134/252. Email recognition remains weak.
- An extra small noise check reused two prompts per positive category and six
  controls. We mixed Gaussian white noise into the clips at 12 dB signal-to-noise
  ratio and ran Whisper base. The noisy transcripts scored 9/14 and 10/14
  respectively, with 0/6 false alarms. Just 7/14 passed on both the clean and noisy
  versions in 0.8.0. This exploratory check is too small to generalise.
- The existing 580-sentence synthetic set passed its 90% character-coverage rule
  for 540/540 positives with no alarm on 40 controls. Both older synthetic speech
  sets passed their recoverability checks for 108/108 with 0/40 alarms each.
  These tests use different criteria and cannot be pooled.
- Python and the browser agreed on decisions, scores, masked text and finding
  details across 1,840 single-transcript comparisons, including repeats. This
  checks consistency. Both implementations can make the same mistake.

## Speed and load

Local CPython 3.13.5, macOS arm64. Seven warm runs per version on the same machine.
The turn measurements cover 718 synthetic and everyday sentences repeated seven
times (5,026 observations). They include analysis and redaction. Speech recognition,
model loading and network time are excluded.

| Workload | 0.7.3 | 0.8.0 |
|---|---:|---:|
| Median per transcript | 0.0852 ms | 0.0779 ms |
| 95th percentile per transcript | 0.1344 ms | 0.1379 ms |
| Mean per transcript | 0.0900 ms | 0.0835 ms |
| Map 1,000 timed email addresses to audio spans | 109.934 ms | 27.895 ms |
| Normalise 900 separated written digits | 229.567 ms | 0.050 ms |
| Normalise a 1,201-token incomplete spoken email | 100.227 ms | 0.983 ms |

Typical checks were modestly faster. The 95th percentile was slightly slower.
The two deliberately repetitive inputs expose repeated scanning in 0.7.3.
Timing varies by machine and system load. Both versions passed 10,000 independent
sessions on eight workers, restoring each email one character at a time and
checking that a cleared session cannot restore it again.

## Reproduce

From the checkout root, run these with Python 3.10+ and Node.js 18+.

```sh
python benchmarks/run.py
python benchmarks/asr.py score
python benchmarks/asr.py score --data benchmarks/data/spokenpii-asr-heldout.jsonl
python benchmarks/strict_everyday.py
python benchmarks/field_audio.py score
python benchmarks/field_audio.py score --mode prompted
python benchmarks/parity.py
node --test tests/browser_audio.mjs
python benchmarks/stress.py
python benchmarks/stress.py --source ../VoiceSafeKit-0.7.3
```

Use a clean checkout of tag `v0.7.3` for the final command. For the call tests,
place the [test data.json](https://huggingface.co/datasets/ssz1111/SpokenWOZ-Test-Text-Fixed/tree/main)
in DIR as `data.json`. From the [training archive](https://huggingface.co/datasets/ssz1111/SpokenWOZ-Train-Text/tree/main),
save `data.json` as `train.json` and keep `valListFile.json` under its original
name. The data is CC BY-NC 4.0 and is excluded from this repository. For a
baseline run, copy the 0.8.0 scorer into the 0.7.3 benchmark directory and omit
`--export`. Only aggregate output is printed unless `--examples` is selected.

```sh
python benchmarks/spokenwoz.py score DIR --export
python benchmarks/spokenwoz.py score DIR --additional --export
python benchmarks/spokenwoz.py score DIR --dev
```
