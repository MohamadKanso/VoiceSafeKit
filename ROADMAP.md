# Roadmap

## Shipped

- 0.1 Browser demo, Python checker, CLI, tests
- 0.2 OpenVoiceOS adapter, grouped findings
- 0.3 Confidence scoring, SSN/IBAN/CVV/DOB/IP, distress and coercion signals, conversations
- 0.4 Encrypted exports
- 0.5 Spoken-form detection, reversible placeholders, Pipecat and LiveKit drop-ins,
  SpokenPII benchmark, zero-dependency core
- 0.6 Whisper number formatting, Pipecat split frames, Open WebUI and LiteLLM adapters,
  audio bleeping, held-out real-speech benchmark, PyPI release workflow
- 0.7 Call-aware sessions, credential handling and fragmented phone numbers
- 0.8 Labelled call export, audio review in the browser, strict transcript tests,
  simulated phone speech and stress checks
- 0.9 Short replies, private answer audio masking and five tool comparison

## Next

- Reduce false alarms on ordinary replies while aiming for 99.5% of details hidden
  and fewer than 0.5% of ordinary replies flagged on the same test.
- Measure how much speech remains audible after masking in full conversations.

- Improve email coverage on noisy audio, especially fused words and missing separators.
- Reduce over-redaction when callers change the subject after a request.
- Test more unscripted speakers, overlapping turns and independent audio annotations.
- **More STT engines in SpokenPII-ASR** (help wanted). [#8](https://github.com/MohamadKanso/VoiceSafeKit/issues/8)
- **Home Assistant:** a redacting conversation agent (HACS) that wraps any cloud LLM agent,
  and a Wyoming proxy for `Transcript` events ([#2](https://github.com/MohamadKanso/VoiceSafeKit/issues/2)).
- **LiveKit `Redactor` backend** once livekit/agents#6342 lands.
- **Spelled-out letters and NATO alphabet** ("a for alpha"), and spoken postcodes.
- **Multilingual spoken numbers:** French, German, Spanish, Arabic.
- **MCP server** so desktop assistants can redact before sending.
