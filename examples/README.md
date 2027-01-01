# VoiceSafeKit guide

[Calls](#calls) · [Python](#python) · [Audio](#audio) · [Browser](#browser) · [CLI](#cli) · [Integrations](integrations/README.md)

Install the offline core with `pip install voicesafekit` on Python 3.10 or later.

## Calls

Use `voicesafekit call --demo` to try a conversation. For your own call, put one turn per
line in a UTF-8 file. Use `Agent:` and `Caller:` or `Assistant:` and `User:`. `Customer:` also works.

```text
Agent: Can I have your phone number?
Caller: 5 6 1.
Caller: 9 1 6.
```

```bash
voicesafekit call call.txt
voicesafekit call call.txt --jsonl --summary > review.jsonl
```

Use a separate input for each call. The summary goes to stderr. A blocked turn becomes
`[TURN_BLOCKED]`. Exit code 1 means a turn was blocked. Code 2 means the input failed
and output may be incomplete.

In Python, pass pairs of speakers and text to `redact_call`. It starts a session for each
call and returns the speaker, decision, masked text and finding types without the original values.

```python
from voicesafekit import redact_call

turns = [("agent", "Can I have your phone number?"), ("caller", "5 6 1.")]
for turn in redact_call(turns):
    print(turn.speaker, turn.decision, turn.text)
# agent SAFE Can I have your phone number?
# caller REDACT [PHONE_1].
```

## Python

For a single message, use `analyze_transcript`.

```python
from voicesafekit import analyze_transcript

result = analyze_transcript("my pin is four eight two one")
print(result.safe_transcript)  # my pin is [PIN removed]
print(result.decision)         # REVIEW
```

VoiceSafeKit checks contact details, payment information, IDs, dates of birth and
credentials. It also flags safety concerns such as coercion or emergencies.
Each result includes a risk score, findings with text positions and confidence,
a redaction map and guidance for the assistant.

| Decision | What to do |
| --- | --- |
| `SAFE` | Check for anything the detector missed. |
| `REDACT` | Use only the masked text. |
| `REVIEW` | Hold the message for review. |
| `BLOCK` | Stop the turn and follow your safety policy. |

A safety warning can leave words in the output. Check the decision even when the
text looks clean. Keep the original text and redaction map private.

### Live conversations

Start a new `PrivacySession` for each caller. Pass each assistant reply to
`agent_said` so the next answer has context. The browser checks each message separately.

```python
from voicesafekit import PrivacySession

session = PrivacySession()
session.agent_said("Can I have your phone number?")
print(session.protect("5 6 1.").text)  # [PHONE_1].
print(session.protect("9 1 6.").text)  # [PHONE_2].
```

For a reply, restore allowed values on your device. The session keeps matching values
under the same placeholder. Use `session.stream()` if tokens arrive in pieces.

```python
session = PrivacySession()
message = session.protect("email me at alex dot rivera at example dot com")
if message.decision in {"SAFE", "REDACT"}:
    print(message.text)  # email me at [EMAIL_1]
    print(session.restore("Thanks, I have [EMAIL_1]."))
```

By default the session does not store PINs, passwords or other credentials for
restoration. Setting `restore_credentials=True` changes that behaviour. The returned
`message.original` still contains the raw input. Keep it out of logs and prompts.

Short spoken answers can produce a `[DETAIL_1]` placeholder when the type is
unclear. These fragments stay hidden even with credential restoration enabled.

## Audio

```bash
pip install "voicesafekit[audio]"
voicesafekit bleep call.wav -o call.bleeped.wav
```

The audio extra uses faster-whisper for word timings. If you already have timings,
use `--words` or pass them to Python without installing the extra.

```python
from voicesafekit.audio import bleep_wav, redact_audio_spans, words_from_deepgram

# response is the transcript returned by Deepgram.
spans = redact_audio_spans(words_from_deepgram(response))
bleep_wav("call.wav", "edited.wav", spans, mode="silence")
```

The default mask starts 0.55 seconds early and ends 0.45 seconds late. Overlapping
masks merge. Use `--padding 0.6` for equal margins or `padding=0` in Python for exact
word boundaries. The writer supports 8, 16, 24 and 32 bit PCM WAV files on any number
of channels. It keeps the audio outside each mask unchanged.

For a clip that contains **only a private answer**, mask the entire file to
cover any dropped words or timing errors.

```python
from voicesafekit.audio import bleep_file

result = bleep_file("answer.wav", "muted.wav", expect="phone",
                    private_reply=True, mode="silence")
print(result.safe_transcript)  # [private reply removed]
```

This mutes everything in the clip, including any other speech. Any detected
private detail can trigger it. If no detail is found, it raises `ValueError`.
Withhold the original and any previous output on error. For a full call, use
word masking instead and listen for missed speech before sharing.

Listen to the whole recording before sharing. Speech recognition can skip words or
get their timing wrong. Missing timings can prevent export.

## Browser

[Try the demo](https://mohamadkanso.github.io/VoiceSafeKit/#demo) with fictional data.
**Sample audio** uses a synthetic voice with saved word timings. Your own recordings
need a speech model and runtime download. Audio and text stay in the browser.
Clips can be up to two minutes and 24 MB.

Select missed words in the transcript and choose **Hide selection**. Listen to the
result before saving the WAV. Editing the text clears manual masks and detaches the
audio. **Copy** copies the masked text. **Export** creates an encrypted JSON file
that includes original flagged values. Keep the key private.

To run the page locally from the repository, use `python3 -m http.server 8124 --directory docs`.

## CLI

```bash
voicesafekit check examples/transcripts/identity_theft.txt --pretty
voicesafekit redact --placeholders < transcript.txt
voicesafekit conversation turn1.txt turn2.txt --pretty
pip install "voicesafekit[crypto]"
voicesafekit check transcript.txt --out result.enc.json
```

[Testing and limitations](../benchmarks/README.md) · [Contribute](../CONTRIBUTING.md) · [Roadmap](../ROADMAP.md)
