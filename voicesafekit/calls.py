"""Streaming redaction for labelled call transcripts. One iterator per call."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from voicesafekit.session import PrivacySession


@dataclass(frozen=True, slots=True)
class RedactedTurn:
    """An exportable turn. No original field or reversible mapping is included."""

    speaker: str
    text: str
    decision: str
    kinds: tuple[str, ...]


_SPEAKERS = {
    "agent": "agent", "assistant": "agent",
    "caller": "caller", "user": "caller", "customer": "caller",
}
_READ_BACK = {"pin", "otp", "cvv", "phone", "id_number", "payment_card", "private_fragment"}


def _name_echo(session: PrivacySession, text: str, names: tuple[str, ...]) -> str:
    """Catch a lone given name repeated from a longer masked name."""
    match = re.fullmatch(r"\s*([^\W\d_]{2,40}(?:[-’'][^\W\d_]+)*)[\s.?!,]*", text)
    if match:
        word = match[1].casefold()
        for placeholder in names:
            if word in session.restore(placeholder).casefold().split():
                return text[:match.start(1)] + placeholder + text[match.end(1):]
    return text


def redact_call(
    turns: Iterable[tuple[str, str]], *, spoken: bool = True
) -> Iterator[RedactedTurn]:
    """Redact a single call in order, including agent read-backs.

    Supply (speaker, text) pairs. The agent's questions put short answers into
    context. BLOCK turns are withheld. Review the output before sharing it.
    Starting another iterator starts a new, isolated conversation.
    """
    session = PrivacySession(spoken=spoken)
    echo = ""
    names: tuple[str, ...] = ()
    try:
        for index, turn in enumerate(turns, 1):
            if not isinstance(turn, (tuple, list)) or len(turn) != 2:
                raise ValueError(f"Turn {index}: expected a (speaker, text) pair")
            role, text = turn
            speaker = _SPEAKERS.get(role.strip().lower()) if isinstance(role, str) else None
            if not speaker or not isinstance(text, str) or not text.strip():
                raise ValueError(f"Turn {index}: expected an Agent or Caller and text")
            if speaker == "agent":
                # Remember only the kind of the preceding number. An agent can
                # repeat a non-restorable code and ask a new question in one turn.
                protected = session.protect(text, expect=echo)
                masked = session.reprotect(protected.text, whole_words=True)
                if names and masked == text:
                    masked = _name_echo(session, masked, names)
                session.agent_said(masked)
            else:
                protected = session.protect(text)
                masked = protected.text
                names = tuple(
                    token for token, kind in protected.placeholders if kind == "person_name"
                )
                echo = next(
                    (f.kind for f in reversed(protected.result.findings) if f.kind in _READ_BACK),
                    "",
                )
            decision = protected.decision
            if decision == "SAFE" and masked != text:
                decision = "REDACT"
            yield RedactedTurn(
                speaker=speaker,
                text="[TURN_BLOCKED]" if protected.blocked else masked,
                decision=decision,
                kinds=tuple(dict.fromkeys(f.kind for f in protected.result.findings)),
            )
    finally:
        session.clear()
