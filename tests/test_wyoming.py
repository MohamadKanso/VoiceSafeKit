import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

pytest.importorskip("wyoming", minversion="1.7")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples" / "integrations"))

from wyoming.asr import Transcript, TranscriptChunk  # noqa: E402
from wyoming.event import Event  # noqa: E402
from wyoming_middleware import forward_transcript  # noqa: E402

from voicesafekit import PrivacySession  # noqa: E402


def test_only_protected_text_reaches_the_assistant() -> None:
    text = "email me at alex dot rivera at example dot com"
    event = Transcript(text=text, context={"original": text}).event()
    event.payload = text.encode()
    send = AsyncMock()

    decision = asyncio.run(forward_transcript(event, PrivacySession(), send))

    assert decision == "REDACT"
    send.assert_awaited_once_with(Transcript(text="email me at [EMAIL_1]").event())
    assert Transcript.from_event(event).text == text


def test_only_the_final_transcript_is_forwarded() -> None:
    session = PrivacySession()
    send = AsyncMock()
    chunk = TranscriptChunk(text="alex@example.com").event()
    final = Transcript(text="set a timer for five minutes").event()

    assert asyncio.run(forward_transcript(chunk, session, send)) is None
    assert asyncio.run(forward_transcript(final, session, send)) == "SAFE"
    send.assert_awaited_once_with(final)


def test_uses_the_conversation_session_for_short_answers() -> None:
    session = PrivacySession()
    session.agent_said("Can I have your phone number?")
    send = AsyncMock()
    event = Transcript(text="5 6 1.").event()
    asyncio.run(forward_transcript(event, session, send))
    send.assert_awaited_once_with(Transcript(text="[PHONE_1].").event())


@pytest.mark.parametrize(
    ("text", "decision"),
    [
        ("my pin is four nine nine zero", "REVIEW"),
        ("I cannot breathe and this is an emergency.", "BLOCK"),
    ],
)
def test_sensitive_turns_stay_local(text: str, decision: str) -> None:
    send = AsyncMock()
    event = Transcript(text=text).event()
    assert asyncio.run(forward_transcript(event, PrivacySession(), send)) == decision
    send.assert_not_called()


@pytest.mark.parametrize("data", [{}, {"text": None}, {"text": "  "}])
def test_invalid_transcripts_are_not_forwarded(data: dict) -> None:
    send = AsyncMock()
    event = Event(type="transcript", data=data)
    assert asyncio.run(forward_transcript(event, PrivacySession(), send)) is None
    send.assert_not_called()
