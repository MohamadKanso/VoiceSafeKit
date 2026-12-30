# VoiceSafeKit 0.8.3 · Interrupted calls and fresh speech recognition

On the previous [0.8.2 recording sample](RESULTS-0.8.2.md), exactly 12 scored
details had survived redaction. Both `PrivacySession` and `redact_call` now
cover all 199 scored details with no false alarms in 127 ordinary turns.
This is a regression result. We used those misses to develop the fixes.

The misses involved four name replies, six ID fragments, one phone fragment
and a spelled email. Five ID fragments came from a single interrupted request.
The session uses the agent’s question and keeps track of the field through
clarifications. Single transcripts still have far less context. The browser
can recognise brief introductions but it does not run a call session.

## New telephone recordings

Real speakers in [SpokenWOZ](https://spokenwoz.github.io/) supplied fictional
profile information. We ran speech recognition locally on 300 different
recordings. These WAVs and their fresh recognition outputs had not been used
in the previous release test. Their supplied text was included in the earlier
4,200-call benchmark. Speaker identities can recur.

| Input and mode | Details hidden in 0.8.2 | Details hidden in 0.8.3 | False alarms in 0.8.2 | False alarms in 0.8.3 |
|---|---:|---:|---:|---:|
| First 200 calls, session | 445/469 | 449/469 | 4/448 | 4/448 |
| First 200 calls, export | 444/469 | 448/469 | 4/448 | 4/448 |
| First 200 calls, single turn | 102/469 | 103/469 | 0/448 | 0/448 |
| Next 100 calls, session and export | 177/182 | 177/182 | 1/150 | 1/150 |
| Next 100 calls, single turn | 24/182 | 24/182 | 0/150 | 0/150 |
| Both speakers, session and export | 47/58 | 50/58 | 5/344 | 6/344 |

We froze the initial detector at `ec887ea` before inspecting the first batch.
The independent digit challenge below exposed a repeated-digit problem.
We fixed it and froze the final detector at `f09972d` before evaluating the
next 100 calls. The first batch scored the same after the fix. The second
batch is the independent confirmation. No private recordings are distributed.

In the first batch, Whisper processed 1,201 caller turns across 200 calls.
The benchmark excluded 18 calls for low transcript similarity and found
scorable details in 147. In the next batch, Whisper processed 554 caller turns. We
excluded 23 calls by the same rule and found scorable details in 56.
Across both batches, the session protected 626 of 651 details (96.2%),
up from 622. It missed 25. The export protected 625 of 651. Both had
five false alarms on 598 ordinary replies, the same as 0.8.2.
The second batch had no scorable phone fragments, so the sample mix matters.

For both batches we used the [existing scoring method](spokenwoz.py).
Whisper transcribed profile replies and an evenly spaced sample of ordinary
replies. All other turns, including agent prompts, retained their supplied
transcripts. Calls with median turn similarity below 0.4 were excluded.
A scored item is one field in one caller turn with a detectable piece of the
reference value. We check for pieces of at least three characters, with fuzzy
matching for names. A split value can count in several turns. Unrecognised
speech can be absent from the denominator. False alarms count ordinary
caller turns where the output changed.

### When the recogniser also has to hear the agent

We transcribed both channels of the first 20 calls, all 848 turns over
approximately 72 minutes, using the dataset’s timestamps. No agent text
was supplied to the detector. All 20 passed the similarity check and 18
had scorable details. This overlapping sample exposed eight missed items
(six ID and two phone fragments) and one additional false alarm compared
with 0.8.2. Never add these totals to the 200-call sample.

### Reproducing the phone tests

Use the [audio archive](https://huggingface.co/datasets/ssz1111/SpokenWOZ-Train-Audio/tree/5748a6e1b67b26a0e2fca5df061ed7ed2f782eab)
and [training data](https://huggingface.co/datasets/ssz1111/SpokenWOZ-Train-Text).
Exclude development IDs and official test IDs. In archive order take the
first 200 eligible WAVs, then the next 100. Save each batch’s matching
records in that order to `data.json` and WAVs under `audio/`. Use a third
directory with just the first 20 for the two-channel run.

All 300 WAV hashes and call IDs were distinct. No size and CRC32 pair matched
the previous 1,000-file test archive. SHA-256 of the call IDs joined with
line feeds in archive order, without a final line feed, identifies each batch.

- First 200 · `ca7727b7affae79bcf9b7639eace0e78c2a8a80cda1bcca167b16ef0c070560d`
- Next 100 · `0e7b37737faef7944d54e2f81f0baa45f8722cdd0db7adc19d99dc9d15523636`

We used faster-whisper 1.2.1, CTranslate2 4.9.5, base.en, CPU int8 and greedy
decoding. The two-channel run used zero temperature and a 96-token cap.
Compare versions on the same transcripts. Recognition outputs can vary
across machines.

```sh
python benchmarks/spokenwoz.py transcribe FIRST --model base.en --clean 450
python benchmarks/spokenwoz.py score FIRST --asr whisper --export
python benchmarks/spokenwoz.py transcribe NEXT --model base.en --clean 200
python benchmarks/spokenwoz.py score NEXT --asr whisper --export
python benchmarks/spokenwoz.py transcribe BOTH --model base.en --both-sides
python benchmarks/spokenwoz.py score BOTH --asr both --export
```

## Repeated digits from a separate collection

We combined 240 recordings from 118 speaker IDs in Pete Warden’s
[Speech Commands v0.02 test archive](https://storage.googleapis.com/download.tensorflow.org/data/speech_commands_test_set_v0.02.tar.gz)
([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Ten deterministic
permutations used each take ten times. The resulting 648 replies formed
96 scripted phone numbers and 90 IDs. Voices can change within a number.
Each conversation ended in one of six unrelated replies.

The scorer independently checks for remaining digits or spoken number
words after removing placeholders. Both session and export gave these results.

| Replies with a residual numeric token | 0.8.2 | Initial candidate | Final 0.8.3 |
|---|---:|---:|---:|
| Supplied digit words | 8/648 | 8/648 | 0/648 |
| Fresh Whisper transcript with a numeric token | 5/646 | 4/646 | 0/646 |
| Unrelated replies altered | 0/186 | 0/186 | 0/186 |

The first digit in “one, one, three” could survive when a caller repeated a
digit. After reproducing it on invented sequences, we changed the detector
and reran this challenge. This makes the final result a regression test.
Whisper reproduced 466 sequences exactly. Another 180 produced different
text containing numeric tokens. Two had no numeric token and were excluded
from the second row. This does not establish that audio was silenced.

With the original archive in a clean directory and the base.en model cached,
run these commands.

```sh
python benchmarks/speech_commands.py prepare DIR
python benchmarks/speech_commands.py score DIR
path/to/venv/bin/python -I benchmarks/speech_commands.py score DIR --installed
```

## Wider checks

- Supplied official test transcripts, session mode · 2,147/2,220 protected,
  up from 2,138. False alarms fell from 210 to 199 of 13,906 ordinary turns.
- Supplied additional transcripts, session mode · 8,953/9,301 protected,
  up from 8,917. False alarms fell from 842 to 770 of 58,012 ordinary turns.
  These transcripts overlap the new recording sets.
- Python and browser code passed all 9,600 [controlled audio masking checks](RESULTS-0.8.2.md)
  each with known boundaries. They agreed on 11,356 single-transcript
  comparisons. The stress run completed 10,000 sessions across eight workers.

Check the edited audio before sharing it. Speech recognition can omit details,
and the recorded-call scores measure text coverage only.
