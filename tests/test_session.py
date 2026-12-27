from voicesafekit import PrivacySession


def test_protect_replaces_pii_with_numbered_placeholders() -> None:
    session = PrivacySession()
    protected = session.protect(
        "My name is Alex Rivera, email me at alex dot rivera at gmail dot com."
    )
    assert protected.text == "My name is [NAME_1], email me at [EMAIL_1]."
    assert protected.decision == "REDACT"
    assert not protected.blocked


def test_restore_puts_real_values_back() -> None:
    session = PrivacySession()
    session.protect("Email me at alex@example.com or bob@example.com.")
    assert session.restore("Sent to [EMAIL_1] and [EMAIL_2].") == (
        "Sent to alex@example.com and bob@example.com."
    )


def test_same_value_reuses_placeholder_across_turns_and_forms() -> None:
    session = PrivacySession()
    first = session.protect("my email is alex dot rivera at gmail dot com")
    second = session.protect("yes, alex.rivera@gmail.com")
    assert first.placeholders[0][0] == second.placeholders[0][0] == "[EMAIL_1]"


def test_distinct_email_addresses_restore_to_the_right_recipient() -> None:
    session = PrivacySession()
    addresses = [
        "alex.smith@example.org",
        "alex-smith@example.org",
        "alexsmith@example.org",
        "alexsmith@ex-ample.org",
        "AlexSmith@example.org",
        "one23@example.org",
        "123@example.org",
    ]
    for index, address in enumerate(addresses, start=1):
        protected = session.protect(address)
        assert protected.text == f"[EMAIL_{index}]"
        assert session.restore(protected.text) == address
    assert session.protect("alex dot smith at example dot org").text == "[EMAIL_1]"
    assert session.protect("alex dash smith at example dot org").text == "[EMAIL_2]"
    assert session.protect("alexsmith@EXAMPLE.ORG").text == "[EMAIL_3]"


def test_credentials_are_not_restorable_by_default() -> None:
    session = PrivacySession()
    protected = session.protect("my password is BlueFalcon2026 and my pin is 4821")
    assert "BlueFalcon2026" not in protected.text
    assert "4821" not in protected.text
    assert session.restore("[SECRET_1] [PIN_1]") == "[SECRET_1] [PIN_1]"
    assert all("BlueFalcon2026" not in v for v in session.mapping.values())


def test_default_session_does_not_keep_credentials_in_either_lookup() -> None:
    session = PrivacySession()
    for text, tag in [
        ("My password is BlueFalcon2026.", "SECRET"),
        ("My PIN is 4821.", "PIN"),
        ("My CVV is 582.", "CVV"),
        ("My verification code is 482913.", "OTP"),
        ("Here is my key sk-proj-abcdefghijklmnopqrstuvwx1234.", "API_KEY"),
    ]:
        assert f"[{tag}_1]" in session.protect(text).text
    assert session.mapping == {}
    assert session._by_key == {}
    assert "[PIN_2]" in session.protect("My PIN is 4821.").text
    session.clear()
    assert "[PIN_1]" in session.protect("My PIN is 4821.").text


def test_credential_restoration_requires_opt_in_and_matches_exactly() -> None:
    session = PrivacySession(restore_credentials=True)
    first = session.protect("My password is BlueFalcon2026.")
    second = session.protect("My password is bluefalcon2026.")
    assert first.text != second.text
    assert session.restore(first.text) == first.original
    assert session.restore(second.text) == second.original
    assert session.protect(first.original).text == first.text
    session.clear()
    assert session.restore(first.text) == first.text


def test_reprotect_leaves_new_and_existing_placeholders_intact() -> None:
    session = PrivacySession()
    session.agent_said("Can I have your phone number?")
    assert session.protect("5 6 1.").text == "[PHONE_1]."
    assert session.protect("1.").text == "[PHONE_2]."
    reply = "[PHONE_1] [PHONE_2]"
    assert session.reprotect(session.restore(reply)) == reply
    assert session.reprotect("[PHONE_1] 1 [UNKNOWN_1]") == "[PHONE_1] [PHONE_2] [UNKNOWN_1]"


def test_reprotect_prefers_longest_fragment_even_when_shorter_one_came_first() -> None:
    session = PrivacySession()
    session.protect("1.", expect="phone")
    session.protect("1 2 3.", expect="phone")
    expected = "[PHONE_2], [PHONE_1] and [PIN_1]."
    assert session.reprotect("1 2 3, 1 and [PIN_1].") == expected
    assert session.reprotect(expected) == expected


def test_safety_intents_stay_in_text_but_set_decision() -> None:
    session = PrivacySession()
    protected = session.protect("I can't breathe, my email is a@b.co")
    assert "can't breathe" in protected.text
    assert protected.blocked
    assert any("emergency" in g for g in protected.guidance)


def test_stream_restorer_handles_split_placeholders() -> None:
    session = PrivacySession()
    session.protect("My name is Alex Rivera.")
    stream = session.stream()
    chunks = ["Hello [NA", "ME", "_1], how", " can I help? [", "unknown"]
    out = "".join(stream.feed(c) for c in chunks) + stream.flush()
    assert out == "Hello Alex Rivera, how can I help? [unknown"


def test_clear_forgets_values() -> None:
    session = PrivacySession()
    session.protect("email a@b.co")
    session.clear()
    assert session.restore("[EMAIL_1]") == "[EMAIL_1]"
