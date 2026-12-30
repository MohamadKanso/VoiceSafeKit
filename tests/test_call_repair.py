"""Fictional regressions for damaged prompts and short replies in real calls."""

import re

import pytest

from voicesafekit import PrivacySession, analyze_transcript, redact_call
from voicesafekit.context import asked_for


def replay(*turns):
    """Compare live sessions and exported caller turns, including punctuation."""
    session = PrivacySession()
    live = []
    for index, text in enumerate(turns):
        if index % 2:
            live.append(session.protect(text).text)
        else:
            session.agent_said(text)
    exported = list(redact_call(
        ("caller" if i % 2 else "agent", text) for i, text in enumerate(turns)
    ))
    # The agent can read back a different ASR spelling and consume an index.
    def without_indices(text):
        return re.sub(r"(?<=_)\d+(?=\])", "", text)

    assert [without_indices(t.text) for t in exported if t.speaker == "caller"] == [
        without_indices(text) for text in live
    ]
    return live


@pytest.mark.parametrize(("text", "name"), [
    ("Hi, good afternoon, this is Nadia.", "Nadia"),
    ("Hello. Good morning. This is Éloïse.", "Éloïse"),
    ("Hi there, this is Dana-Lou speaking.", "Dana-Lou"),
    ("Hey, this is O’Neil from reservations.", "O’Neil"),
    ("Good evening, this is Céline Dumas.", "Céline Dumas"),
])
def test_greeting_with_a_short_introduction(text, name):
    output = text.replace(name, "[name removed]")
    assert analyze_transcript(text).safe_transcript == output
    assert next(redact_call([("caller", text)])).text == text.replace(name, "[NAME_1]")


@pytest.mark.parametrize("text", [
    "Hello. This is urgent.", "Hi, this is London.", "Hi, this is Customer Support.",
    "This is Amazing.", "Hello. This is Important.", "Hi, this is a test.",
    "This is Monday.", "Good morning, this is my order.",
])
def test_greeting_alone_does_not_make_a_name(text):
    assert analyze_transcript(text).safe_transcript == text


@pytest.mark.parametrize("question", [
    "Could I get your, uh, train ID.", "May I have your student ID?",
    "Please confirm your , erm , member I D", "Your ID number is ...",
    "So, your identification number is.", "What is your account ID?",
])
def test_id_in_five_parts_after_an_interrupted_question(question):
    assert asked_for(question) == "id_number"
    assert replay(
        question, "Three, eight, seven.", "Ok.", "164", "164.", "529",
        "529.", "834.", "Okay.", "1062",
    ) == ["[ID_1].", "[ID_2]", "[ID_3]", "[ID_4].", "[ID_5]"]


def test_fragment_after_clarifications_and_misheard_digits():
    assert replay(
        "Well, your ID number is .", "It's a TZX 9.", "I'm missing part.", "9.4",
        "Could you help me.", "9314",
    )[-1] == "[ID_3]"
    replies = replay(
        "We'd like you to share your telephone number.", "Sure, are you ready.",
        "Yes, please go ahead.", "It's A39.", "139, go ahead.", "4B9.",
        "489, go on.", "2, 9, 0, 4, that's all.",
    )
    assert replies == [
        "Sure, are you ready.", "It's [PHONE_1].", "[PHONE_2].", "[PHONE_3], that's all."
    ]


def test_weak_email_offer_waits_for_spelling():
    # A question and an acknowledgement can precede the actual spelling.
    assert replay(
        "Whether you want to receive a copy by email.", "Should that be capitals?",
        "Okay, go on.", "old B R O O K by E",
    ) == ["Should that be capitals?", "[EMAIL_1]"]
    s = PrivacySession()
    s.agent_said("Would like to receive the tickets via email.")
    assert s.protect("Yes, thanks.").text == "Yes, thanks."
    assert s.protect("okay, M I R A by L").text == "okay, [DETAIL_1]"
    assert not s.mapping


def test_email_hint_does_not_carry_into_another_conversation():
    for reset in ("clear", "expire", "topic"):
        s = PrivacySession()
        s.agent_said("We send a copy by email.")
        s.protect("Thanks.")
        if reset == "clear":
            s.clear()
        elif reset == "expire":
            s.protect("Okay.")
        else:
            s.agent_said("Which station did you need?")
        assert s.protect("Line A B C").text == "Line A B C"


@pytest.mark.parametrize("domain", [
    "at gmail dot com.", "at example dot org", "outlook.com.", "mail dot sample dot net",
    "dot org.", "at city dot co dot uk",
])
def test_domain_in_a_separate_reply(domain):
    answers = replay("Can I have your email?", "rose27", "Go on.", domain)
    assert answers[-1].rstrip(".") == "[EMAIL_2]"
    assert analyze_transcript(domain).safe_transcript == domain


def test_surname_misheard_as_credential_and_followup():
    replies = replay(
        "Can I get a name?", "My name is Jonah Pin. That will be spelled as J-O-N-A.",
        "Jonah.", "PIENN.",
    )
    assert replies[0].startswith("My name is [NAME_1].")
    assert "J-O-N-A" not in replies[0]
    assert replies[1] == "[NAME_3]."


def test_a_real_pin_after_a_name_still_stays_out_of_both_maps():
    s = PrivacySession()
    s.agent_said("Can I have your full name?")
    result = s.protect("My name is Jude. My PIN is 3865.")
    assert "[PIN_1]" in result.text
    assert "3865" not in str(s.mapping) + str(s._by_key) + s.restore(result.text)


def test_follow_the_field_the_caller_actually_supplies():
    replies = replay(
        "May I have your full name and email?", "My name is Mary Moss.",
        "Can you help me to spell.", "Uh, if M-A-R-Y.", "Mary.", "And then MOS.",
    )
    assert replies == ["My name is [NAME_1].", "Uh, if [NAME_2].", "And then [NAME_3]."]


@pytest.mark.parametrize("reply", [
    "Will Turner.", "May King.", "Rose Hill?", "Mira Patel, I paid 73 dollars.",
])
def test_name_can_contain_an_ordinary_word(reply):
    safe = replay("May I have your name?", reply)[0]
    assert safe == re.sub(r"^\w+ \w+", "[NAME_1]", reply)


@pytest.mark.parametrize("question,reply", [
    ("Okay, how many seats?", "Three."), ("What is your budget?", "Two hundred."),
    ("Which station would you like", "Victoria."), ("What time are you leaving", "Ten thirty."),
])
def test_new_question_cancels_unrelated_field(question, reply):
    assert replay("May I have your ID number?", "372.", question, reply)[-1] == reply


@pytest.mark.parametrize("text", [
    "Your ID number is printed on the back.", "Our telephone number is 555-0100.",
    "The train ID is TR229.", "Which train ID was on the board?",
])
def test_statements_and_public_identifiers_are_not_prompts(text):
    assert asked_for(text) is None


def test_one_digit_followed_by_a_topic_switch():
    assert replay(
        "Please confirm your phone number.", "254", "Continue.", "one.",
        "What time are you leaving?", "One.",
    ) == ["[PHONE_1]", "[PHONE_2].", "One."]


@pytest.mark.parametrize("reply", ["P I N 5 7 4 9.", "C V V 4 2 5.", "Q U S 8 1 4."])
def test_ambiguous_spelling_after_an_offer_is_never_restored(reply):
    session = PrivacySession()
    session.agent_said("Would you like us to send that by email?")
    result = session.protect(reply)
    assert result.text == "[DETAIL_1]."
    assert not session.mapping and not session._by_key


def test_email_delivery_does_not_reclassify_a_code():
    s = PrivacySession()
    s.agent_said("I can send the details by email.")
    s.protect("My PIN is")
    s.agent_said("OK.")
    assert s.protect("P I N 5 7 4 9.").text == "[PIN_1]."
    assert not s.mapping and not s._by_key
    assert replay(
        "Can I have your PIN?", "54.", "I will send a receipt by email.", "219.",
    ) == ["[PIN_1].", "[PIN_2]."]


def test_a_name_in_a_phone_reply_does_not_end_the_phone_number():
    assert replay("May I have your phone number?", "My name is Levi Jones and it's 573.",
                  "Continue.", "1162.") == [
        "My name is [NAME_1] and it's [PHONE_1].", "[PHONE_2]."
    ]


@pytest.mark.parametrize("reply", ["Of course, Aubrey Dawn.", "Hang on, Aubrey."])
def test_acknowledgement_before_a_name_does_not_cancel_the_answer(reply):
    assert "Aubrey" not in replay("May I have your name?", reply)[0]


def test_bare_name_readback_and_next_question():
    turns = list(redact_call([
        ("agent", "Can I have a name?"), ("caller", "My name is Lina Moss."),
        ("agent", " lina ."), ("caller", "M-O-S-S."),
        ("agent", "Do you need a hotel?"),
    ]))
    assert turns[2].text == " [NAME_1] ."
    assert turns[2].decision == "REDACT"
    assert turns[4].text == "Do you need a hotel?"


@pytest.mark.parametrize("kind", ["phone", "id_number", "payment_card", "pin", "otp", "cvv"])
def test_every_digit_in_repeated_runs_is_masked(kind):
    from itertools import product

    for parts in product(("one", "oh", "zero", "seven"), repeat=3):
        for separator in (", ", ". "):
            raw = separator.join(parts)
            result = analyze_transcript(raw, expect=kind)
            assert [v for v, _ in result.redaction_map] == [raw]
    for raw in ("Oh, one second.", "One, one hundred pounds.", "One moment."):
        assert analyze_transcript(raw, expect=kind).safe_transcript == raw
