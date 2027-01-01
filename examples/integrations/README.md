# Voice assistant integrations

[Pipecat](#pipecat) · [LiveKit](#livekit-agents) · [Open WebUI](#open-webui) · [LiteLLM](#litellm) · [OpenVoiceOS](#openvoiceos) · [Wyoming](#wyoming)

For your own pipeline, see the [Python guide](../README.md#live-conversations).
Test with fictional data before connecting a model.

## Pipecat

Install `pip install "voicesafekit[pipecat]"`. In your existing pipeline, put the input
processor after transcription and restore values just before speech synthesis.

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

The processor tracks what the agent asked. It waits up to 0.8 seconds for
the next fragment when a transcript ends partway through a sensitive number.
[Try the offline example](../pipecat/offline_demo.py).

## LiveKit Agents

Install `pip install "voicesafekit[livekit]"` and use `VoiceSafeAgent` as your base class.

```python
from voicesafekit.integrations.livekit import VoiceSafeAgent

class Assistant(VoiceSafeAgent):
    def __init__(self):
        super().__init__(instructions="You are a helpful voice assistant.")
```

The agent checks each turn, stops blocked messages and restores allowed values for
speech. Use `VoiceSafeRedactor().redact(text)` for logs. [Full example](../livekit/agent.py).

## Open WebUI

Open **Admin Panel → Functions → +**. Paste the [filter](../openwebui/voicesafekit_filter.py),
save it and enable it. The filter installs VoiceSafeKit and keeps a separate session
for each user and chat. It masks messages before sending them to the model and can
restore values in the reply.

Background tasks such as titles, tags and autocomplete can skip the filter.
Turn them off or use a local task model. The filter settings are `spoken`,
`block_on_critical`, `restore_in_output`, `max_chats` and `priority`.

## LiteLLM

Add this guardrail to the proxy's `config.yaml`.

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

The guardrail reads earlier assistant questions to catch short answers. It masks
input and restores allowed values in replies, including streamed replies.
[Proxy example](../litellm/README.md).

## OpenVoiceOS

```python
from voicesafekit.integrations.openvoiceos import protect_utterance

result = protect_utterance(utterance)
if result.should_continue:
    send_to_llm(result.safe_transcript)
```

## Wyoming

Run the [offline middleware example](wyoming_middleware.py)
from the repository root with Python 3.10 or later.

```bash
python -m pip install "wyoming>=1.7"
python -m examples.integrations.wyoming_middleware
```

Create one `PrivacySession` per conversation. For each event from speech recognition,
call `await forward_transcript(event, session, assistant.write_event)` with a connected
Wyoming assistant. The example waits for the final `Transcript` and sends only the
protected text in a fresh event. Context and audio stay local. The function returns
`None` for interim chunks and other events without a valid final transcript.
Wait for a reply only on `SAFE` or `REDACT`. Handle `REVIEW` and `BLOCK` locally.

When the assistant replies, call `session.agent_said(reply_text)` before processing
the next transcript. For example, if the assistant asks for a phone number, the
session can then mask a short answer like `5 6 1` as `[PHONE_1]`.
