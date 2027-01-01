# VoiceSafeKit

Mask names, card numbers, emails and other private details in transcripts and recordings.
It recognises spoken forms like “four two” and “alex at example dot com”.

[Try it in your browser](https://mohamadkanso.github.io/VoiceSafeKit/) · [Python and CLI guide](https://github.com/MohamadKanso/VoiceSafeKit/blob/main/examples/README.md) · [Integrations](https://github.com/MohamadKanso/VoiceSafeKit/blob/main/examples/integrations/README.md)

## Quick start

The core runs offline on Python 3.10+ with no dependencies.

```bash
pip install voicesafekit
voicesafekit call --demo
```

```python
from voicesafekit import PrivacySession

call = PrivacySession()
call.agent_said("Can I have your phone number?")
reply = call.protect("5 6 1.")
print(reply.decision, reply.text)  # REDACT [PHONE_1].
```

Use a new session for each call. The question helps VoiceSafeKit recognise short answers.
Check the decision before sending text to a model. Keep `REVIEW` and `BLOCK` turns local.

## Accuracy

On transcripts from 723 SpokenWOZ calls, the Python session masked **2,147 of 2,220**
scored details (96.7%). It missed 73. The browser checks one transcript at a time.
Review the text and listen to edited audio before sharing.

[How we tested](https://github.com/MohamadKanso/VoiceSafeKit/blob/main/benchmarks/RESULTS-0.8.3.md) · [Report a miss with fake data](https://github.com/MohamadKanso/VoiceSafeKit/issues/new?template=missed_spoken_pii.yml) · [Changelog](https://github.com/MohamadKanso/VoiceSafeKit/blob/main/CHANGELOG.md) · [MIT licence](https://github.com/MohamadKanso/VoiceSafeKit/blob/main/LICENSE)
