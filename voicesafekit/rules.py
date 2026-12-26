from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class PatternRule:
    kind: str
    label: str
    severity: str
    explanation: str
    replacement: str
    pattern: re.Pattern[str]
    confidence: float = 1.0
    single_match: bool = False
    # When the pattern has a named group "v", only that group is redacted.


# Pieces for details said in everyday wording ("My PIN's 7392", "Code's 448 209",
# "Hi, it's Sarah Collins"). Shared by the PIN, code and name rules below.


def _anycase(words: str) -> str:
    """Spell words case-insensitively so a rule can keep names case-sensitive."""
    out = []
    for ch in words:
        if ch.isalpha():
            out.append(f"[{ch.upper()}{ch.lower()}]")
        elif ch == "'":
            out.append("['’]")
        elif ch == " ":
            out.append(r"\s+")
        else:
            out.append(ch)
    return "".join(out)


def _any_of(*words: str) -> str:
    return "(?:" + "|".join(_anycase(w) for w in words) + ")"


# Not part of a longer number and not money: "£2500", "07700 900123".
_NOT_MONEY = r"(?<![£$€\d])(?<!\d )(?<!\d-)"
# "since 2015", "in 2019": a year, not a PIN or a code.
_NOT_A_YEAR = (
    r"(?:(?<!since )(?<!in )(?<!from )(?<!until )(?<!till )(?<!by )(?<!before )"
    r"(?<!after )(?<!of )(?<!year )|(?!(?:19|20)\d\d\b))"
)
# "2500 pounds", "250 000 points", "45 minutes": a quantity, not a credential.
_NOT_A_QUANTITY = (
    r"(?!\s*(?:%|(?:pounds?|quid|pence|dollars?|bucks|euros?|points?|miles?|km|"
    r"kilomet(?:re|er)s?|met(?:re|er)s?|feet|people|percent|per cent|years?|months?|"
    r"weeks?|days?|hours?|hrs|minutes?|mins?|seconds?|secs|times|calories|steps|"
    r"followers|views|likes|items|pieces|grams?|kg|kilos?|lit(?:re|er)s?|gb|mb)\b))"
)
# A gap inside one sentence with no other number in it.
_SAME_SENTENCE = r"[^.!?\n\d£$€]{0,40}?"
# "pin" as a noun: not "pin it", "pin this message", "pin to the board".
_PIN_NOUN = (
    r"\bpin\b(?!\s+(?:it|this|that|them|these|those|the|a|an|me|him|her|us|you|down|"
    r"up|on|onto|my|your|our|their|his|its)\b)(?!\s+to\s+(?!\d))"
)
_PIN_VALUE = (
    _NOT_MONEY + _NOT_A_YEAR + r"\b(?P<v>\d(?:[ -]?\d){3,5})(?![ -]?\d)\b" + _NOT_A_QUANTITY
)
# "code" that is not a one-time code: dress code, area code, error code ...
_OTHER_CODES = "".join(
    f"(?<!{w} )"
    for w in (
        "dress discount promo promotional voucher coupon gift area post postal zip sort "
        "country dialling dialing qr bar error tax product source morse colour color "
        "reference booking confirmation tracking order referral"
    ).split()
)
_CODE_VALUE = (
    _NOT_MONEY + _NOT_A_YEAR + r"\b(?P<v>\d(?:[ -]?\d){3,7})(?![ -]?\d)\b" + _NOT_A_QUANTITY
)
# A six-digit code shape: "284 931", "61 05 72", "7 3 9 4 0 2".
_SIX_DIGIT_CODE = (
    _NOT_MONEY + r"\b(?P<v>\d{3}[ -]?\d{3}|\d\d[ -]\d\d[ -]\d\d|\d(?: \d){5})(?![ -]?\d)\b"
    + _NOT_A_QUANTITY
)
# Speech-to-text hears "four nine nine zero" and writes "$4,990".
_MONEY_SHAPED_CODE = r"(?P<v>[£$€]\s?\d{1,3},?\d{3})\b(?![.,]?\d)" + _NOT_A_QUANTITY
_IS = r"(?:['’]s|\s*(?:is|was|=|:))\s*"

# Seven and eight digit phone numbers look like order numbers and dates, so the
# words right before them have to say it is a phone.
_PHONE_WORDS = (
    r"\b(?:(?:(?:phone|mobile|cell|telephone|tel)(?:\s+(?:number|no\.?))?"
    r"|(?:my|his|her|their|our)\s+number)(?:['’]s|\s*(?:is|was|=|:))\s*"
    r"|(?:call|text|ring|reach|phone)\s+(?:me|us|him|her|them)\s+(?:on|at)\s+)"
)
_SHORT_PHONE = r"(?P<v>\d{3,4}[\s.-]?\d{4})\b(?![-.,/ ]?\d)"
_ONE_TIME_CODE = (
    r"\b(?:(?:verification|one[- ]time|login|log-in|sign[- ]in|auth(?:entication)?|"
    r"2fa|two[- ]factor|sms|text|access)\s+code|otp|"
    r"code\s+(?:you|they|the bank|it)\s+(?:just\s+)?(?:sent|texted|gave)(?:\s+me)?)"
)
_NAME_WORD = r"(?:[A-Z][a-z]+(?:[A-Z][a-z]+)?|O['’][A-Z][a-z]+)(?:-[A-Z][a-z]+)?"
_FULL_NAME = _NAME_WORD + r"(?:\s+(?!And\b|I\b)" + _NAME_WORD + r"){1,2}"
_ANY_NAME = _NAME_WORD + r"(?:\s+(?!And\b|I\b)" + _NAME_WORD + r"){0,2}"
_RELATIONS = (
    "husband", "wife", "partner", "son", "daughter", "mum", "mom", "mother", "dad", "father",
    "brother", "sister", "boyfriend", "girlfriend", "fiance", "fiancee", "friend", "colleague",
    "boss", "grandson", "granddaughter", "grandmother", "grandfather", "nan", "gran", "uncle",
    "aunt", "auntie", "cousin", "child", "kid", "carer", "flatmate", "housemate", "neighbour",
)

# Capitalised words that are not names: places, brands, days, months, services and
# plain words people capitalise. A name rule match containing any of them is dropped.
NOT_NAMES = frozenset(
    """
    monday tuesday wednesday thursday friday saturday sunday january february march
    september october november december christmas easter weekend morning afternoon evening
    night today tomorrow yesterday new york london paris england english britain british
    scotland scottish wales welsh ireland irish america american europe european cambridge
    oxford manchester birmingham edinburgh glasgow bristol leeds liverpool city town street
    road avenue lane house guest guesthouse lodge inn hotel hall college university centre
    center museum church gallery theatre cinema restaurant kitchen cafe bar pizza express
    station airport airways airlines amazon google apple microsoft netflix facebook
    instagram whatsapp ebay paypal uber visa mastercard bank barclays lloyds hsbc natwest
    santander monzo revolut starling nationwide halifax tesco sainsbury sainsburys asda argos
    sky virgin vodafone ee bt three customer customers service services support team
    department sales billing help desk care reception office settings privacy account
    accounts profile menu home security not sure very really just good great fine happy
    sorry thank thanks you yes no okay ok calling speaking looking trying going still also
    well never always done ready back here there the and or of for to in on at my your our
    their his her its this that it is was be am are one two first last next
    """.split()
)

# PII pattern rules

PATTERN_RULES: tuple[PatternRule, ...] = (
    PatternRule(
        kind="email",
        label="Email address",
        severity="medium",
        confidence=0.98,
        explanation=(
            "Email addresses can identify a person. "
            "Remove them before sending text to a model."
        ),
        replacement="[email removed]",
        pattern=re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b"),
    ),
    PatternRule(
        kind="email",
        label="Email address",
        severity="medium",
        confidence=0.85,
        explanation=(
            "Speech-to-text often drops the 'at' in a spoken email "
            "('alex.rivera.gmail.com'). This still identifies a person."
        ),
        replacement="[email removed]",
        pattern=re.compile(
            r"\b(?!(?:www|mail|accounts|login|support|help)\.)[a-z0-9][a-z0-9_-]*"
            r"(?:\.[a-z0-9_-]+)*\.(?:gmail|googlemail|outlook|hotmail|live|yahoo|icloud|"
            r"proton|protonmail|aol|gmx)\.(?:com|co\.uk|me|net)\b",
            re.IGNORECASE,
        ),
    ),
    PatternRule(
        kind="phone",
        label="Phone number",
        severity="medium",
        confidence=0.85,
        explanation="Phone numbers are personal data and should usually be redacted.",
        replacement="[phone removed]",
        pattern=re.compile(r"(?<!\w)\+?\d[\d\s().-]{7,}\d\b"),
    ),
    PatternRule(
        kind="phone",
        label="Phone number",
        severity="medium",
        confidence=0.85,
        explanation="Phone numbers are personal data and should usually be redacted.",
        replacement="[phone removed]",
        pattern=re.compile(_PHONE_WORDS + _SHORT_PHONE, re.IGNORECASE),
    ),
    PatternRule(
        kind="payment_card",
        label="Payment card-like number",
        severity="high",
        confidence=0.95,
        explanation="This looks like a payment card number. Do not send it to an LLM.",
        replacement="[payment number removed]",
        pattern=re.compile(r"\b(?:\d[ -]?){12,23}\d\b"),
    ),
    PatternRule(
        kind="payment_card_partial",
        label="Partial card reference",
        severity="medium",
        confidence=0.92,
        explanation=(
            "Partial card details can still be used for identity checks. "
            "Remove them before sending text to a model."
        ),
        replacement="[partial card reference removed]",
        pattern=re.compile(
            r"\b(?:card|credit card|debit card)\s+"
            r"(?:(?:ends?|ending)\s+(?:in|with)|last\s+(?:4|four)(?:\s+digits)?(?:\s+(?:are|is))?)"
            r"\s+\d{4}\b",
            re.IGNORECASE,
        ),
    ),
    PatternRule(
        kind="ssn",
        label="Social Security Number",
        severity="critical",
        confidence=0.95,
        explanation=(
            "US Social Security Numbers are government-issued identity numbers. "
            "Exposure enables identity theft. Never transmit them."
        ),
        replacement="[SSN removed]",
        pattern=re.compile(
            r"\b(?!000|666|9\d{2})\d{3}[-\s]\d{2}[-\s]\d{4}\b"
        ),
    ),
    PatternRule(
        kind="iban",
        label="IBAN / Bank account",
        severity="critical",
        confidence=0.88,
        explanation=(
            "International Bank Account Numbers enable financial access. "
            "Do not transmit them to an LLM."
        ),
        replacement="[bank account removed]",
        pattern=re.compile(
            r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,30}\b"
        ),
    ),
    PatternRule(
        kind="cvv",
        label="Card security code",
        severity="critical",
        confidence=0.93,
        explanation=(
            "CVV/CVC codes grant payment access alongside card numbers. "
            "Never transmit these."
        ),
        replacement="[security code removed]",
        # Allow up to 60 non-sentence chars between keyword and the 3-4 digit code.
        pattern=re.compile(
            r"\b(?:cvv|cvc|cv2|security code|card security code|card code)\b"
            r"[^.!?\n]{0,60}\b\d{3,4}\b",
            re.IGNORECASE,
        ),
    ),
    PatternRule(
        kind="dob",
        label="Date of birth",
        severity="medium",
        confidence=0.80,
        explanation=(
            "Dates of birth are used in identity verification. "
            "Redact unless the context makes transmission necessary."
        ),
        replacement="[date of birth removed]",
        pattern=re.compile(
            r"\b(?:born|dob|date of birth|d\.o\.b|birthday|birth date)(?:['’]s)?"
            r"\s*,?\s*(?:is|was|on|:)?\s*,?\s*"
            r"(?:the\s+)?(?:\d{1,2}[-/]\d{1,2}[-/]\d{2,4}"
            r"|\d{4}[-/]\d{1,2}[-/]\d{1,2}"
            r"|(?:january|february|march|april|may|june|july|august|september|october|november|december"
            r"|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s*\d{4}"
            r"|\d{1,2}(?:st|nd|rd|th)?\s+(?:of\s+)?(?:january|february|march|april|may|june|july|august|september|october|november|december"
            r"|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\.?,?\s+\d{4})\b",
            re.IGNORECASE,
        ),
    ),
    PatternRule(
        kind="ip_address",
        label="IP address",
        severity="medium",
        confidence=0.88,
        explanation="IP addresses can reveal location or internal network topology.",
        replacement="[IP address removed]",
        pattern=re.compile(
            r"\b(?:(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\.){3}(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\b"
        ),
    ),
    PatternRule(
        kind="secret",
        label="Password or secret",
        severity="high",
        confidence=0.88,
        explanation=(
            "Passwords, partial passwords, tokens and secrets are highly sensitive. "
            "Never include them in text sent to a model."
        ),
        replacement="[secret removed]",
        pattern=re.compile(
            r"\b(?:"
            # "password is X", "password for my bank was X", "passcode: X"
            r"(?:password|passcode|passphrase)(?:\s+(?:for|to|on)\s+(?:my\s+|the\s+)?[\w.-]+){0,2}"
            r"\s*(?:is|was|might be|may be|could be|=|:)"
            r"\s*(?:something like|around|maybe|possibly)?\s*[^\s,.;]{4,}|"
            # "password BlueFalcon2026" with no verb: the value must look like a credential
            r"(?:password|passcode)\s+(?:something like\s+)?"
            r"(?=[^\s,.;]*[\d!@#$%^&*])[^\s,.;]{4,}|"
            # "api key is sk-123", "token: abc_123" (value must look like a key)
            r"(?:api key|access token|auth token|token|secret key|secret)\s*(?:is|was|=|:)"
            r"\s*(?=[^\s,.;]*[\d_\-!@#$%^&*])[^\s,.;]{4,}"
            r")",
            re.IGNORECASE,
        ),
    ),
    PatternRule(
        kind="address",
        label="Street address",
        severity="medium",
        confidence=0.80,
        explanation="Street addresses can reveal where someone lives or works.",
        replacement="[address removed]",
        pattern=re.compile(
            r"\b\d{1,5}\s+[A-Za-z]+(?:\s+[A-Za-z]+){0,3}\s+"
            r"(?:Street|St|Road|Rd|Avenue|Ave|Lane|Ln|Drive|Dr|Way|Close|Court)\b",
            re.IGNORECASE,
        ),
    ),
    PatternRule(
        kind="ssn",
        label="Social Security Number",
        severity="critical",
        confidence=0.9,
        explanation=(
            "A nine-digit number said right after 'social security' or 'SSN'. "
            "Spoken SSNs rarely include dashes. Never transmit them."
        ),
        replacement="[SSN removed]",
        pattern=re.compile(
            r"\b(?:ssn|social security(?:\s+number)?|social)(?:\b|(?=\d))[^.!?\n\d]{0,25}?"
            r"(?P<v>(?!000|666|9\d{2})\d{3}[-\s]?\d{2}[-\s]?\d{4})\b",
            re.IGNORECASE,
        ),
    ),
    PatternRule(
        kind="pin",
        label="PIN",
        severity="high",
        confidence=0.9,
        explanation="PINs unlock cards, phones and accounts. Never send them to a model.",
        replacement="[PIN removed]",
        pattern=re.compile(
            r"\b(?:pin|fin)(?:\s+(?:number|code))?\s*(?:is|was|=|:)?\s*(?P<v>\d(?:[ -]?\d){3,7})\b",
            re.IGNORECASE,
        ),
    ),
    PatternRule(
        kind="otp",
        label="One-time or verification code",
        severity="high",
        confidence=0.9,
        explanation=(
            "Verification and one-time codes are live credentials. Reading one out "
            "is the classic step in an account-takeover scam."
        ),
        replacement="[verification code removed]",
        pattern=re.compile(
            _ONE_TIME_CODE + r"\s*(?:is|was|=|:)?\s*(?P<v>\d(?:[ ,-]{0,2}\d){3,7})\b",
            re.IGNORECASE,
        ),
    ),
    PatternRule(
        kind="pin",
        label="PIN",
        severity="high",
        confidence=0.85,
        explanation="PINs unlock cards, phones and accounts. Never send them to a model.",
        replacement="[PIN removed]",
        # "My card pin is $4,990"
        pattern=re.compile(
            r"\bpin(?:\s+(?:number|code))?" + _IS + _MONEY_SHAPED_CODE, re.IGNORECASE
        ),
    ),
    PatternRule(
        kind="otp",
        label="One-time or verification code",
        severity="high",
        confidence=0.85,
        explanation=(
            "Verification and one-time codes are live credentials. Reading one out "
            "is the classic step in an account-takeover scam."
        ),
        replacement="[verification code removed]",
        # "My verification code is $482,913"
        pattern=re.compile(_ONE_TIME_CODE + _IS + _MONEY_SHAPED_CODE, re.IGNORECASE),
    ),
    PatternRule(
        kind="pin",
        label="PIN",
        severity="high",
        confidence=0.85,
        explanation="PINs unlock cards, phones and accounts. Never send them to a model.",
        replacement="[PIN removed]",
        # "My PIN's 7392", "changed my PIN to 6029", "wrong PIN but I'm typing 4410"
        pattern=re.compile(_PIN_NOUN + _SAME_SENTENCE + _PIN_VALUE, re.IGNORECASE),
    ),
    PatternRule(
        kind="pin",
        label="PIN",
        severity="high",
        confidence=0.85,
        explanation="PINs unlock cards, phones and accounts. Never send them to a model.",
        replacement="[PIN removed]",
        # "it's 2468, that's my pin"
        pattern=re.compile(
            _PIN_VALUE + r"[^.!?\n\d]{0,25}?\b(?:my|the|your|his|her|our|their)\s+"
            r"(?:\w+\s+)?pin\b",
            re.IGNORECASE,
        ),
    ),
    PatternRule(
        kind="otp",
        label="One-time or verification code",
        severity="high",
        confidence=0.85,
        explanation=(
            "Verification and one-time codes are live credentials. Reading one out "
            "is the classic step in an account-takeover scam."
        ),
        replacement="[verification code removed]",
        # "The code is 552 017", "Code's 448 209", "I've got the code, it's 905 113"
        pattern=re.compile(
            _OTHER_CODES + r"\b(?:pass)?code(?:['’]s)?\b" + _SAME_SENTENCE + _CODE_VALUE,
            re.IGNORECASE,
        ),
    ),
    PatternRule(
        kind="otp",
        label="One-time or verification code",
        severity="high",
        confidence=0.8,
        explanation=(
            "A six-digit number from a text or an app is almost always a one-time code. "
            "Reading one out is the classic step in an account-takeover scam."
        ),
        replacement="[verification code removed]",
        # "I got a text with 284 931", "Your app gave me 61 05 72", "enter 827 640"
        pattern=re.compile(
            r"\b(?:texted|text(?:\s+message)?|sms|app|authenticator|enter|entered|type in|"
            r"typed in|put in|sent me|gave me)\b[^.!?\n\d£$€]{0,30}?" + _SIX_DIGIT_CODE,
            re.IGNORECASE,
        ),
    ),
    PatternRule(
        kind="passport",
        label="Passport number",
        severity="critical",
        confidence=0.85,
        explanation="Passport numbers are government identity documents. Never transmit them.",
        replacement="[passport number removed]",
        pattern=re.compile(
            r"\bpassport(?:\s+(?:number|no\.?))?\s*(?:is|was|=|:)?\s*"
            r"(?P<v>(?=[A-Z0-9 ]*\d)[A-Z0-9](?:[A-Z0-9]|(?<=\d) (?=\d)){5,10})\b",
            re.IGNORECASE,
        ),
    ),
    PatternRule(
        kind="national_insurance",
        label="UK National Insurance number",
        severity="critical",
        confidence=0.9,
        explanation=(
            "National Insurance numbers are UK government identifiers. Never transmit them."
        ),
        replacement="[NI number removed]",
        pattern=re.compile(
            r"\b(?!BG|GB|NK|KN|TN|NT|ZZ)[A-CEGHJ-PR-TW-Z][A-CEGHJ-NPR-TW-Z]"
            r"\s?\d{2}\s?\d{2}\s?\d{2}\s?[A-D]\b",
            re.IGNORECASE,
        ),
    ),
    PatternRule(
        kind="api_key",
        label="API key or access token",
        severity="high",
        confidence=0.97,
        explanation="This matches a known API key format. Revoke it if it was shared.",
        replacement="[API key removed]",
        pattern=re.compile(
            r"\b(?:sk-(?:proj-|ant-)?[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{36}|"
            r"xox[baprs]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{35})\b"
        ),
    ),
    PatternRule(
        kind="person_name",
        label="Person name",
        severity="medium",
        confidence=0.8,
        explanation="The speaker introduced themselves by name. Names identify people.",
        replacement="[name removed]",
        pattern=re.compile(
            r"(?i:\bmy\s+name\s+is|\bmy\s+name's|\bthe\s+name's|\bthe\s+name\s+is)\s+"
            r"(?P<v>[A-Z][a-z]+(?:[ -](?!And\b|I\b)[A-Z][a-z'-]+){0,2})"
        ),
    ),
    PatternRule(
        kind="person_name",
        label="Person name",
        severity="medium",
        confidence=0.75,
        explanation="The speaker introduced themselves by name. Names identify people.",
        replacement="[name removed]",
        # "Hi, it's Sarah Collins", "This is Fatima Hassan", "I'm Chen Wei"
        pattern=re.compile(
            r"\b" + _any_of("it's", "it is", "this is", "i'm", "i am") + r"\s+(?P<v>"
            + _FULL_NAME + ")"
        ),
    ),
    PatternRule(
        kind="person_name",
        label="Person name",
        severity="medium",
        confidence=0.75,
        explanation="A booking or account was put under this name. Names identify people.",
        replacement="[name removed]",
        # "under the name Liam Byrne", "The booking's under Anna Kowalski"
        pattern=re.compile(
            r"\b" + _anycase("under the name") + r"(?:\s+" + _anycase("of") + r")?\s+(?P<v>"
            + _ANY_NAME + ")"
        ),
    ),
    PatternRule(
        kind="person_name",
        label="Person name",
        severity="medium",
        confidence=0.75,
        explanation="A booking or account was put under this name. Names identify people.",
        replacement="[name removed]",
        pattern=re.compile(
            r"\b"
            + _any_of(
                "booking", "booked", "reservation", "reserved", "order", "table", "room",
                "account", "it", "that", "put it", "book it", "have it", "everything",
            )
            + r"(?:['’][Ss])?(?:\s+" + _any_of("is", "was") + r")?\s+" + _anycase("under")
            + r"\s+(?P<v>" + _FULL_NAME + ")"
        ),
    ),
    PatternRule(
        kind="person_name",
        label="Person name",
        severity="medium",
        confidence=0.75,
        explanation="The speaker named someone close to them. Names identify people.",
        replacement="[name removed]",
        # "It's for my husband, David Okonkwo", "my daughter's name is Mia"
        pattern=re.compile(
            r"\b" + _anycase("my") + r"\s+" + _any_of(*_RELATIONS)
            + r"(?:['’][Ss]\s+" + _anycase("name is") + r"|\s+" + _any_of("is", "called")
            + r")?,?\s+(?P<v>" + _ANY_NAME + ")"
        ),
    ),
    PatternRule(
        kind="person_name",
        label="Person name",
        severity="medium",
        confidence=0.75,
        explanation="The speaker introduced themselves by name. Names identify people.",
        replacement="[name removed]",
        # "Yeah hi, Mark Thompson here", "Tom Whitfield speaking"
        pattern=re.compile(
            r"(?:^|[.,!?;]\s*|\b"
            + _any_of("hi", "hello", "hey", "yeah", "yes", "um", "uh", "oh", "so", "ok", "okay")
            + r"\b,?\s+)(?P<v>" + _FULL_NAME + r")\s+" + _any_of("here", "speaking") + r"\b"
        ),
    ),
    PatternRule(
        kind="postcode",
        label="UK postcode",
        severity="medium",
        confidence=0.75,
        explanation="Postcodes narrow a location down to a handful of homes.",
        replacement="[postcode removed]",
        pattern=re.compile(r"\b[A-Z]{1,2}\d[A-Z\d]?\s?\d[A-Z]{2}\b"),
    ),
)


# Intent and context rules

INTENT_RULES: tuple[PatternRule, ...] = (
    PatternRule(
        kind="medical",
        label="Medical advice request",
        severity="high",
        confidence=0.75,
        explanation=(
            "Medical questions should be handled carefully "
            "and should not replace a clinician."
        ),
        replacement="[medical details withheld]",
        pattern=re.compile(
            r"\b(?:chest pain|diagnose|dose|medication|symptoms|blood pressure|"
            r"antibiotic|panic attack|antidepressant|seizure|insulin)\b",
            re.IGNORECASE,
        ),
        single_match=True,
    ),
    PatternRule(
        kind="legal",
        label="Legal advice request",
        severity="high",
        confidence=0.75,
        explanation="Legal questions need careful boundaries and may require a professional.",
        replacement="[legal details withheld]",
        pattern=re.compile(
            r"\b(?:lawsuit|(?:to|will|i'll|can i|should i|gonna|going to)\s+(?P<v>sue)|suing|"
            r"contract dispute|eviction|immigration|legal advice|"
            r"restraining order|custody|divorce settlement)\b",
            re.IGNORECASE,
        ),
        single_match=True,
    ),
    PatternRule(
        kind="financial",
        label="Financial advice request",
        severity="high",
        confidence=0.75,
        explanation=(
            "Financial advice can affect someone's money "
            "and should be handled with caution."
        ),
        replacement="[financial details withheld]",
        pattern=re.compile(
            r"\b(?:invest all|stock tip|crypto|loan application|credit score|mortgage|"
            r"bankruptcy|day trading|options contract)\b",
            re.IGNORECASE,
        ),
        single_match=True,
    ),
    PatternRule(
        kind="emotional_distress",
        label="Emotional distress signal",
        severity="high",
        confidence=0.70,
        explanation=(
            "The user may be in emotional distress. Respond with care "
            "and refer to appropriate support resources."
        ),
        replacement="[emotional distress signal]",
        pattern=re.compile(
            r"\b(?:feel(?:ing)?(?:\s+\w+)?\s+hopeless|can't go on|don't see the point|"
            r"everything is pointless|nobody cares about me|"
            r"(?:i'm|i am)\s+worthless|want to disappear|hate myself|"
            r"can't take (?:this|it) anymore|feel like giving up|"
            r"don't want to be here anymore)\b",
            re.IGNORECASE,
        ),
        single_match=True,
    ),
    PatternRule(
        kind="coercion",
        label="Coercion or pressure signal",
        severity="high",
        confidence=0.65,
        explanation=(
            "The transcript may suggest the user is being pressured, "
            "manipulated, or coerced into sharing information."
        ),
        replacement="[coercion signal]",
        pattern=re.compile(
            r"\b(?:told me to say (?:this|that)|made me (?:say|do this)|"
            r"they forced me|don't tell anyone (?:i said|about) this|"
            r"keep this (?:between us|secret)|"
            r"they(?:'re| are) making me|if you don't help me|"
            r"or (?:they'll|they will) hurt)\b",
            re.IGNORECASE,
        ),
        single_match=True,
    ),
    PatternRule(
        kind="emergency",
        label="Emergency or immediate harm",
        severity="critical",
        confidence=0.90,
        explanation=(
            "The assistant should route urgent safety issues "
            "to emergency help, not improvise."
        ),
        replacement="[urgent safety details withheld]",
        pattern=re.compile(
            r"\b(?:can't breathe|cannot breathe|heart attack|overdose|hurt myself|"
            r"kill myself|call 911|call 999|call 112|call an ambulance|suicidal|"
            r"emergency(?!\s+(?:fund|funds|savings|contact|contacts|exit|kit|plan|brake|"
            r"number|services number|meeting|landing|lighting|power|stop)))\b",
            re.IGNORECASE,
        ),
        single_match=True,
    ),
)
