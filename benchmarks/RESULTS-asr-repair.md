# Short card fragments and spoken email addresses after transcription

The first 0.8.1 candidate fully covered **27 of 30** sensitive values on both the clean and
simulated phone channels, up from **9 of 30** in 0.8.0. Every previously covered
value stayed covered. Neither version raised an alarm on the 15 control scripts.

| Version | Audio | Card fragments | Emails | Fully covered | Correct type | False alarms |
|---|---|---:|---:|---:|---:|---:|
| 0.8.0 | clean | 6/15 | 5/15 | 11/30 | 5/30 | 0/15 |
| 0.8.0 | phone | 4/15 | 6/15 | 10/30 | 6/30 | 0/15 |
| 0.8.0 | paired | 4/15 | 5/15 | 9/30 | 5/30 | 0/15 |
| 0.8.1 | clean | 14/15 | 14/15 | 28/30 | 28/30 | 0/15 |
| 0.8.1 | phone | 13/15 | 15/15 | 28/30 | 28/30 | 0/15 |
| 0.8.1 | paired | 13/15 | 14/15 | 27/30 | 27/30 | 0/15 |

## Misses in the first candidate

- In `ra-10` on the phone channel, Whisper turned “eight” into “gate”.
  The redaction stopped before that word, leaving the final digit visible.
- In `ra-13` both channels retained the last four digits after “the last four
  digits of my card”.
- In `ra-22` on the clean channel, Whisper garbled the email username and
  separator into a phrase and merged a word with the domain. The whole
  value remained visible.

## Regression check on the release candidate

The detector was revised after reviewing these misses. The same 45 scripts
now serve as a regression benchmark. The release candidate covered the three
missed values and retained all previous hits. Use the first comparison above
when assessing performance before exposure to these examples.

| Version | Audio | Card fragments | Emails | Fully covered | Correct type | False alarms |
|---|---|---:|---:|---:|---:|---:|
| 0.8.1 | clean | 15/15 | 15/15 | 30/30 | 30/30 | 0/15 |
| 0.8.1 | phone | 15/15 | 15/15 | 30/30 | 30/30 | 0/15 |
| 0.8.1 | paired | 15/15 | 15/15 | 30/30 | 30/30 | 0/15 |

## Additional voices

A second set of [18 fictional scripts](data/asr-repair-extra.jsonl) used three
different macOS voices (Tessa, Daniel and Samantha) with the same channel
simulation and Whisper settings. There were six card examples, six email
examples and six controls. The first run on these new scripts improved
paired coverage from 2/12 with 0.8.0 to 11/12. A hesitation had become a
letter between hyphens inside a number. After adding a check for that case,
the final regression run covered all 12 on both channels. Neither version
flagged any of the six control scripts. Reproduce with
`python benchmarks/asr_repair.py --data benchmarks/data/asr-repair-extra.jsonl`.

## Stress tests and recorded calls

The [mutation test](stress_asr.py) generates fictional text from templates.
It measures whether every character of each target was masked. The repeated
script patterns are development cases, so these counts do not estimate
how often errors occur on live calls.

| Synthetic transcripts | 0.8.0 fully covered | 0.8.1 fully covered |
|---|---:|---:|
| Card fragments of four to twelve digits | 312/648 | 648/648 |
| Missing @ with an identifiable email provider | 0/1,000 | 1,000/1,000 |
| Shorter fragments, hesitations and sound-alike words | 0/324 | 324/324 |
| Damaged domain, spelling and spacing | 0/240 | 240/240 |

No mask extended beyond the target and its cue into surrounding conversation.
Both versions left 131/131 controls alone. The 312 card hits in 0.8.0 were
classified as phones. Run `python benchmarks/stress_asr.py --details`.
The 0.8.1 release also passed 10,000 independent sessions on eight workers
and a 1,000-address audio alignment check with `python benchmarks/stress.py`.
`python benchmarks/parity.py` checked 4,483 single-transcript comparisons,
including repeats, against the browser implementation. Browser WAV tests use
synthetic waveforms and check the boundaries of muted and retained samples.

We also repeated the [0.8.0 recorded-call evaluation](RESULTS-0.8.0.md)
using SpokenWOZ’s supplied transcripts. Call-aware coverage on the official
split was unchanged at 2,137/2,220 with 210 false alarms in 13,906 ordinary
turns. Across 4,200 additional calls it rose from 8,915 to 8,917 of 9,301,
with 842 false alarms in 58,012 ordinary turns in both versions. Single-turn
coverage rose from 402 to 407 and 1,703 to 1,727 on the two splits, with
49 and 146 false alarms respectively, also unchanged. The [earlier paired
voice benchmark](RESULTS-field-audio.md) rose from 55 to 60 of 84 single-turn
examples on both channels with 0/36 false alarms. A missing cue, omitted
speech or inaccurate timestamps can still leave private audio exposed.

## Test method

The [frozen transcripts](data/asr-repair.jsonl) come from 45 new fictional scripts.
There are 15 card fragments of four to twelve digits, 15 spoken email addresses
using example domains and 15 controls about ordinary topics such as balances,
years, email problems and order numbers. Every group has five scripts per voice.
This targeted test concentrates on two known failure modes and does not estimate
accuracy across arbitrary calls.

We synthesised the scripts on 29 December 2026 with macOS 27.0 voices Karen
(Australia), Moira (Ireland) and Rishi (India). The 45 original recordings totalled
160 seconds. Each was transcribed twice with local multilingual Whisper `base.pt`
using openai-whisper 20250625, PyTorch 2.7.1, CPU FP32, English, temperature zero
and four threads. The clean channel is 16 kHz mono PCM. The phone simulation uses
the [paired audio pipeline](field_audio.py) with 300 Hz high-pass and 3,400 Hz
low-pass filters, then G.711 μ-law encoding at 8 kHz and decoding to 16 kHz in
FFmpeg 8.0. Whisper produced different text in 19 of the 45 pairs.

Each `target` was marked in the actual transcript **before scoring either version**,
including substitutions and merged words. The scorer runs `analyze_transcript`
without prior conversation. Full coverage requires every character of the target,
including punctuation and spaces, to fall within personal-data findings. The
correct-type column additionally requires those findings to be email or payment
card findings as appropriate. A number masked as a phone can protect the value
while misclassifying it. The score does not penalise extra masking in positive
examples. False alarms count any personal-data finding on a control.

A paired hit requires both transcripts to pass. An alarm on either channel
counts once against the corresponding control. All 90 transcripts are included.
The two channels use the same 45 utterances. They are synthetic speech and a
phone codec simulation. Human conversations, interruptions and background noise
are outside this test.

## Reproduce

Scoring uses only Python and VoiceSafeKit. Run from the repository root.

```bash
python benchmarks/asr_repair.py --details
python -m venv /tmp/vsk-080
/tmp/vsk-080/bin/python -m pip install --no-deps voicesafekit==0.8.0
/tmp/vsk-080/bin/python -I benchmarks/asr_repair.py --installed
```

Use `--source PATH` for a different checkout. The frozen file's SHA-256 is
`9adfc12fa860f9b1bac0e1b7059791c12b0d074914f0e609dfbf1cb8de7b5edc`.

To re-record the scripts with the same local voices, model and software,
write fresh transcripts to a new file. The command discards temporary audio.

```bash
python benchmarks/asr_repair.py --transcribe raw.jsonl --weights ~/.cache/whisper/base.pt
```

Recognition can vary. Check each new transcript before scoring and add a
`target` field containing the exact sensitive substring or `null` for controls.
Run `python benchmarks/asr_repair.py --data labelled.jsonl` on the labelled copy.
