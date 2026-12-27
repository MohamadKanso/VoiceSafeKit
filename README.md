<p align="center">
  <img src="https://raw.githubusercontent.com/MohamadKanso/VoiceSafeKit/main/docs/assets/voicesafekit-cover.svg" alt="VoiceSafeKit" width="760">
</p>

<p align="center">
  <a href="https://github.com/MohamadKanso/VoiceSafeKit/actions/workflows/ci.yml"><img src="https://github.com/MohamadKanso/VoiceSafeKit/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://pypi.org/project/voicesafekit/"><img src="https://img.shields.io/pypi/v/voicesafekit?color=00ff84" alt="PyPI version"></a>
  <img src="https://img.shields.io/badge/dependencies-0-00ff84" alt="Zero dependencies">
  <img src="https://img.shields.io/badge/python-3.10%E2%80%933.13-00ff84" alt="Python 3.10-3.13">
  <img src="https://img.shields.io/badge/license-MIT-00ff84" alt="MIT">
</p>

<p align="center">
  <a href="https://mohamadkanso.github.io/VoiceSafeKit/"><strong>Try it in your browser</strong></a>
  ·
  <a href="#spokenpii-benchmark"><strong>Benchmark</strong></a>
  ·
  <a href="#pipecat">Pipecat</a>
  ·
  <a href="#livekit-agents">LiveKit</a>
  ·
  <a href="#open-webui">Open WebUI</a>
  ·
  <a href="#litellm">LiteLLM</a>
  ·
  <a href="#bleep-the-recording-not-just-the-transcript">Audio</a>
  ·
  <a href="https://github.com/MohamadKanso/VoiceSafeKit/blob/main/CHANGELOG.md">Changelog</a>
</p>

# VoiceSafeKit

**Your voice agent is sending card numbers to the LLM, and your PII filter can't see them.**

<p align="center">
  <img src="https://raw.githubusercontent.com/MohamadKanso/VoiceSafeKit/main/docs/assets/demo.gif" alt="A spoken card number and email are recorded in the browser, transcribed by Whisper on-device, and both are flagged for redaction" width="860">
  <br>
  <sub>A voice says a card number and an email into the <a href="https://mohamadkanso.github.io/VoiceSafeKit/">live app</a>. Whisper runs on-device and both are caught. Recording sped up 5×.</sub>
</p>

Speech-to-text writes what people *say*, not what they *mean*:

```text
my card is four two four two four two four two four two four two four two four two
email me at alex dot rivera at gmail dot com
call me on oh seven seven double oh nine double oh one two three
```

Regex filters and NER models (Presidio, most guardrail libraries) are built for written
text, so they pass all three straight through. VoiceSafeKit reads speech the way STT
writes it, redacts the sensitive parts, and gives the values back when the agent needs
to say them.

And on a real call, people rarely say a detail in one go:

```text
Agent  : Can I take your phone number?
Caller : sure, it's 5 6 1.          ->  sure, it's [PHONE_1].
Agent  : 5 6 1.
Caller : 9 1 6.                     ->  [PHONE_2].
Caller : 4 4 0 2.                   ->  [PHONE_3].
```

A filter that checks one turn at a time sees "9 1 6." and lets it through. On 723 recorded
phone calls that missed 94% of the personal details callers gave. VoiceSafeKit 0.7 is
**call-aware**: it hears what the agent asked for and reads the caller's next turns as that
detail. It protects **93%** of them ([benchmark](#real-phone-calls)). It can also bleep them out of the call recording. Zero dependencies, about
0.06 ms per utterance, and drop-ins for **Pipecat**, **LiveKit Agents**, **Open WebUI** and
**LiteLLM**.

```text
User says    : Hi, my name is Alex Rivera. My card number is four two four two four two four two
               four two four two four two four two and my email is alex dot rivera at gmail dot com.
LLM receives : Hi, my name is [NAME_1]. My card number is [CARD_1] and my email is [EMAIL_1].
TTS says     : Thanks Alex Rivera. I'll send the receipt to alex dot rivera at gmail dot com.
```

<sub>Output of `examples/pipecat/offline_demo.py`, which runs without API keys.</sub>

## Install

```bash
pip install voicesafekit
# extras: [pipecat] [livekit] [openwebui] [litellm] [audio] [crypto]
```

```bash
echo "my pin is four eight two one" | voicesafekit redact
# my pin is [PIN removed]
```

## See it

Spoken PII caught in the [live app](https://mohamadkanso.github.io/VoiceSafeKit/), with no
digits or @ signs anywhere in the transcript:

<p align="center">
  <img src="https://raw.githubusercontent.com/MohamadKanso/VoiceSafeKit/main/docs/assets/screenshot-1-transcript.png" alt="Capture and Check panels: a spoken card number, email and one-time code are each flagged and marked caught in spoken form" width="900">
</p>

<table>
  <tr>
    <td width="50%"><img src="https://raw.githubusercontent.com/MohamadKanso/VoiceSafeKit/main/docs/assets/screenshot-2-risks.png" alt="Inspect tab highlighting the spoken name, card number, email and code in the original transcript"></td>
    <td width="50%"><img src="https://raw.githubusercontent.com/MohamadKanso/VoiceSafeKit/main/docs/assets/screenshot-3-protect.png" alt="Protect panel with the safe transcript and guidance for the assistant"></td>
  </tr>
  <tr>
    <td><sub>Inspect: the exact spoken words that were flagged.</sub></td>
    <td><sub>Protect: the safe transcript and guidance for the assistant.</sub></td>
  </tr>
</table>

<p align="center">
  <img src="https://raw.githubusercontent.com/MohamadKanso/VoiceSafeKit/main/docs/assets/screenshot-4-spoken-vs-text.png" alt="Table comparing a text-only filter, which marks spoken PII as SAFE, with VoiceSafeKit, which redacts it" width="900">
</p>

## SpokenPII benchmark

No public benchmark measures PII *as speech-to-text writes it*, so this repo ships one.

### Real phone calls

The fairest test: 723 recorded calls from [SpokenWOZ](https://spokenwoz.github.io/)
(NeurIPS 2023), where people phone a human agent and give made-up details from a card. A
detail counts as protected only if no piece of it can be read back. The test calls were
scored once, after tuning on separate calls.

| Detector | Details protected | False alarms on ordinary caller turns |
|---|---:|---:|
| **VoiceSafeKit 0.7.1, call-aware** | **93%** (2,074/2,220) | **1.6%** (217/13,906) |
| VoiceSafeKit 0.7.1, one turn at a time | 6% (127/2,220) | 0.2% (28/13,906) |
| Microsoft Presidio 2.2 | 47% (1,034/2,220) | 15.5% (2,151/13,906) |

One turn at a time fails because callers give numbers in chunks ("4 4 1 7.") and spell out
names ("h u g h"). So [tell the session what the agent said](#on-a-call-tell-the-session-what-the-agent-said).

### Every other test

| Test | VoiceSafeKit 0.7.1 | Presidio 2.2 | Full results |
|---|---:|---:|---|
| The same calls through our own Whisper | **94%** | 30% | [spokenwoz](https://github.com/MohamadKanso/VoiceSafeKit/blob/main/benchmarks/RESULTS-spokenwoz.md) |
| Everyday wording, one sentence at a time | **84%** | 65% | [everyday](https://github.com/MohamadKanso/VoiceSafeKit/blob/main/benchmarks/RESULTS-everyday.md) |
| Computer voice read aloud, then Whisper | **99%** | 65% | [asr-heldout](https://github.com/MohamadKanso/VoiceSafeKit/blob/main/benchmarks/RESULTS-asr-heldout.md) |
| Synthetic sentences, spoken form | **100%** | 21% | [synthetic](https://github.com/MohamadKanso/VoiceSafeKit/blob/main/benchmarks/RESULTS.md) |

False alarms, in the same order: VoiceSafeKit 2.1%, 0%, 2% and 0%; Presidio 16%, 43%, 42%
and 45%.

**Read these numbers honestly.** I wrote the synthetic set and the detector, so 100% there
mostly shows the templates are covered. The callers' details are fake and read from a card,
so people may be more careful than with their own. Presidio is a general-purpose tool on its
default settings, not tuned for speech. Still weak: very long spellings, names with no cue
("Siobhan O'Sullivan, that's me") and dates with no birth word.

[How each test is scored and how to rerun it](https://github.com/MohamadKanso/VoiceSafeKit/blob/main/benchmarks/README.md). Transcripts from your own STT
engine are welcome, and so is [your voice](https://github.com/MohamadKanso/VoiceSafeKit/blob/main/benchmarks/human/SCRIPT.md): 44 lines of fake details to
read in one take. Only the transcript is published, never the audio.

## What it catches

| Category | Detectors |
|---|---|
| Spoken forms | digits as words, "oh" / "double" / "triple", "plus four four", tens and hundreds, spoken emails, spoken dates |
| Payment | card number (Luhn + context), partial card ("ends in 4821"), CVV, PIN, IBAN (mod-97) |
| Identity | SSN (with or without dashes), passport, UK National Insurance, date of birth, self-introduced name |
| Contact | email, phone, street address, UK postcode, IP address |
| Credentials | passwords and secrets in speech, one-time / verification codes, API keys (OpenAI, AWS, GitHub, Slack, Google) |
| Safety signals | emergency, emotional distress, coercion, medical / legal / financial advice requests |

Every result has a `decision` (`SAFE`, `REDACT`, `REVIEW`, `BLOCK`), a 0-100 `score`,
per-finding `confidence` and `spoken` flags, a `safe_transcript`, a `redaction_map` and
plain-English `assistant_guidance`.

## Python API

```python
from voicesafekit import analyze_transcript

result = analyze_transcript("my social is four seven one, five five, eight eight four three")
result.decision            # "BLOCK"
result.safe_transcript     # "my social is [SSN removed]"
result.findings[0].spoken  # True
```

### Reversible placeholders

Plain redaction breaks agents that need to say "I've sent it to your email". A
`PrivacySession` swaps values for placeholders, keeps the map in memory, and restores
them in the reply, including streamed tokens:

```python
from voicesafekit import PrivacySession

session = PrivacySession()
safe = session.protect("email me at alex dot rivera at gmail dot com")
safe.text                       # "email me at [EMAIL_1]"
reply = llm(safe.text)          # "Done, I've emailed [EMAIL_1]."
session.restore(reply)          # "Done, I've emailed alex dot rivera at gmail dot com."

stream = session.stream()       # for token streams: "[EMA" + "IL_1]" restores correctly
```

Restorable details keep their placeholders across turns. For example, "alex dot rivera
at gmail dot com" and `alex.rivera@gmail.com` share a placeholder. The address
`alex-rivera@gmail.com` gets a different one.

**By default, the session keeps no credential values.** Each password, PIN, CVV,
one-time code or API key gets a fresh placeholder, even if repeated. Only
`restore_credentials=True` enables credential storage and restoration. The returned
`safe.original` still contains the input, so pass only `safe.text` to the model after
checking `safe.blocked`.

### On a call: tell the session what the agent said

```python
session = PrivacySession()
session.agent_said("Can I take your phone number?")
session.protect("sure, it's 5 6 1.").text   # "sure, it's [PHONE_1]."
session.agent_said("5 6 1, okay.")
session.protect("9 1 6.").text              # "[PHONE_2]."
session.protect("yes that's right.").text   # unchanged
```

When the agent asks for a detail (phone, email, name, address, postcode, date of birth,
card, ID or passport number, number plate, PIN, code), the caller's next turns are read as
that detail: digits, spelled letters ("h u g h"), "k for kitty", unknown words in a short
answer. The request ends when the caller stops giving pieces or the agent moves on ("anything
else?"). Times and amounts ("7 pm", "2 people") are left alone. The Pipecat, LiveKit, Open
WebUI and LiteLLM integrations pass the agent's words for you. `PrivacySession(call_aware=False)`
turns it off; `analyze_transcript(text, expect="phone")` sets it by hand.

## Pipecat

```python
from voicesafekit.integrations.pipecat import voicesafe_processors

guard_in, restore_out, guard_context = voicesafe_processors()

pipeline = Pipeline([
    transport.input(), stt,
    guard_in,             # spoken PII -> [CARD_1], [EMAIL_1] before the LLM
    user_aggregator, llm,
    restore_out,          # real values back for the voice only
    tts, transport.output(),
    guard_context,        # stored assistant replies keep the placeholders
    assistant_aggregator,
])

@guard_in.event_handler("on_block")
async def on_block(processor, protected):
    ...  # emergencies, government IDs, CVVs: never forwarded, refusal is spoken
```

The output processor also passes the agent's words (LLM text and `TTSSpeakFrame`s) to the
session, so call-aware redaction works with no extra code.

Many STT services send several final transcriptions per turn. When one ends mid-number near
a sensitive word ("my card number is four two four two"), the processor holds it for up to
0.8 s and merges it with the next, so a card number split across frames is still caught.

## LiveKit Agents

```python
from voicesafekit.integrations.livekit import VoiceSafeAgent

class Assistant(VoiceSafeAgent):          # instead of Agent
    def __init__(self):
        super().__init__(instructions="You are a helpful voice assistant.")
```

`VoiceSafeAgent` protects each user turn in `on_user_turn_completed`, restores values in
`tts_node` (and notes what the agent asked for there, for call-aware redaction), and stops
blocked turns. `VoiceSafeRedactor().redact(text)` is a stateless,
idempotent redactor for transcript and log hooks. Full example: `examples/livekit/agent.py`.

## Open WebUI

A Filter Function: **Admin Panel > Functions > + > paste
[`examples/openwebui/voicesafekit_filter.py`](https://github.com/MohamadKanso/VoiceSafeKit/blob/main/examples/openwebui/voicesafekit_filter.py) > Save**,
then enable it. It installs VoiceSafeKit through its `requirements:` line.

- Every user message is protected before the model sees it ("my card is four two four
  two ..." becomes "my card is [CARD_1]"), and real values come back in the reply on the
  user's own screen, streamed or not.
- Call-aware: when the assistant's last message asked for a detail, the next user message
  is read as that detail, so "9 1 6" after "what's your phone number?" is caught.
- Placeholders stay consistent per chat and per user. A new message carrying a government
  ID, card security code or emergency is stopped with a clear message (valve
  `block_on_critical`).
- Valves: `spoken`, `block_on_critical`, `restore_in_output`, `max_chats`, `priority`.

Open WebUI's background tasks (title, tags, follow-ups, autocomplete) call the task model
directly and skip filters, so turn them off or use a local task model for full privacy.
Built against Open WebUI 0.13 and tested with the request shapes from its source.

## LiteLLM

A custom guardrail for the LiteLLM proxy, so every app behind it gets the same protection:

```yaml
guardrails:
  - guardrail_name: voicesafekit
    litellm_params:
      guardrail: voicesafekit.integrations.litellm.VoiceSafeGuardrail
      mode: [pre_call, post_call]   # redact before the model, restore after (streaming too)
      default_on: true
      block_on_critical: true       # HTTP 400 for government IDs, CVVs, emergencies
```

```bash
pip install "voicesafekit[litellm]"
litellm --config config.yaml
```

The assistant's earlier messages in the request are read too, so a number given in pieces
after "what's your phone number?" is caught (call-aware). Tested on a running LiteLLM 1.108 proxy: the upstream model received `my card is [CARD_1]`,
the client got the real values back (normal and streamed), and an SSN request returned
HTTP 400 without reaching the model. See [`examples/litellm/`](https://github.com/MohamadKanso/VoiceSafeKit/tree/main/examples/litellm/).

## Bleep the recording, not just the transcript

Redacting the transcript still leaves the card number in the call recording. VoiceSafeKit
bleeps it out of the audio too, locally and for free, with standard-library code once you
have word timestamps.

```bash
pip install "voicesafekit[audio]"           # adds faster-whisper for word timestamps
voicesafekit bleep call.wav -o call.bleeped.wav
# Hi, my name is [name removed], my card number is [payment number removed] and my pin is [PIN removed].
#
# Bleeped 3 span(s) -> call.bleeped.wav
#   00:00.950 - 00:01.870  Person name
#   00:02.990 - 00:07.330  Payment card-like number
#   00:07.730 - 00:08.850  PIN
```

Already have word timings from Deepgram, Whisper or WhisperX? Pass them and no extras are
needed:

```python
from voicesafekit.audio import bleep_wav, redact_audio_spans, words_from_deepgram

redaction = redact_audio_spans(words_from_deepgram(response))   # PII -> time spans
bleep_wav("call.wav", "call.bleeped.wav", redaction)            # or mode="silence"
```

Checked end to end: transcribing the bleeped file with Whisper finds no card or PIN digits,
while the rest of the sentence still comes through. PCM WAV (8/16/24/32-bit, any channel count), streamed in
chunks; every sample outside the spans is copied byte for byte.

## OpenVoiceOS

```python
from voicesafekit.integrations.openvoiceos import protect_utterance

result = protect_utterance(utterance)
if result.should_continue:
    send_to_llm(result.safe_transcript)
```

## CLI

```bash
voicesafekit check examples/transcripts/identity_theft.txt --pretty
voicesafekit redact --placeholders < transcript.txt
voicesafekit conversation turn1.txt turn2.txt --pretty
voicesafekit bleep call.wav -o call.bleeped.wav            # needs [audio] or --words
voicesafekit check transcript.txt --out result.enc.json   # AES-256-GCM, needs [crypto]
```

## Browser app

The [live app](https://mohamadkanso.github.io/VoiceSafeKit/) records your voice,
transcribes it with Whisper on your device and runs the same rules in the browser. No
server and no API key, and nothing leaves the page. Say a card number out loud and watch
it disappear.

```bash
python3 -m http.server 8124 --directory docs   # run it locally
```

## Design principles

- **Speech first.** Rules run on what STT actually produces, not on tidy written text.
- **Local and tiny.** Pure Python, no dependencies, no network, no model download.
- **Auditable.** Every finding has a confidence score and maps to exact spans.
- **Fail toward privacy.** Sessions exclude credentials by default. Check `blocked` before forwarding a turn.
- **Honest scope.** It is a fast first layer, not a full privacy programme or a
  compliance certification. Pair it with your own review for PCI DSS, HIPAA or GDPR work.

## Contributing

The most valuable contribution is a transcript your STT engine produced that VoiceSafeKit
missed (fake data only). Use the
[Missed spoken PII](https://github.com/MohamadKanso/VoiceSafeKit/issues/new?template=missed_spoken_pii.yml)
template. See [CONTRIBUTING.md](https://github.com/MohamadKanso/VoiceSafeKit/blob/main/CONTRIBUTING.md) and the [roadmap](https://github.com/MohamadKanso/VoiceSafeKit/blob/main/ROADMAP.md).

```bash
pip install -e ".[dev]" && pytest && python benchmarks/run.py
```

## License

MIT. See [LICENSE](https://github.com/MohamadKanso/VoiceSafeKit/blob/main/LICENSE). Not legal, medical or security advice.
