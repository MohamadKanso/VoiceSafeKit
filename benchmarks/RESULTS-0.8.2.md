# VoiceSafeKit 0.8.2 · What happens when “card” disappears?

Speech recognition can turn “my card number is” into “my number is”.
It can also place the first digit before the reported start of the number.
These tests measure how much text and audio survives each error. They use
different inputs and measures, so their scores should be read separately.

## Human voices with known digit boundaries

The [Free Spoken Digit Dataset v1.0.10](https://github.com/Jakobovski/free-spoken-digit-dataset/tree/v1.0.10)
by Zohar Jackson and contributors contains 3,000 recordings from six speakers
([CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)). We assembled
1,200 seven-digit sequences, 200 per speaker, reusing individual takes.
Each sequence is surrounded by a second of non-sensitive audio at each end.
The checker receives a written cue and two labelled groups of four and three
digits. **This isolates detection and audio timing. No speech recognition is involved.**

For each cue, we tested the true boundaries and a start 400 ms late with
an end 300 ms early. Both the bleep and silence outputs must replace every
sample in the digit interval, preserve the recording length and leave the
outermost 250 ms untouched at each end. Each row contains 1,200 sequences
tested in two modes.

| Supplied cue | Word timing | Python 0.8.1 | Python 0.8.2 | Browser code 0.8.2 |
|---|---|---:|---:|---:|
| My card number is | Exact | 2,400/2,400 | 2,400/2,400 | 2,400/2,400 |
| My card number is | Shortened | 0/2,400 | 2,400/2,400 | 2,400/2,400 |
| My number is | Exact | 0/2,400 | 2,400/2,400 | 2,400/2,400 |
| My number is | Shortened | 0/2,400 | 2,400/2,400 | 2,400/2,400 |

The browser column runs the demo detector, word alignment and WAV writer
in Node.js. Each 8 kHz input sample is repeated twice to match the demo’s
16 kHz timeline. The same voices and cases occur across all columns.
Margins now extend 550 ms before each finding and 450 ms after it.
Wider masks can cover neighbouring words. Longer timing errors can still leak speech.

```sh
git clone --depth 1 --branch v1.0.10 https://github.com/Jakobovski/free-spoken-digit-dataset.git /tmp/fsdd
python benchmarks/recorded_digits.py /tmp/fsdd/recordings
python benchmarks/recorded_digits.py /tmp/fsdd/recordings --browser
# To compare an earlier installed wheel, run this from the 0.8.2 checkout.
# The benchmark exits nonzero if any check misses.
path/to/venv/bin/python -I benchmarks/recorded_digits.py /tmp/fsdd/recordings --installed
```

## Fresh transcription of human phone calls

We selected the first 100 matching test WAVs in archive order from
[SpokenWOZ](https://spokenwoz.github.io/) and transcribed 431 caller turns
from 98 recordings with faster-whisper 1.2.1, base.en, CPU int8 and greedy
decoding. One call failed the benchmark’s transcript similarity check.
The scorer found 199 personal details across 71 calls and 127 ordinary replies.
It only scores details with a recognisable piece in the new transcript.
Untested turns retain the dataset’s text for conversational context.
This sample overlaps the official test split.

| Transcript check | 0.8.1 | 0.8.2 |
|---|---:|---:|
| Session with conversation context | 187/199 | 187/199 |
| Single turn | 31/199 | 31/199 |
| False alarms with context | 0/127 | 0/127 |

The 12 remaining misses with context were six ID fragments, four names,
one phone fragment and one email. None had an explicit card, number, phone
or email cue in the recognised reply. Many callers answered in pieces.
This test measures transcript coverage, not the sound of an edited call.

To repeat the sample, take the first 100 WAVs in the
[test archive](https://huggingface.co/datasets/ssz1111/SpokenWOZ-Test-Audio-Fixed)
whose stems match keys in the [test data](https://huggingface.co/datasets/ssz1111/SpokenWOZ-Test-Text-Fixed).
Keep those files under `DIR/audio` and save just the matching keys to
`DIR/data.json` in archive order. Use an empty directory for each ASR run.
The recordings and transcripts stay local.

```sh
python benchmarks/spokenwoz.py transcribe DIR --model base.en --clean 120
python benchmarks/spokenwoz.py score DIR --asr whisper --export
```

On the **supplied** transcripts from all 1,000 test calls, session coverage
went from 2,137 to 2,138 of 2,220 details. Single-turn coverage rose from
407 to 413. Session false alarms stayed at 210 of 13,906 ordinary replies.
Across 4,200 additional calls, session coverage stayed at 8,917 of 9,301
and false alarms at 842 of 58,012. Single-turn coverage rose from 1,727 to
1,742. See the [scoring method](RESULTS-0.8.0.md).

## Generated notes and transcript stress tests

In a separate browser check, six synthetic voice notes containing a number
and an email plus two noisy repeats gave eight fully masked transcripts.
Seven produced audio. Listening to their edited WAVs revealed no remaining
digits or address fragments. One export was disabled because word timings
were incomplete. A harmless note stayed unmarked. These were development
examples, including the clips that prompted a change to the timing margins.

The synthetic text test varies the cue, number length from 6 to 19 digits,
split position, separator and surrounding words. It requires the entire
number to be hidden. These variants share templates and are regression tests.

| Check | 0.8.1 | 0.8.2 |
|---|---:|---:|
| Personal, misheard or phone cue, complete coverage | 1,420/6,762 | 6,762/6,762 |
| Earlier incomplete-card and email cases | 2,212/2,212 | 2,212/2,212 |
| False alarms on ordinary controls | 9/158 | 0/158 |

```sh
python benchmarks/stress_asr.py --details
python benchmarks/parity.py
python benchmarks/stress.py
node --test tests/browser_audio.mjs tests/browser_asr.mjs
```

The Python and JavaScript checks agreed on 11,314 comparisons, including
repeats. A separate stress run completed 10,000 sessions on eight workers
and exercised alignment for 1,000 timed email addresses.
Listen before sharing. A transcript can omit a detail entirely.
