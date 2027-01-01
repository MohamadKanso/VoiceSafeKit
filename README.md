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

On 1,000 SpokenWOZ call transcripts, the Python session hid **2,158 of 2,220**
scored details (97.2%) and flagged 192 of 13,906 ordinary replies (1.38%).
Checking each reply alone hid 77.3% with 0.78% false alarms.

The browser checks one transcript at a time. Review the text and listen before
sharing. [See the recording tests](https://github.com/MohamadKanso/VoiceSafeKit/blob/main/benchmarks/RESULTS-0.9.0.md).

[Benchmarks](https://mohamadkanso.github.io/VoiceSafeKit/benchmarks.html) · [Report a miss with fake data](https://github.com/MohamadKanso/VoiceSafeKit/issues/new?template=missed_spoken_pii.yml) · [Changelog](https://github.com/MohamadKanso/VoiceSafeKit/blob/main/CHANGELOG.md) · [MIT licence](https://github.com/MohamadKanso/VoiceSafeKit/blob/main/LICENSE)
