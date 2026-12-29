"""Streaming redaction for labelled call transcripts. One iterator per call."""

from __future__ import annotations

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
                session.agent_said(masked)
            else:
                protected = session.protect(text)
                masked = protected.text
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
