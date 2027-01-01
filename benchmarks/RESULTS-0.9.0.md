# VoiceSafeKit 0.9.0 · Short replies and speech tests

[Interactive comparison](https://mohamadkanso.github.io/VoiceSafeKit/benchmarks.html) · [Counts by field](../docs/benchmarks.csv) · [Scoring rules and model settings](COMPARISON.md)

The biggest gain was on short answers without the original question.
The tradeoff was more ordinary replies masked. With call history, both
measures improved. **We missed the targets of 99.5% hidden and below 0.5%
false alarms.** No result here establishes a worldwide ranking.

## Same 1,000 call transcripts

| Input | Details hidden in 0.8.3 | Details hidden in 0.9.0 | False alarms in 0.8.3 | False alarms in 0.9.0 |
|---|---:|---:|---:|---:|
| One reply | 413/2,220 (18.6%) | 1,715/2,220 (77.3%) | 49/13,906 (0.35%) | 108/13,906 (0.78%) |
| Call history | 2,147/2,220 (96.7%) | 2,158/2,220 (97.2%) | 199/13,906 (1.43%) | 192/13,906 (1.38%) |

We used the supplied [SpokenWOZ](https://spokenwoz.github.io/) transcripts.
723 calls contained a detail the scorer could locate. We count recognisable
pieces of a labelled value in each reply. A split answer can count several
times. A value already missing from the transcript cannot earn credit.
False alarms count changed replies in the ordinary set. Some may contain
private details outside the five labels.

The session missed 44 names, eight emails, seven ID fragments and three
phone fragments. Meeting both targets here would allow at most 11 misses
and 69 false alarms. The separate call export hid 2,158 details and flagged
191 ordinary replies. The browser uses single transcript rules.

## New audio from 40 telephone calls

We fixed the detector at [0f6aa4e](https://github.com/MohamadKanso/VoiceSafeKit/commit/0f6aa4e4ba4ca3165da517cec03d8fb02a780d72)
before scoring the new recordings. Real people gave fictional details.
The audio and local transcriptions were new to this evaluation. Supplied
text for these conversations appeared in the earlier 4,200 call test.
Speakers can recur. These are project tests with a small positive sample.

Whisper processed all 1,582 turns on both channels. We used reference turn
boundaries. The detector received no supplied agent text. The existing
[similarity check](spokenwoz.py) excluded 11 calls with median similarity
below 0.4. Of the 29 left, 24 contained scorable details. We used the same
recognition output and exclusions for both versions.

| Input | Hidden in 0.8.3 | Hidden in 0.9.0 | False alarms in 0.8.3 | False alarms in 0.9.0 |
|---|---:|---:|---:|---:|
| One reply | 12/47 | 24/47 | 7/497 | 8/497 |
| Call history | 44/47 | 45/47 (95.7%) | 14/497 | 14/497 (2.82%) |
| Call export | 44/47 | 45/47 | 14/497 | 14/497 |

The session hid 23 of 25 names, all 10 phone items, seven ID items and five
emails. It missed two names. These are text results after speech recognition.
We did not measure the audibility of details in these calls.

## What survived in the saved WAV files?

We used 6,000 distinct [AudioMNIST](https://github.com/soerenab/AudioMNIST)
human recordings from 12 speakers. We joined ten clips from the same speaker
in source order to make each of 600 numbers. Each clip appears once.
These are constructed sequences of real digits. They contain no ordinary
replies and cannot measure false alarms.

We transcribed each number once with word timestamps, applied silence
and read the saved samples back. A sequence passes only if **every sample**
is zero. Residual sound may include room noise. We did no listening test.
A rejected export counts as a failure for the sequence and all ten digits.

| Masking mode | Fully silent / 600 | Some sound left | Rejected exports | Digit clips unchanged in written files | Unresolved digits / 6,000 |
|---|---:|---:|---:|---:|---:|
| 0.8.3 word timing | 183 | 412 | 5 | 3,336 | 3,560 |
| 0.9.0 word timing | 372 | 146 | 82 | 583 | 1,588 |
| 0.9.0 word timing with phone hint | 374 | 129 | 97 | 422 | 1,576 |
| 0.9.0 whole private reply with phone hint | 600 | 0 | 0 | 0 | 0 |

The new detector found more fragments without usable timestamps. When it
cannot place a private word safely, the writer stops. Withhold the recording
on error. Check any successful export before sharing.

Only use [whole reply masking](../examples/README.md#audio) for a file
containing a private answer on its own. If a private finding is present,
it silences the entire file including surrounding speech. It rejects a file
with no finding. The 600 silent outputs demonstrate full file coverage in
this mode. They do not establish perfect detection in conversations.

## Repeat the speech tests

Follow the [previous selection procedure](RESULTS-0.8.3.md#reproducing-the-phone-tests)
for the [SpokenWOZ training archive](https://huggingface.co/datasets/ssz1111/SpokenWOZ-Train-Audio/tree/5748a6e1b67b26a0e2fca5df061ed7ed2f782eab).
After the first 300 eligible files, take the next 40 stereo calls with
distinct channels and word timings on all turns. Use archive order. Store
the WAVs in `../calls/audio/` and matching records in `../calls/data.json`.

The 40 IDs joined by line feeds with no final newline have SHA256
`a071e25063b3d8657d26f339adb310a00ad0a994cb280f45c9f44e8d339845f7`.
All WAV hashes were distinct from one another and the previous 300.
No size and CRC32 pair matched the official 1,000 call test archive.

We used faster-whisper 1.2.1 with CTranslate2 4.9.5, base.en on CPU,
int8, greedy decoding and zero temperature. The call run used 300 ms
padding and a 96 token limit. Results can vary by machine. Use fresh
directories as the scripts resume existing transcriptions. Run the call
step first so the digit step can use the cached model.

```sh
python -m pip install faster-whisper==1.2.1 ctranslate2==4.9.5 numpy pyarrow==27.0.0
python benchmarks/spokenwoz.py transcribe ../calls --model base.en --both-sides
python benchmarks/spokenwoz.py score ../calls --asr both --export
mkdir -p ../digits
curl -fL https://huggingface.co/datasets/gilkeyio/AudioMNIST/resolve/b088f1a3d5f9516c05dec319c46431bcb3023819/data/test-00000-of-00001-ca1411f00c6202d1.parquet -o ../digits/test.parquet
python benchmarks/voice_leaks.py prepare ../digits
python benchmarks/voice_leaks.py transcribe ../digits
for mode in single field reply; do
  python benchmarks/voice_leaks.py "$mode" ../digits
done
```

To repeat the old word timing baseline, use a fresh environment with
`voicesafekit==0.8.3` and run
`python -I benchmarks/voice_leaks.py single ../digits --installed`.
Keep recordings and transcripts outside the repository.

## Regression and stress checks

We kept these known samples separate from the new audio.

* On the previous 300 calls with selected caller turns transcribed, the
  session hid 634/651 details and changed 3/598 ordinary replies (0.502%).
  The previous release scored 626/651 and 5/598.
* On the overlapping 20 calls with both speakers transcribed, the session
  improved from 50/58 to 57/58 and false alarms fell from 6/344 to 1/344.
* On 4,200 additional supplied transcripts, the session hid 9,009/9,301
  details and flagged 768/58,012 ordinary replies.
* [Stress test](stress.py) passed 10,000 sessions on eight workers.
  Across 5,026 turns, median processing time was 0.122 ms and the 95th
  percentile was 0.271 ms locally. This excludes speech recognition.
* [Synthetic speech errors](stress_asr.py) covered 9,132 transcripts.
  All 8,974 positive cases were fully masked and all 158 controls unchanged.
  [Strict everyday checks](strict_everyday.py) fully masked 105/108
  sentences and changed 0/30 controls.
* [Python and browser comparison](parity.py) agreed on 11,397/11,397
  transcripts. Agreement between implementations can include shared misses.
