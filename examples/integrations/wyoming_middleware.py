"""Check final Wyoming ASR events before sending them to an assistant.

Run the offline example from the repository root with
`python -m examples.integrations.wyoming_middleware` after installing `wyoming>=1.7`.
"""

import asyncio
from collections.abc import Awaitable, Callable

from wyoming.asr import Transcript, TranscriptChunk
from wyoming.event import Event

from voicesafekit import PrivacySession


async def forward_transcript(
    event: Event, session: PrivacySession, send: Callable[[Event], Awaitable[None]]
) -> str | None:
    """Return the local decision, or None for an incomplete or unrelated event."""
    # Streaming chunks can change. Wyoming also sends a final Transcript.
    if not Transcript.is_type(event.type) or not isinstance(event.data, dict):
        return None
    text = event.data.get("text")
    if not isinstance(text, str) or not text.strip():
        return None

    protected = session.protect(text)
    if protected.decision in {"SAFE", "REDACT"}:
        # Context and binary payloads can contain unfiltered copies of the text.
        await send(Transcript(text=protected.text).event())
    return protected.decision


async def main() -> None:
    async def send_to_assistant(event: Event) -> None:
        print(f"Assistant received {Transcript.from_event(event).text!r}")

    session = PrivacySession()  # One per conversation.
    events = [
        Transcript(text="set a timer for five minutes").event(),
        TranscriptChunk(text="email me at alex dot rivera").event(),
        Transcript(text="email me at alex dot rivera at example dot com").event(),
        Transcript(text="my pin is four nine nine zero").event(),
        Transcript(text="my cvv is five eight two").event(),
    ]
    for event in events:
        decision = await forward_transcript(event, session, send_to_assistant)
        if decision in {"REVIEW", "BLOCK"}:
            print(f"Kept this turn local ({decision})")


if __name__ == "__main__":
    asyncio.run(main())
