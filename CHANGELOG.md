# Changelog

This file records the visible phases of VoiceSafeKit so the project history is
easy to follow.

## 0.9.0 · Short replies and audio checks (1 January 2027)

* Mask short groups of digits, letters and mixed codes in Python and the browser.
  Keep ambiguous fragments hidden during restoration.
* Follow split answers through imperfectly transcribed questions on both sides of a call.
* For a recording of just one private reply, use [whole clip masking](examples/README.md#audio).
* [Compare five tools](benchmarks/COMPARISON.md) and [check the new speech tests](benchmarks/RESULTS-0.9.0.md).
  Single reply detection rose from 18.6% to 77.3%. False alarms rose from 0.35% to 0.78%.

## 0.8.3 · Interrupted calls and spelling (30 December 2026)

- Catch a brief first-name introduction after a greeting in Python and the browser.
- In call sessions, follow split IDs and phone numbers through hesitant prompts,
  corrections and repeated digits. Stop carrying them into clear changes of topic.
- Recognise spelled names and email continuations. A delivery offer by itself
  cannot make an ambiguous code restorable. Mask a short name read back by an
  agent immediately after a longer caller name.
- Added [fresh speech benchmarks](benchmarks/RESULTS-0.8.3.md), including an
  option to transcribe both speakers without supplying agent text.

## 0.8.2 · Missing number cues and audio timing (30 December 2026)

- Catch split personal numbers after wording such as “my number is” even if the
  recogniser drops “card”. Ambiguous fragments use a non-restorable `DETAIL`
  placeholder. Exclude short order references and quantities from phone matches.
- Mask a fused address when the introduction sounds like “email” and the value
  still contains a mixed username, digits and a domain ending.
- Start masks 550 ms before each finding and finish 450 ms after it in the
  browser, CLI and Python. Explicit padding values still apply to both sides.
  The wider defaults may also hide nearby speech.
- Handle point timestamps inside a bounded multi-word finding. Reject unusable
  timings before writing a WAV.
- Added [human speech tests and reproducible audio checks](benchmarks/RESULTS-0.8.2.md).

## 0.8.1 · Damaged card and email transcripts (29 December 2026)

- Catch card fragments and interrupted digit groups after a card cue. A partial
  number gets a `CARD_FRAGMENT` placeholder unless explicitly identified as the last four.
- Catch fused, spaced and misspelled addresses after an email cue, including a
  missing @. Masks cover the original text and its timed words.
- New recordings and uploads turn spoken mode back on. Listen before saving,
  especially around partially recognised details.
- Added [paired synthetic speech and stress tests](benchmarks/RESULTS-asr-repair.md),
  browser WAV checks and ongoing coverage checks for both delivery paths.

## Phase 0.8.0 · Call transcripts and audio review (29 December 2026)

- Run `voicesafekit call --demo` or use `redact_call` on labelled turns. It handles
  split answers, masks agent read-backs and withholds blocked turns.
- Try a sample recording, open a clip or record locally in the browser. Review
  detected words, hide additional text and save a bleeped or silenced WAV.
- Improved names, dates, codes, expiry dates, phone extensions and question changes.
  Call-aware coverage rose from 2,074 to 2,137 of 2,220 scored SpokenWOZ details.
  Single-turn false alarms increased from 29 to 49 of 13,906 ordinary replies.
- Faster handling of long digit runs, repeated email separators and dense word timings.
  Missing internal timings cover the whole gap. Unusable private timestamps now
  raise a ValueError before audio export.
- Added [benchmark results and limitations](benchmarks/RESULTS-0.8.0.md),
  browser parity, paired speech tests and concurrent session checks.

## Phase 0.7.3 · Session Privacy and Short Phone Numbers (27 December 2026)

- **Credential handling.** Default sessions no longer keep credentials in the lookup
  used to reuse placeholders. Repeated credentials get fresh numbers.
- **Email restoration.** Distinct addresses such as `alex.smith@example.org` and
  `alex-smith@example.org` now restore to the correct recipients.
- **Call history.** When a caller gives a phone number in pieces, `reprotect()`
  leaves placeholder numbers intact even if one piece is a single digit.
- **Short phone numbers.** VoiceSafeKit catches seven- and eight-digit numbers after a phone
  cue, as in "My phone number is 2826-1107" or "Text him at 555-0142".

## Phase 0.7.2 · PINs Written as Money (25 December 2026)

- **PINs and codes written as money:** speech-to-text can turn "four nine nine zero" into
  "$4,990". "My card pin is $4,990" and "My verification code is $482,913" are now caught.
  Money elsewhere in the sentence is left alone ("My PIN is fine, I need to send $4,990").
- **Dates with a dropped dash:** "2026-1107" is no longer taken for a phone number, unless
  the words before it say it is one ("Call me on 2026-1107").

## Phase 0.7.1 · Everyday Wording (19 December 2026)

0.7 caught PINs, codes, birth dates and names only in fixed wording ("PIN is", "my name
is"). People say them in many other ways, so one sentence at a time it caught 68% of the
details in a new test set. 0.7.1 catches 84%, still with no false alarms.

- **PINs:** "My PIN's 7392", "I changed my PIN to 6029", "wrong PIN but I'm typing 4410",
  "it's 2468, that's my pin". "Pin it to the top of the page" is left alone, and so are
  years and amounts near the word ("same PIN since 2015", "2500 pounds").
- **Codes:** "The code is 552 017", "Code's 448 209", "the passcode says 771-209", and a
  six digit number from a text or an app ("I got a text with 284 931", "enter 827 640").
  Dress, area, error and promo codes are left alone, and so are quantities ("250 000
  points").
- **Birth dates:** "birthday's the 2nd of August 1995", "DOB, 11/09/1983" and a comma
  before the year ("the 14th of February, 1979").
- **Names:** "Hi, it's Sarah Collins", "I'm Chen Wei", "Mark Thompson here", "under the
  name Liam Byrne", "my husband, David Okonkwo". An introduction needs two capitalised
  words, and places, brands, days and services are never names ("This is British
  Airways", "It's New York").
- **New benchmark:** `benchmarks/everyday.py` scores 138 sentences written without looking
  at the rules (108 with a fake detail, 30 without). The rules were tuned on a separate set
  and this one was scored once: **0.7.1 84% (91/108), 0.7.0 68%, Presidio 65%**, with
  0, 0 and 13 false alarms out of 30. Still weak: names with no cue ("Siobhan O'Sullivan,
  that's me") and dates with no birth word.
- **Nothing else moved:** real calls 93% with 1.6% false alarms, synthetic 100%. The same
  calls through Whisper rise from 14% to 15% one turn at a time (names said as "this is
  ..."). The held out computer voice set rises from 98% to 99%: the comma before the
  birth year in [#9](https://github.com/MohamadKanso/VoiceSafeKit/issues/9) is fixed.
- The browser demo runs the same rules. Python and JavaScript give the same result on all
  1,091 test sentences.

## Phase 0.7 - Real Calls (19 December 2026)

VoiceSafeKit was tested on 1,000 recorded phone calls and the result was poor: callers give
numbers in chunks across turns ("5 6 1." ... "9 1 6.") and spell names letter by letter, so
checking one turn at a time protected only 6% of the details they gave. This release reads
the call, not just the turn.

### Call-aware redaction

- `PrivacySession.agent_said(text)`: when the agent asks for a detail (phone, email, name,
  address, postcode, date of birth, card, ID or passport number, number plate, PIN, code),
  the caller's next turns are read as that detail. Digits, spelled letters, "k for kitty",
  "my name is ..." and unknown words in a short answer are masked; times and amounts
  ("7 pm", "2 people") are not. The request ends when the caller stops giving pieces, the
  agent moves on ("anything else?") or asks something new.
- A caller who volunteers a detail ("my phone number is 5 6 1") arms the next turns too.
- `analyze_transcript(text, expect="phone")` sets the expectation by hand;
  `PrivacySession(call_aware=False)` turns it off. New public names: `CallContext`,
  `asked_for`. New placeholders: `[ID_n]`, `[PLATE_n]`.
- Pipecat, LiveKit, Open WebUI and LiteLLM pass the agent's words for you. The gateways
  rebuild the call from the message history on every request, so placeholders stay stable.

### Real-call benchmark

- `benchmarks/spokenwoz.py` downloads [SpokenWOZ](https://spokenwoz.github.io/) (CC BY-NC
  4.0, not copied into this repo) and scores every caller turn that gives a profile detail.
  Tuned on 500 dev calls from the training split; the 723 test calls with details were
  scored once at the end: **call-aware 93% (2,074/2,220), one turn at a time 6%, Presidio
  47%**, with 1.6%, 0.2% and 15.5% false alarms on 13,906 ordinary caller turns.
- `transcribe` runs faster-whisper on the call audio (caller channel, cut by word timings).
  About one call in five has audio from a different conversation; those are detected and
  left out. A few files are float WAVs or MP3s; both are handled.
- The computer-voice sets are unchanged: held-out 98% (106/108), synthetic 100%.

## Phase 0.6 - Reach and Real Speech (7 November 2026)

VoiceSafeKit now plugs into the two biggest self-hosted LLM gateways, redacts call
recordings as well as transcripts, and is measured on a held-out real-speech set.

### Real speech

- Whisper often punctuates one spoken number like a list (`my visa, 3790, 4339, 7110, 7181`),
  glues keywords to digits (`SSN609507896`) or writes digits as decimals. Digit groups right
  after a sensitive word are now joined before detection; years, prices, room numbers and
  scores stay untouched (#6).
- Emails where speech-to-text dropped the "at" (`alex.rivera.gmail.com`) are caught for
  well-known providers. "log in at mail.yahoo.com" no longer reads as a spoken email.
- "fin" (a common Whisper mishearing of "PIN") is treated as PIN when digits follow.
- A card number where STT repeated a group (`4242-4242-4242-4242-4242`, 20 digits) is still
  caught when card words are nearby. Found by driving the live demo with a TTS voice as the
  microphone: in-browser Whisper heard one group twice and the number went through.
- **Held-out benchmark:** new scripts, a British TTS voice and Whisper `small.en`, frozen
  before any change: 0.6 protects 106/108 (0.5: 102/108, Presidio: 70/108) with 1/40 false
  alarms. The three failures are public in #9.

### Integrations

- **Pipecat:** a number split across two final transcription frames no longer leaks. The
  input processor holds a fragment that ends mid-number near a sensitive word for up to
  0.8 s and merges it with the next frame (#7).
- **Open WebUI** Filter Function (paste-in file), with per-chat placeholders, streamed
  restore, history handling and blocking of critical new messages.
- **LiteLLM** custom guardrail: redact before the model, restore after (streaming too),
  HTTP 400 for critical data. Tested on a running LiteLLM 1.108 proxy.

### Audio

- `voicesafekit bleep` and `voicesafekit.audio`: map findings to word timestamps (faster-
  whisper, Deepgram, WhisperX or plain dicts) and beep or silence those spans in PCM WAV
  files. Standard library only; faster-whisper is optional (`[audio]`).

### Packaging

- Version 0.6.0. Release workflow publishes to PyPI with trusted publishing (no tokens),
  checks the tag matches the version, and runs as a dry run when started by hand.
- CLI: a missing file prints a one-line error instead of a traceback.
- New extras: `audio`, `openwebui`, `litellm`. CI gains a gateways job.

## Phase 0.5 - Voice-Native Detection (7 November 2026)

Speech-to-text engines often write what people say, not what they mean:
"four two four two ...", "alex dot rivera at gmail dot com", "oh seven seven double oh".
Before this release VoiceSafeKit, like every regex or NER PII tool, returned SAFE for all of
them. This release makes spoken-form PII the core of the project.

### Detection

- **Spoken-form normaliser** (`voicesafekit/spoken.py`): spoken digits, "oh/zero/nought",
  "double/triple", "plus four four", "nine hundred", tens ("forty two"), spoken emails
  ("dot", "at", "underscore"), and spoken dates ("march fourth", "the twenty first of may").
  Detection runs on the written form; redaction maps back to the original words.
- `Finding.spoken` marks findings that were only caught in spoken form.
- New detectors: PIN, one-time/verification code, passport number, UK National Insurance
  number, SSN without dashes after "social"/"SSN", API key formats (OpenAI, AWS, GitHub,
  Slack, Google), self-introduced names, UK postcodes.
- Value-only redaction for the new detectors: "my pin is [PIN removed]" keeps the context.

### Fixes

- Payment card pattern was lazy and could stop after 13 digits, leaving the last digits of
  some card numbers unredacted. It now matches the full number.
- "my password for netflix is hunter22" was missed. It is now caught.
- False alarms removed: "emergency fund" (was BLOCK), "call Sue" (was legal), "secret
  ingredient" and "password reset" (were secrets), ISO dates and passport numbers read as
  phone numbers.

### Reversible redaction

- `PrivacySession.protect()` swaps personal data for numbered placeholders (`[EMAIL_1]`),
  consistent across turns and across spoken/written forms of the same value.
- `restore()` and `stream()` put real values back into model output, including streamed
  tokens that split a placeholder. `reprotect()` swaps them out again for stored context.
- Credentials (passwords, PINs, CVVs, one-time codes, API keys) are never stored and can
  never be restored into a reply.

### Integrations

- **Pipecat**: `VoiceSafeInputProcessor`, `VoiceSafeOutputProcessor`,
  `VoiceSafeContextGuard` and `voicesafe_processors()`, with `on_decision` / `on_block`
  events and a spoken refusal on BLOCK. Tested against Pipecat 1.15.
- **LiveKit Agents**: `VoiceSafeAgent` (protects the user turn, restores values in
  `tts_node`, stops blocked turns) and an idempotent `VoiceSafeRedactor`. Tested against
  LiveKit Agents 1.8.

### Benchmark

- **SpokenPII** (`benchmarks/`): 540 labelled PII sentences in written and spoken form plus
  40 tricky no-PII sentences, with a runner that compares against Microsoft Presidio.
- **SpokenPII-ASR**: the spoken scripts read aloud by a TTS voice and transcribed by
  Whisper, so the transcripts come from a real STT engine.

### Packaging and tooling

- Zero runtime dependencies. Encrypted exports moved to the `crypto` extra.
- New extras: `pipecat`, `livekit`.
- New CLI command: `voicesafekit redact` (stdin-friendly, `--placeholders`), `check -`
  reads stdin, `--no-spoken` turns normalisation off.
- GitHub Actions CI: Python 3.10-3.13, a zero-dependency job and an integrations job.

## Phase 0.4 - Saved Export Protection (15 June 2026)

Saved VoiceSafeKit results now have a safer default. The filter still reads the
transcript in memory because the rules need plain text. The saved JSON file is
different: it can now be encrypted so the redaction map is not left readable on
disk.

### Security

- Added AES-256-GCM encrypted export files with PBKDF2-HMAC-SHA256 key derivation.
- Browser Export now downloads encrypted JSON using the Web Crypto API and a local export key.
- CLI `--out` now writes encrypted files by default using `VOICESAFEKIT_EXPORT_KEY`.
- Added `voicesafekit decrypt` for opening an encrypted export again.
- Added `--plain-out` as an explicit local debugging escape hatch.
- Documented that TLS/HTTPS protects data in transit. AES-GCM protects saved files on disk.

### Tests

- Added encryption round-trip coverage to verify sensitive values are hidden in stored files.
- Added CLI coverage proving default `--out` artifacts are encrypted.

## Phase 0.3 - Intelligence and Context (3 June 2026)

A larger detection upgrade, shaped by real voice AI safety patterns and the way
conversational speech can carry context.

### New detectors (Python + browser)

- **Social Security Number** (critical, 95% confidence): pattern plus invalid-range filter.
- **IBAN / Bank account** (critical, 88% confidence): pattern plus mod-97 checksum validation.
- **Card security code / CVV** (critical, 93% confidence): keyword-triggered exact match.
- **Date of birth** (medium, 80% confidence): natural language date patterns.
- **IP address** (medium, 88% confidence): full octet validation, excludes broadcast and zero.
- **Emotional distress signal** (high, 70% confidence): hopelessness, self-worth and giving-up phrases.
- **Coercion or pressure signal** (high, 65% confidence): language suggesting the user is being forced.

### New Python API

- `analyze_conversation(utterances: list[str]) -> ConversationResult`: multi-turn analysis.
- `ConversationTurn`, `ConversationResult` models for structured conversation output.
- `Finding.confidence: float`: detection confidence on every finding (0.0-1.0).
- `AnalysisResult.redaction_map`: ordered map of what was found and what replaced it.
- `voicesafekit conversation` CLI command: analyze multiple transcript files as one conversation.
- Updated `voicesafekit check --pretty` output now shows confidence percentage per finding.
- Updated OpenVoiceOS adapter to expose `finding_details` with confidence values.

### Scoring

- Risk score is now confidence-weighted: `score += severity_points × confidence`.
- A 70%-confidence high finding scores 25 points instead of 36, reducing false-alarm noise.

### Web app

- **Conversation mode**: toggle between Single and Conversation. Chain turns, see cumulative risk, peak decision and all entity kinds detected across the session.
- **Inspect tab**: inline transcript highlight view. The original text stays intact. Each flagged span is colored and hoverable for details.
- **Confidence bars**: every finding card shows a CSS bar and percentage label.
- **Copy safe transcript**: one-click clipboard copy. Keyboard shortcut: Cmd/Ctrl+Enter in single mode.
- **Export JSON**: downloads the full analysis result as a structured JSON file.
- **Five sample transcripts**: added "Identity theft" (SSN + IBAN + CVV) and "Coercion" samples alongside the existing three.
- Decision values are now color-coded: green (SAFE), green-dim (REDACT), amber (REVIEW), red (BLOCK).

### Docs

- Progress page updated with Phase 0.3 entries.
- Paper updated with new sections on confidence scoring and multi-turn analysis.
- README updated for v0.2.0 with complete API reference.

## Phase 0.2 - Integration Examples

- Added an OpenVoiceOS-style adapter helper.
- Added a runnable OpenVoiceOS pipeline example.
- Added tests for safe transcript output and emergency blocking.
- Grouped repeated finding types in summaries and the live demo.
- Improved credential detection for natural speech such as partial password phrases.
- Added a public Progress page that documents what went wrong and what was fixed.
- Added partial card reference detection for phrases such as "card ends in 4821".
- Added compact finding totals and a scrollable warning list in the Check panel.

## Phase 0.1.2 - Browser Transcription And Detector Fixes

- Added browser-based Whisper transcription for recorded audio.
- Improved payment-card detection so card numbers are not reported as phone numbers.
- Kept the live demo running from GitHub Pages.

## Phase 0.1.1 - Interface Polish

- Reworked the GitHub Pages demo with a sharper neon green and black interface.
- Added clearer Capture, Check and Protect sections.
- Added updated screenshots and a project explanation page.

## Phase 0.1 - MVP

- Added the Python transcript checker.
- Added the command-line interface.
- Added the first privacy and safety detectors.
- Added tests, example transcripts, README and GitHub Pages demo.
