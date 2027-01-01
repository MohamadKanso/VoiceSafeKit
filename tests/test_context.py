"""Call-aware redaction: what the agent asked for decides how the caller's next turns are read.

The examples follow how callers in recorded calls (SpokenWOZ) really give details: numbers
in chunks of three or four digits across turns, names and emails spelled letter by letter.
"""

from __future__ import annotations

import pytest

from voicesafekit import PrivacySession, analyze_transcript
from voicesafekit.context import CallContext, asked_for


@pytest.mark.parametrize(
    ("agent", "kind"),
    [
        ("Can I take your phone number, please?", "phone"),
        ("What's the best number to reach you on?", "phone"),
        ("may i have your name for the booking .", "person_name"),
        ("could you spell your surname?", "person_name"),
        ("okay , then i'm gonna need your email address .", "email"),
        ("Please read me the 16 digit ID number on your card.", "id_number"),
        ("and can i have your car number .", "vehicle_plate"),
        ("What's your postcode?", "postcode"),
    ],
)
def test_agent_asks_are_recognised(agent: str, kind: str) -> None:
    assert asked_for(agent) == kind


@pytest.mark.parametrize(
    "agent",
    [
        "I can't pass that on. If this is an emergency, please contact your local "
        "emergency number now.",
        "Our phone number is 01223 456789.",
        "Do you need parking?",
        "Your table is booked for 7pm.",
    ],
)
def test_statements_are_not_asks(agent: str) -> None:
    assert asked_for(agent) is None


def test_phone_number_in_chunks_is_caught_turn_by_turn() -> None:
    session = PrivacySession()
    session.agent_said("Can I take your phone number, please?")
    assert session.protect("sure , it's 5 6 1 .").text == "sure , it's [PHONE_1] ."
    session.agent_said("5 6 1 .")  # the agent reads it back
    assert session.protect("9 1 6 .").text == "[PHONE_2] ."
    session.agent_said("okay .")
    assert session.protect("4 4 0 2 .").text == "[PHONE_3] ."
    session.agent_said("got it , thank you .")
    assert session.protect("yes that's right .").text == "yes that's right ."


def test_without_call_context_chunks_stay_untyped() -> None:
    session = PrivacySession(call_aware=False)
    session.agent_said("Can I take your phone number, please?")
    assert session.protect("9 1 6 .").text == "[DETAIL_1] ."


def test_spelled_name_is_caught() -> None:
    session = PrivacySession()
    session.agent_said("may i have your name for the booking .")
    assert session.protect("yes , my name is norman berkeley .").text == (
        "yes , my name is [NAME_1] ."
    )
    session.agent_said("how do you spell that ?")
    assert "n o r" not in session.protect("okay , it's n o r .").text
    session.agent_said("norman .")
    assert session.protect("m a n .").text == "[NAME_3] ."


def test_spelled_email_with_domain_is_one_placeholder() -> None:
    session = PrivacySession()
    session.agent_said("can i have your email , please ?")
    text = session.protect("it is j y d m 3 z at gmail dot com .").text
    assert text == "it is [EMAIL_1] ."


def test_id_number_said_in_four_digit_groups() -> None:
    session = PrivacySession()
    session.agent_said("what is your id number ?")
    assert session.protect("my i d number would be 1 8 3 8 .").text == (
        "my i d number would be [ID_1] ."
    )
    session.agent_said("yes .")
    assert session.protect("8 3 9 3 .").text == "[ID_2] ."


def test_times_and_amounts_are_not_pieces() -> None:
    session = PrivacySession()
    session.agent_said("and your phone number ?")
    session.protect("it's 5 6 1 .")
    session.agent_said("okay .")
    text = session.protect("we will arrive at 7 pm , 2 people .").text
    assert text == "we will arrive at 7 pm , 2 people ."


def test_request_ends_when_the_agent_moves_on() -> None:
    session = PrivacySession()
    session.agent_said("may i have your name ?")
    session.protect("hugh grover .")
    session.agent_said("thank you . your booking has been made . anything else ?")
    assert session.protect("no , that's all . cheers .").text == "no , that's all . cheers ."


def test_volunteered_detail_arms_the_next_turn() -> None:
    session = PrivacySession()
    assert session.protect("my phone number is 5 6 1 .").text == "my phone number is [PHONE_1] ."
    session.agent_said("mm-hmm .")
    assert session.protect("9 1 6 .").text == "[PHONE_2] ."


def test_same_sentence_name_and_email_keep_their_words() -> None:
    session = PrivacySession()
    protected = session.protect(
        "My name is Alex Rivera, email me at alex dot rivera at gmail dot com."
    )
    assert protected.text == "My name is [NAME_1], email me at [EMAIL_1]."


def test_expect_can_be_passed_directly() -> None:
    result = analyze_transcript("9 1 6 .", expect="phone")
    assert result.safe_transcript == "[phone removed] ."
    assert analyze_transcript("9 1 6 .").safe_transcript == "[detail removed] ."


def test_unknown_expectation_is_an_error() -> None:
    with pytest.raises(ValueError):
        analyze_transcript("hello", expect="shoe_size")


def test_clear_forgets_the_open_request() -> None:
    session = PrivacySession()
    session.agent_said("Can I take your phone number?")
    session.clear()
    assert session.protect("9 1 6 .").text == "[DETAIL_1] ."


def test_streamed_agent_chunks_are_joined() -> None:
    call = CallContext()
    for chunk in ["Could I ", "get your ", "phone num", "ber?"]:
        call.agent_said(chunk)
    assert call.expecting("5 6 1 .") == "phone"


def test_a_new_question_ends_the_old_request() -> None:
    session = PrivacySession()
    session.agent_said("Can I take your phone number?")
    session.protect("5 6 1.")
    session.agent_said("What name is the booking under?")
    assert session.protect("h u g h, hugh grover.").text == "[NAME_1]."
    session.agent_said("Thanks. Is that for tonight?")
    assert session.protect("yes, 8 pm for 2.").text == "yes, 8 pm for 2."
