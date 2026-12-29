# Everyday wording with complete masking

VoiceSafeKit 0.8.0 covered all annotated details in **105 of 108** sentences,
up from **81 of 108** with 0.7.3. Both versions left all 30 control sentences
alone. The two runs used the same original sentences and the same annotations.

| Version | Fully masked sentences | Fully masked excerpts | Control sentences with false alarms |
|---|---:|---:|---:|
| 0.7.3 | 81/108 (75.0%) | 91/122 | 0/30 |
| 0.8.0 | 105/108 (97.2%) | 119/122 | 0/30 |

## What counts

[Everyday wording](data/everyday.jsonl) is a development set with fake details.
The detector has seen examples from this set during development. This comparison
measures progress on known cases. It cannot predict performance on new calls.

[The annotations](data/everyday-spans.json) list exact excerpts in speaking order.
They include full names with accents and surname particles, complete dates, grouped
numbers, repeated fragments, corrections, expiries and phone extensions. An empty
list marks a control. Each sentence is checked independently with no call context.

The scorer checks the original character offsets. Every character of each excerpt
must fall inside a privacy finding, including internal spaces and punctuation.
A sentence passes only when every excerpt passes. The score allows a larger span
or a different detector label if it hides the full value. It measures coverage.
It does not measure classification accuracy or excess redaction on positive rows.
The earlier [everyday scorer](everyday.py) searches for evidence of the principal
detail remaining in the redacted text and can miss secondary details.

## What remained visible in 0.8.0

| Source ID | Detail still visible |
|---|---|
| b-022 | Name spoken separately before the email address |
| b-074 | Date without a birth cue |
| b-081 | First three passport digits repeated in words |

## Reproduce

From the root of a 0.8.0 checkout, point the scorer at a separate checkout of
the v0.7.3 tag for the first run. Both runs use this checkout's data and scorer.

```bash
python3 benchmarks/strict_everyday.py --source ../baseline073
python3 benchmarks/strict_everyday.py
```
