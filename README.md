<p align="center">
  <img src="https://raw.githubusercontent.com/MohamadKanso/VoiceSafeKit/main/docs/assets/voicesafekit-cover.svg" alt="VoiceSafeKit" width="760">
</p>

<p align="center">
  <a href="https://github.com/MohamadKanso/VoiceSafeKit/actions/workflows/ci.yml"><img src="https://github.com/MohamadKanso/VoiceSafeKit/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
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

[SpokenWOZ](https://spokenwoz.github.io/) (NeurIPS 2023) has 1,000 recorded test calls:
people in Canada, Singapore, China and South Africa phoning a human agent and giving made-up
details from a profile card (name, phone number, a 16-digit ID number, email, number plate).
Every caller turn that gives one of those details is scored. It counts as protected only if
no piece of the value (any 3 digits in a row, 3 spelled letters, a name word) can be read
back after redaction. Call-aware redaction was tuned on 500 dev calls from the training
split; the test calls were scored once, at the end.

| Detector | Details protected | False alarms on ordinary caller turns |
|---|---:|---:|
| **VoiceSafeKit 0.7, call-aware** | **93%** (2,074/2,220) | **1.6%** (217/13,906) |
| VoiceSafeKit 0.7, one turn at a time (as 0.6) | 6% (127/2,220) | 0.2% (28/13,906) |
| Microsoft Presidio 2.2 | 47% (1,034/2,220) | 15.5% (2,151/13,906) |

| Detail | Turns | Call-aware | One turn at a time | Presidio |
|---|---:|---:|---:|---:|
| Phone number | 458 | 97% | 12% | 49% |
| ID number (16 digits) | 804 | 94% | 9% | 54% |
| Name | 830 | 92% | 0% | 44% |
| Email | 88 | 83% | 1% | 11% |
| Number plate | 40 | 95% | 0% | 20% |

Why one turn at a time fails: only 25 of the 1,262 phone and ID-number turns held the whole
number; the rest were chunks like "4 4 1 7." or "and 0 9 , 3.". Names and emails are
mostly spelled out ("h u g h"). Presidio catches about half, largely by tagging digit
chunks as dates and times, which is also where its false alarms come from.

The same calls through our own speech-to-text (faster-whisper `small.en` on the caller's
channel; the agent's words as the dataset wrote them, since an agent knows what it said):

| Detector | Details protected | False alarms (600-turn sample) |
|---|---:|---:|
| **VoiceSafeKit 0.7.1, call-aware** | **94%** (1,951/2,073) | **2.1%** (13/612) |
| VoiceSafeKit 0.7.1, one turn at a time | 15% (321/2,073) | 0.3% (2/612) |
| Microsoft Presidio 2.2 | 30% (615/2,073) | 16.0% (98/612) |

<sub>20 calls whose audio holds a different conversation from their transcript, and 4 mono
recordings with no separate caller channel, are left out. Full tables:
[`benchmarks/RESULTS-spokenwoz.md`](https://github.com/MohamadKanso/VoiceSafeKit/blob/main/benchmarks/RESULTS-spokenwoz.md).</sub>

What this does not show: the details are fake and read from a card, so callers may be more
careful than with their own. Misses are mostly very long spellings with words in between
("c for charlie r for roger ...") and "double" inside digit groups. SpokenWOZ is CC BY-NC
4.0, so no audio or text from it is in this repo; reproduce with
`python benchmarks/spokenwoz.py download DIR` and `python benchmarks/spokenwoz.py score DIR --presidio`.

### Everyday wording

One sentence at a time, with no call around it: "My PIN's 7392", "Code's 448 209", "Hi,
it's Sarah Collins". 138 sentences written without looking at the rules, 108 with a fake
detail and 30 without. 0.7.1 was tuned on a separate set; this one was scored once.

| Detector | Details protected | False alarms |
|---|---:|---:|
| **VoiceSafeKit 0.7.1** | **84%** (91/108) | **0%** (0/30) |
| VoiceSafeKit 0.7.0 | 68% (73/108) | 0% (0/30) |
| Microsoft Presidio 2.2 | 65% (70/108) | 43% (13/30) |

Every card, phone number, email and passport was caught. Still weak: names with no cue
("Siobhan O'Sullivan, that's me") and dates with no birth word. Full table:
[`benchmarks/RESULTS-everyday.md`](https://github.com/MohamadKanso/VoiceSafeKit/blob/main/benchmarks/RESULTS-everyday.md);
rerun with `python benchmarks/everyday.py --presidio`.

### Computer voices

**Held-out TTS speech.** New scripts read aloud by a British TTS
voice (`Daniel`), transcribed by faster-whisper `small.en`, frozen before any 0.6 change
and never used for tuning. A sample counts as protected only if the value can't be
recovered from the redacted transcript.

| Detector | PII protected (not leaked) | False alarms on no-PII |
|---|---:|---:|
| **VoiceSafeKit 0.7.1** | **99%** (107/108) | **2%** (1/40) |
| VoiceSafeKit 0.7.0 (same as 0.6) | 98% (106/108) | 2% (1/40) |
| VoiceSafeKit 0.5 | 94% (102/108) | 2% (1/40) |
| VoiceSafeKit 0.7.1, spoken mode off | 88% (95/108) | 2% (1/40) |
| Microsoft Presidio 2.2 | 65% (70/108) | 42% (17/40) |

The three 0.7.0 failures are published in
[#9](https://github.com/MohamadKanso/VoiceSafeKit/issues/9): a PIN Whisper wrote as money
(`$4,990`), a comma before the birth year, and a mangled date read as a phone number.
0.7.1 fixes the comma, so that one is no longer unseen.

<details>
<summary>First real-speech set (Samantha voice, Whisper base.en)</summary>

v0.5 protected 101/108 on this set. Its 7 misses (comma-split digit groups, `SSN609507896`,
digits written as decimals, "fin" for PIN) were fixed in 0.6
([#6](https://github.com/MohamadKanso/VoiceSafeKit/issues/6)), so 0.6 now scores 108/108
here. Because the fixes were written against these misses, this set is no longer held out.
Presidio: 79/108, 17/40 false alarms.

</details>

**SpokenPII (synthetic).** 540 labelled sentences, the same values written two ways, plus
40 tricky no-PII requests ("emergency fund", "call Sue", "twenty five minutes"). A span
counts as protected only if at least 90% of it is masked.

| Detector | Written PII protected | Spoken PII protected | False alarms on no-PII | Median latency |
|---|---:|---:|---:|---:|
| **VoiceSafeKit 0.7** | **100%** | **100%** | **0%** | **0.07 ms** |
| VoiceSafeKit 0.7, spoken mode off | 100% | 11% | 0% | 0.04 ms |
| Microsoft Presidio 2.2 (spaCy `en_core_web_lg`) | 86% | 21% | 45% | ~3 ms |

Spoken PII protected, by type:

| Type | VoiceSafeKit | Presidio |
|---|---:|---:|
| Card number | 100% | 0% |
| SSN | 100% | 3% |
| Phone | 100% | 0% |
| Email | 100% | 0% |
| PIN | 100% | 13% |
| One-time code | 100% | 3% |
| Passport | 100% | 0% |
| Date of birth | 100% | 77% |
| Name | 100% | 97% |

**Read these numbers honestly.** I wrote the synthetic set and the detector, so 100% there
mostly shows the templates are covered; the real phone calls are the fairest test. Presidio is a
general-purpose tool configured with its defaults, not tuned for speech. Its false alarms
are mostly `DATE_TIME` and `PERSON` hits on ordinary requests. Reproduce everything with
`python benchmarks/run.py --presidio` and
`python benchmarks/asr.py score --presidio --data benchmarks/data/spokenpii-asr-heldout.jsonl`.
Better still, add transcripts from your own STT engine.

**Add your own voice.** SpokenPII-Human is 44 lines of fake personal data in natural
phrasing, to read in one take on a phone: [the script](https://github.com/MohamadKanso/VoiceSafeKit/blob/main/benchmarks/human/SCRIPT.md).
Recordings in any accent are welcome. Open an issue and we'll arrange how to send it; only
the transcript is published, never the audio.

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

The same value gets the same placeholder for the whole conversation, whether it was
spoken or written. **Passwords, PINs, CVVs, one-time codes and API keys are never stored,**
so the model can't make the voice read them back.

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
- **Fail toward privacy.** Credentials are never stored, blocked turns never reach the model.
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
