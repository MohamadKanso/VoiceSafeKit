"""Reversible redaction for LLM pipelines.

``PrivacySession`` swaps personal data for numbered placeholders before text goes
to a model, then puts the real values back into the model's reply:

    session = PrivacySession()
    safe = session.protect("Email me at alex dot rivera at gmail dot com")
    safe.text                     # "Email me at [EMAIL_1]"
    reply = llm(safe.text)        # "Sure, I'll send it to [EMAIL_1]."
    session.restore(reply)        # "Sure, I'll send it to alex dot rivera at gmail dot com."

Restorable values keep the same placeholder across turns. The mapping lives
only in memory.

On a call, also pass the agent's words to ``agent_said``. When the agent asks for
a detail ("Can I have your phone number?"), the caller's next turns are read as
that detail, so numbers said in chunks ("5 6 1." "9 1 6.") and names spelled
letter by letter are caught too:

    session.agent_said("Can I have your phone number?")
    session.protect("sure, it's 5 6 1.").text    # "sure, it's [PHONE_1]."
    session.protect("9 1 6.").text               # "[PHONE_2]."

By default the session gives each credential a fresh placeholder and keeps
only a counter for its kind. Setting ``restore_credentials=True`` explicitly
allows the session to retain and restore those values.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from voicesafekit.context import CallContext
from voicesafekit.engine import analyze_transcript
from voicesafekit.models import AnalysisResult, Finding
from voicesafekit.rules import INTENT_RULES
from voicesafekit.spoken import normalize_spoken

PLACEHOLDER_TAGS: dict[str, str] = {
    "private_fragment": "DETAIL",
    "email": "EMAIL",
    "phone": "PHONE",
    "payment_card": "CARD",
    "payment_card_partial": "CARD_LAST4",
    "ssn": "SSN",
    "iban": "IBAN",
    "cvv": "CVV",
    "dob": "DOB",
    "ip_address": "IP",
    "secret": "SECRET",
    "address": "ADDRESS",
    "pin": "PIN",
    "otp": "OTP",
    "passport": "PASSPORT",
    "national_insurance": "NI_NUMBER",
    "api_key": "API_KEY",
    "person_name": "NAME",
    "postcode": "POSTCODE",
    "id_number": "ID",
    "vehicle_plate": "PLATE",
}

# Excluded from both session lookups unless explicitly enabled.
NEVER_RESTORE = frozenset({"secret", "cvv", "pin", "otp", "api_key"})

INTENT_KINDS = frozenset(rule.kind for rule in INTENT_RULES)

_PLACEHOLDER = re.compile(r"\[([A-Z][A-Z0-9_]*?_\d+)\]")


@dataclass(frozen=True)
class Protected:
    """The result of ``PrivacySession.protect``."""

    text: str
    """Text safe to send to a model, with placeholders in place of personal data."""
    original: str
    """Unredacted input for this turn. Keep it out of logs and model requests."""
    result: AnalysisResult
    placeholders: tuple[tuple[str, str], ...]
    """(placeholder, kind) pairs created or reused for this text."""

    @property
    def decision(self) -> str:
        return self.result.decision

    @property
    def blocked(self) -> bool:
        return self.result.decision == "BLOCK"

    @property
    def guidance(self) -> tuple[str, ...]:
        return self.result.assistant_guidance


class PrivacySession:
    """Consistent, reversible placeholders across a whole conversation."""

    def __init__(
        self,
        *,
        spoken: bool = True,
        restore_credentials: bool = False,
        call_aware: bool = True,
    ) -> None:
        self.spoken = spoken
        self._never_restore = frozenset() if restore_credentials else NEVER_RESTORE
        self._values: dict[str, str] = {}  # placeholder -> original text
        self._by_key: dict[tuple[str, str], str] = {}  # (kind, canonical) -> placeholder
        self._counters: dict[str, int] = {}
        self.call: CallContext | None = CallContext() if call_aware else None
        """What the caller is in the middle of giving (None when call_aware=False)."""

    # public API

    def agent_said(self, text: str) -> None:
        """Note the agent's words (a whole turn or streamed chunks).

        If the agent asked for a personal detail, the caller's next turns are
        read as that detail. The framework integrations call this for you.
        """
        if self.call is not None:
            self.call.agent_said(text)

    def protect(self, text: str, *, expect: str | None = None) -> Protected:
        """Analyse a caller turn and replace personal data with placeholders.

        Safety intents (medical, emergency, distress ...) are reported in
        ``result`` but left in the text, because the model needs them to respond
        well. Check ``Protected.blocked`` before forwarding.

        ``expect`` overrides what the caller is expected to be giving; by default
        it comes from what the agent said (see ``agent_said``).
        """
        tracked = expect is None and self.call is not None
        if tracked:
            expect = self.call.expecting(text)
        result = analyze_transcript(text, spoken=self.spoken, expect=expect)
        if tracked:
            self.call.caller_said(result)
        pii = [f for f in result.findings if f.kind not in INTENT_KINDS]
        chunks: list[str] = []
        used: list[tuple[str, str]] = []
        cursor = 0
        for finding in sorted(pii, key=lambda f: f.start):
            placeholder = self._placeholder_for(finding, text[finding.start : finding.end])
            chunks.append(text[cursor : finding.start])
            chunks.append(placeholder)
            used.append((placeholder, finding.kind))
            cursor = finding.end
        chunks.append(text[cursor:])
        return Protected(
            text="".join(chunks),
            original=text,
            result=result,
            placeholders=tuple(used),
        )

    def restore(self, text: str) -> str:
        """Put real values back into model output. Unknown placeholders are kept."""
        return _PLACEHOLDER.sub(lambda m: self._values.get(m.group(1), m.group(0)), text)

    def reprotect(self, text: str, *, whole_words: bool = False) -> str:
        """Swap known real values back to their placeholders.

        Use this on anything that will be fed back to the model, such as the
        assistant's own spoken reply after ``restore``. Use ``whole_words=True``
        on free-form read-backs to avoid masking an initial inside a word.
        """
        if not self._values or not text:
            return text

        # Match longest first. Keep private strings out of the global regex cache.
        by_first: dict[str, list[tuple[str, str]]] = {}
        for name, value in sorted(self._values.items(), key=lambda kv: -len(kv[1])):
            if value:
                by_first.setdefault(value[0], []).append((value, f"[{name}]"))

        # Read only the input, skipping even unknown placeholders. A short
        # fragment like "1" must never match the number in "[PHONE_1]".
        chunks: list[str] = []
        i = 0
        while i < len(text):
            if text[i] == "[" and (token := _PLACEHOLDER.match(text, i)):
                chunks.append(token.group())
                i = token.end()
                continue
            for value, placeholder in by_first.get(text[i], ()):
                if text.startswith(value, i):
                    end = i + len(value)
                    if whole_words and (
                        (i and text[i - 1].isalnum() and value[0].isalnum())
                        or (end < len(text) and value[-1].isalnum() and text[end].isalnum())
                    ):
                        continue
                    chunks.append(placeholder)
                    i += len(value)
                    break
            else:
                chunks.append(text[i])
                i += 1
        return "".join(chunks)

    def stream(self) -> StreamRestorer:
        """A restorer for streamed model output (token by token)."""
        return StreamRestorer(self)

    @property
    def mapping(self) -> dict[str, str]:
        """A copy of the restorable values. Credentials are excluded by default."""
        return {f"[{k}]": v for k, v in self._values.items()}

    def clear(self) -> None:
        """Forget every stored value and where the call is."""
        self._values.clear()
        self._by_key.clear()
        self._counters.clear()
        if self.call is not None:
            self.call.reset()

    # internals

    def _placeholder_for(self, finding: Finding, original: str) -> str:
        tag = PLACEHOLDER_TAGS.get(finding.kind, finding.kind.upper())
        if finding.kind == "payment_card_partial" and finding.severity == "high":
            # The recognizer may have lost digits anywhere in the number.
            tag = "CARD_FRAGMENT"
        # Even a normalised lookup key can contain the entire credential.
        key = None
        if finding.kind not in self._never_restore and finding.kind != "private_fragment":
            key = (finding.kind, _canonical(finding.kind, original))
            if existing := self._by_key.get(key):
                return f"[{existing}]"

        self._counters[tag] = self._counters.get(tag, 0) + 1
        name = f"{tag}_{self._counters[tag]}"
        if key is not None:
            self._by_key[key] = name
            self._values[name] = original
        return f"[{name}]"


class StreamRestorer:
    """Restore placeholders in streamed text without splitting one across chunks."""

    _MAX_PLACEHOLDER = 32

    def __init__(self, session: PrivacySession) -> None:
        self._session = session
        self._buffer = ""

    def feed(self, chunk: str) -> str:
        """Add a chunk and return whatever text is now safe to emit."""
        self._buffer += chunk
        cut = self._buffer.rfind("[")
        if cut != -1 and "]" not in self._buffer[cut:]:
            tail = self._buffer[cut:]
            if len(tail) <= self._MAX_PLACEHOLDER and re.fullmatch(r"\[[A-Z0-9_]*", tail):
                ready, self._buffer = self._buffer[:cut], tail
                return self._session.restore(ready)
        ready, self._buffer = self._buffer, ""
        return self._session.restore(ready)

    def flush(self) -> str:
        """Return anything still held back (call at the end of a response)."""
        ready, self._buffer = self._buffer, ""
        return self._session.restore(ready)


def _canonical(kind: str, value: str) -> str:
    if kind == "email":
        # A written address can contain number words ("one23") and meaningful
        # punctuation. Only interpret speech when the input has separate words.
        if any(ch.isspace() for ch in value):
            value = "".join(normalize_spoken(value).text.split())
        local, at, domain = value.partition("@")
        return local + at + domain.lower()
    if kind in NEVER_RESTORE:  # Explicit opt-in only. Credentials must match exactly.
        return value
    written = normalize_spoken(value).text
    return re.sub(r"[\s().-]", "", written).lower()
