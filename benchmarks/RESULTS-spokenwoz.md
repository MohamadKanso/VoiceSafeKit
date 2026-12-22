# SpokenWOZ: real phone calls

Produced by `benchmarks/spokenwoz.py` on 19 December 2026 with VoiceSafeKit 0.7.1 and
Microsoft Presidio 2.2 (spaCy `en_core_web_lg`). SpokenWOZ is CC BY-NC 4.0, so only scores
are kept here, no transcripts.

## Test calls, the dataset's own speech-to-text (scored once, after tuning)

`python benchmarks/spokenwoz.py score DIR --presidio`

SpokenWOZ test split: 2220 caller turns carrying personal details from 723 real phone calls, plus 13906 ordinary caller turns; the dataset's own ASR transcripts.

| Detector | Personal details protected | Whole numbers in one turn | False alarms on ordinary turns |
|---|---:|---:|---:|
| VoiceSafeKit 0.7.1, call-aware | 93% (2074/2220) | 24/25 | 1.6% (217/13906) |
| VoiceSafeKit 0.7.1, one turn at a time | 6% (127/2220) | 17/25 | 0.2% (28/13906) |
| Microsoft Presidio | 47% (1034/2220) | 10/25 | 15.5% (2151/13906) |

| Type | Turns | VoiceSafeKit 0.7.1, call-aware | VoiceSafeKit 0.7.1, one turn at a time | Microsoft Presidio |
|---|---:|---:|---:|---:|
| phone | 458 | 97% | 12% | 49% |
| id number (16 digits) | 804 | 94% | 9% | 54% |
| name | 830 | 92% | 0% | 44% |
| email | 88 | 83% | 1% | 11% |
| number plate | 40 | 95% | 0% | 20% |

## Test calls, faster-whisper `small.en` on the caller channel

`python benchmarks/spokenwoz.py transcribe DIR` then `score DIR --asr whisper --presidio`.
Every caller turn that gives a detail is transcribed, plus an evenly spread sample of 600
ordinary caller turns. The agent's words stay as the dataset wrote them (a voice agent
knows its own words). Caller turns that were not transcribed keep the dataset's text so
the call still moves along; they are not scored.

SpokenWOZ test split: 2073 caller turns carrying personal details from 647 real phone calls, plus 612 ordinary caller turns; faster-whisper on the real audio (20 calls left out because their audio is a different conversation from their transcript).

| Detector | Personal details protected | Whole numbers in one turn | False alarms on ordinary turns |
|---|---:|---:|---:|
| VoiceSafeKit 0.7.1, call-aware | 94% (1951/2073) | 21/21 | 2.1% (13/612) |
| VoiceSafeKit 0.7.1, one turn at a time | 15% (321/2073) | 16/21 | 0.3% (2/612) |
| Microsoft Presidio | 30% (615/2073) | 16/21 | 16.0% (98/612) |

| Type | Turns | VoiceSafeKit 0.7.1, call-aware | VoiceSafeKit 0.7.1, one turn at a time | Microsoft Presidio |
|---|---:|---:|---:|---:|
| phone | 412 | 96% | 7% | 19% |
| id number (16 digits) | 701 | 93% | 5% | 27% |
| name | 850 | 95% | 30% | 40% |
| email | 88 | 89% | 8% | 9% |
| number plate | 22 | 91% | 0% | 5% |

## Dev calls (tuning set)

`python benchmarks/spokenwoz.py score DIR --dev`: 500 calls from the training split, the
only calls looked at while building call-aware redaction.

SpokenWOZ 500 dev calls: 1136 caller turns carrying personal details from 371 real phone calls, plus 7172 ordinary caller turns; the dataset's own ASR transcripts.

| Detector | Personal details protected | Whole numbers in one turn | False alarms on ordinary turns |
|---|---:|---:|---:|
| VoiceSafeKit 0.7.1, call-aware | 94% (1063/1136) | 12/12 | 1.3% (94/7172) |
| VoiceSafeKit 0.7.1, one turn at a time | 7% (82/1136) | 7/12 | 0.1% (8/7172) |

| Type | Turns | VoiceSafeKit 0.7.1, call-aware | VoiceSafeKit 0.7.1, one turn at a time |
|---|---:|---:|---:|
| phone | 226 | 93% | 9% |
| id number (16 digits) | 439 | 98% | 14% |
| name | 413 | 90% | 0% |
| email | 36 | 92% | 3% |
| number plate | 22 | 86% | 0% |

## Reading these numbers

Why one turn at a time fails: only 25 of the 1,262 phone and ID-number turns held the whole
number; the rest were chunks like "4 4 1 7." or "and 0 9 , 3.". Names and emails are
mostly spelled out ("h u g h"). Presidio catches about half, largely by tagging digit
chunks as dates and times, which is also where its false alarms come from.

What this does not show: the details are fake and read from a card, so callers may be more
careful than with their own. Misses are mostly very long spellings with words in between
("c for charlie r for roger ...") and "double" inside digit groups. SpokenWOZ is CC BY-NC
4.0, so no audio or text from it is in this repo; reproduce with
`python benchmarks/spokenwoz.py download DIR` and `python benchmarks/spokenwoz.py score DIR --presidio`.
