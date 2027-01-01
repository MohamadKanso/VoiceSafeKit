# Comparing transcript redaction

[Chart and table](https://mohamadkanso.github.io/VoiceSafeKit/benchmarks.html) · [Exact counts](../docs/benchmarks.csv) · [Scorer](compare.py)

We ran five local detectors on the same caller replies. Each got the original
text of one reply at a time. The extra VoiceSafeKit session row gets more input.
It follows the conversation from the start of each call, including the agent’s
questions. It has no access to future turns or labels.

## What counts

We used the supplied automatic transcripts from the official
[SpokenWOZ test set](https://huggingface.co/datasets/ssz1111/SpokenWOZ-Test-Text-Fixed).
Real speakers gave fictional details. Of 1,000 calls, 723 contained at least one
scorable detail. This is an existing project benchmark with known results.
It is not an independent evaluation.

* **Hidden** is the share of 2,220 labelled details that the [fragment check](spokenwoz.py)
  could find before masking and could no longer find afterwards. It checks
  digit triples, similar names, fragments of email usernames and licence plates,
  including spelled letters. A detail can count in several replies. The check
  can miss fragments or match unrelated words.
* **False alarms** are changes to any of 13,906 ordinary caller replies.
  The scorer excludes profile dialogue, recognisable profile values and common
  introductions. A date or other sensitive detail outside these labels can
  still count against a tool. The denominator stays fixed across category filters.

These results depend on the settings and how often speakers split details
across replies. They measure text only. See the [separate recording tests](RESULTS-0.9.0.md)
for new speech recognition outputs and audio checks.

## Settings

* VoiceSafeKit 0.9.0 uses spoken mode without intent findings for single
  replies. The session uses `agent_said` and `protect` in turn order.
* [Presidio Analyzer](https://github.com/data-privacy-stack/presidio) 2.2.366
  uses English with [spaCy en_core_web_lg 3.8.0](https://github.com/explosion/spacy-models/releases/tag/en_core_web_lg-3.8.0).
  We used this project’s [existing entity list](run.py) for people, dates,
  email, phone, cards, US identifiers, IBAN, IP and UK NHS numbers.
* [scrubadub](https://scrubadub.readthedocs.io/en/stable/usage.html) 2.0.1 uses
  the standard `en_US` detectors for credentials, cards, email, phone, Twitter
  handles, URLs and US social security numbers. This setup has no name model.
* [Mozilla Smart PII](https://huggingface.co/Mozilla/smart-pii-redactor-v1-onnx/tree/5febfa13dbaa8771072af90914fee0de8bbcf6b7)
  and [Piiranha](https://huggingface.co/onnx-community/piiranha-v1-detect-personal-information-ONNX/tree/888e40cc88efa70f39a47ce2d5ea789b5e997278)
  use their quantized ONNX token classifiers on CPU. We use the highest scoring
  label for each token and mask its character span if the label is in the
  [published selection](pii_models.py). We exclude generic place and organisation
  labels. Identical replies reuse a prediction. Batches contain up to 16 unique
  replies with no truncation. We did not add rules, tune thresholds or run
  other parts of vendor products.

The comparison merges overlapping spans and replaces each with the same
placeholder. Session placeholders are also converted to that marker.
No custom recognisers were added. Other settings can yield different results.

## Reproduce

Use Python 3.12 from the repository root. The optional packages are only
needed to rerun this comparison. Use test text only for this comparison.
The [SpokenWOZ authors](https://spokenwoz.github.io/) distribute the dataset
under [CC BY NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/).
Keep the transcripts outside the checkout.

```sh
python3.12 -m venv ../comparison
. ../comparison/bin/activate
python -m pip install presidio-analyzer==2.2.366 spacy==3.8.21 scrubadub==2.0.1 setuptools==80.10.2
python -m pip install https://github.com/explosion/spacy-models/releases/download/en_core_web_lg-3.8.0/en_core_web_lg-3.8.0-py3-none-any.whl
mkdir -p ../spokenwoz
curl -fL https://huggingface.co/datasets/ssz1111/SpokenWOZ-Test-Text-Fixed/resolve/main/data.json -o ../spokenwoz/data.json
python -m pip install tokenizers==0.23.3 onnxruntime==1.32.0 numpy==2.4.6
for name in moz pii; do
  if [ "$name" = moz ]; then
    model=Mozilla/smart-pii-redactor-v1-onnx/resolve/5febfa13dbaa8771072af90914fee0de8bbcf6b7
  else
    model=onnx-community/piiranha-v1-detect-personal-information-ONNX/resolve/888e40cc88efa70f39a47ce2d5ea789b5e997278
  fi
  mkdir -p "../models/$name"
  for file in tokenizer.json config.json onnx/model_quantized.onnx; do
    curl -fL "https://huggingface.co/$model/$file" -o "../models/$name/${file##*/}"
  done
done
export TZ=UTC0 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
python benchmarks/compare.py ../spokenwoz --models ../models > ../results.csv
diff -u docs/benchmarks.csv ../results.csv
```

Test text SHA256 is `96b6ff493a8294ffaf03021c024ef4aa2bfe92f980b84c029c81f2aa0f07f728`.
The CSV contains only aggregate counts. Plot positions use the original
fractions. The horizontal axis is logarithmic because the false alarm rates
span three orders of magnitude.
