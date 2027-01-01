"""Call-aware redaction: what the agent just asked tells you what the caller is saying.

On real phone calls people rarely say a long number in one breath. They say
"3 9 5 5." and wait, then "1 8 7 1.", and they spell names letter by letter:
"h u g h." Each piece on its own looks like nothing, so a detector that reads one
turn at a time lets almost all of it through.

The agent's previous turn fixes that. After "Can I have your ID number?", digits
in the next few caller turns are the ID number. ``CallContext`` keeps that state
for a conversation; ``context_findings`` marks the pieces in one caller turn.
``PrivacySession`` uses both when you tell it what the agent said with
``session.agent_said(text)``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from voicesafekit.models import AnalysisResult, Finding
from voicesafekit.rules import INTENT_RULES, NOT_NAMES, SPOKEN_REPLY

_INTENT_KINDS = frozenset(rule.kind for rule in INTENT_RULES)

# What the agent can ask for. First match wins, so specific asks come first.
_ASKS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (kind, re.compile(pattern, re.IGNORECASE))
    for kind, pattern in (
        ("cvv", r"security code|\bcv[cv]2?\b|(three|3|four|4) digits on the back"),
        ("pin", r"\bpin\b"),
        (
            "otp",
            r"\b(one[- ]time|verification|confirmation|access|sms|text(ed)?|security)\s+"
            r"(pass)?code\b|\bpasscode\b|\botp\b|\bcode (we|i|that we|that i) (just )?"
            r"(sent|texted|emailed)",
        ),
        (
            "payment_card",
            r"\b(card|credit|debit)( card)? number\b|\blong number on\b|"
            r"\b(visa|mastercard|amex)\b",
        ),
        ("ssn", r"social security|\bssn\b"),
        ("national_insurance", r"national insurance|\bni number\b"),
        ("passport", r"\bpassport\b"),
        ("dob", r"date of birth|\bbirthday\b|\bdob\b|when were you born"),
        ("email", r"\be-?mail\b"),
        ("postcode", r"\b(post ?code|zip ?code|zip)\b"),
        (
            "vehicle_plate",
            r"\bplate\b|\b(car|vehicle) registration\b|\bregistration number\b|"
            r"\b(?:car|vehicle) number\b|\breg number\b",
        ),
        (
            "phone",
            r"\b(phone|telephone|mobile|cell|callback|call ?back)( number)?\b|"
            r"\bcontact (number|details)\b|"
            r"\bnumber (to|we can|i can) (call|reach|text)\b|\byour[\s.,]+number\b",
        ),
        (
            "id_number",
            r"\b(i\.? ?d\.?|identification|identity|membership|member|account|customer|"
            r"policy|licen[cs]e)( card)? (number|no)\b|"
            r"\byour[\s,]+(?:(?:uh|um|erm)[\s,]+)?"
            r"(?:(?:member|customer|user|account|student|personal|train|travel|passenger)\s+)?"
            r"i\.? ?d\b",
        ),
        ("address", r"\b(home|street|postal|billing|delivery|your) address\b"),
        (
            "person_name",
            r"\b(your|the caller'?s)[\s.,]+(full |first |last |sur|given |family |middle )?name\b|"
            r"\b(?:have|get|take|confirm|know|spell) the name\b(?! (?:of|for this))|"
            r"\bsurname\b|\b(first|last|full|family) name\b|"
            r"\bname (for|on|under) (the|your|this|a)\b|\ba name\b|\bwhat name\b|"
            r"\bname (is|was) (the|this|it) (booking|reservation|order|account)\b|"
            r"\bwho (am i|i am) speaking\b|\bspell your\b",
        ),
    )
)

# The agent is asking, not telling ("Your reference number is ..." is not a question).
_REQUEST = re.compile(
    r"\?|\b(may|can|could|would) (i|we|you)\b|\bplease\b|\bwhat(?:'s| is| was)\b|"
    r"\bshare your\b|\btell me\b|\bgive me\b|\bprovide\b|\bspell\b|\bread (me |out )?(the|your)\b|"
    r"\bconfirm\b|\bgo ahead\b|\benter\b|"
    r"\b(needs?|have|get|take|know|grab|want|just)\b[^.?!]{0,20}\b(your|a|an)\b",
    re.IGNORECASE,
)

# ASR often ends a prompt with a period where a question mark would go.
# Only accept an unfinished field, never a statement with a value after it.
_OPEN_FIELD = re.compile(
    r"\byour\s+(?:i\.? ?d\.?|identification|phone|telephone|mobile|account|membership)"
    r"\s+number\s+is[\s.,:…-]*$", re.I,
)
# Offering to send something by email is weaker than explicitly asking for
# an address. Wait for an actual spelling before treating replies as email.
_EMAIL_OFFER = re.compile(
    r"\b(?:want|like|send|receive|get|deliver)\b[^.!?]{0,72}\b(?:by|via) e[ -]?mail\b", re.I,
)
_CODE_FIELD = re.compile(
    r"\b(?:p[ .-]*i[ .-]*n|c[ .-]*v[ .-]*[vc]|o[ .-]*t[ .-]*p|"
    r"(?:verification|security|one[ -]time) code)\b", re.I,
)
_SPELLED_RUN = re.compile(r"\b[a-z](?:[\s,.-]+[a-z]){2}\b", re.I)
# Topic changes survive missing punctuation and leading acknowledgements
# such as "okay, how many seats". Do not resume an old ID for a price.
_DIGIT_ASK = re.compile(r"\b(?:digits?|letters?|characters?|figures?)\b", re.I)
_OTHER_QUESTION = re.compile(
    r"\b(?:how (?:many|much|long)|what time|which (?:city|station|hotel|train|venue)|"
    r"(?:what|where) (?:is|was) (?:the|your) (?:budget|cost|total|destination|bill)|"
    r"what does (?:the|your) (?:bill|invoice|receipt) say|"
    r"when (?:is|was) (?:the|your) (?:meeting|booking|appointment))\b", re.I,
)


# The agent has moved on: the detail is done (or was refused).
_MOVING_ON = re.compile(
    r"\b(anything else|is there anything|you'?re welcome|have a (nice|good|great)|"
    r"(booking|reservation|order) (has been|is|was) (made|booked|confirmed|done|complete)|"
    r"reference (number|code) is|goodbye|bye|thank you for (calling|choosing|using)|"
    r"(?:booking|reservation) (?:is|was|has been) (?:a )?successful|"
    r"how (?:else )?(?:can|may) (?:i|we) (?:help|assist))\b",
    re.IGNORECASE,
)

_KEEP_GOING = re.compile(
    r"\b(spell|repeat|again|go (on|ahead)|continue|carry on|rest|next|remaining|last|"
    r"first|the others?|got (it|that)|okay|ok|alright|right|yes|mhm|uh-huh|sorry|"
    r"pardon|slowly|one more time|then)\b",
    re.IGNORECASE,
)

# "Can you spell that?" with no kind named: the caller is back on the last detail.
_RESUME = re.compile(
    r"\b(spell|repeat|say (it|that) again|one more time|the rest|go ahead|continue|"
    r"carry on|slowly|need (?:that|the same) (?:detail|number|information))\b",
    re.IGNORECASE,
)
# A caller turn that is a question or a refusal, not an answer: no word guessing.
_NOT_AN_ANSWER = re.compile(
    r"\?|\b(i would like|i'd like|i want|i'm looking|i am looking|i'm also|can you|could you|"
    r"do you|is there|are there|what|which|where|when|how|why|don't|do not|prefer not|"
    r"rather not|looking for|also|i will|i'll|make sure|book|booking|no thanks|"
    r"not (?:comfortable|necessary|interested)|won't be necessary|written (?:it|everything) "
    r"down|can't (?:share|give)|not willing|refuse|i(?:'m| am) looking)\b",
    re.IGNORECASE,
)

# A number followed by one of these is a time or an amount ("9 15 p m", "five nights").
_UNITS = frozenset(
    """pm am o'clock oclock minute minutes min mins second seconds hour hours
    night nights day days week
    weeks people persons person adults guests star stars pounds pound dollars dollar quid
    percent tickets ticket rooms room seats""".split()
)

# Kinds where the value is made of words (names, emails, addresses), not just characters.
_WORD_KINDS = frozenset({"person_name", "email", "address"})

_KIND_INFO: dict[str, tuple[str, str, str]] = {
    # kind: (label, severity, replacement)
    "private_fragment": ("Spelled detail", "medium", "[detail removed]"),
    "cvv": ("Card security code", "critical", "[security code removed]"),
    "pin": ("PIN", "high", "[PIN removed]"),
    "otp": ("One-time or verification code", "high", "[verification code removed]"),
    "payment_card": ("Payment card number", "high", "[payment number removed]"),
    "ssn": ("Social Security Number", "critical", "[SSN removed]"),
    "national_insurance": ("National Insurance number", "high", "[NI number removed]"),
    "passport": ("Passport number", "critical", "[passport number removed]"),
    "dob": ("Date of birth", "medium", "[date of birth removed]"),
    "email": ("Email address", "medium", "[email removed]"),
    "postcode": ("Postcode", "medium", "[postcode removed]"),
    "vehicle_plate": ("Number plate", "medium", "[number plate removed]"),
    "phone": ("Phone number", "medium", "[phone removed]"),
    "id_number": ("ID number", "high", "[ID number removed]"),
    "address": ("Street address", "medium", "[address removed]"),
    "person_name": ("Person name", "medium", "[name removed]"),
}

EXPECTABLE_KINDS = frozenset(_KIND_INFO)

_NUMBER_WORDS = frozenset(
    """zero nought naught oh one two three four five six seven eight nine ten eleven twelve thirteen
    fourteen fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty
    seventy eighty ninety hundred thousand double triple treble""".split()
)
_SPELLING = frozenset(
    """alpha alfa bravo charlie delta echo foxtrot golf hotel india juliet juliett kilo
    lima mike november oscar papa quebec romeo sierra tango uniform victor whiskey whisky
    xray yankee zulu""".split()
)
# Tokens that are only part of a value when something else in the run is.
_AMBIGUOUS = frozenset({"oh", "a", "i", "one"})
# Allowed between two pieces of one value: "3 9 5 5 and then 1 8 7 1", "k for kitty".
_JOINERS = frozenset(
    """and then for as in like is dash hyphen space followed by after that next it's its
    at dot underscore""".split()
)
# Email domains stay inside the email's run.
_EMAIL_PARTS = frozenset(
    """at dot gmail yahoo outlook hotmail icloud live aol proton protonmail mail com co
    uk net org edu""".split()
)
# Domain-only continuations are common after a caller pauses at the @.
_DOMAIN_REPLY = re.compile(
    r"\s*(?:(?:at\b|@)\s*)?(?:[a-z0-9-]{1,63}\s*(?:\.|\bdot\b)\s*){1,3}"
    r"(?:com|org|net|edu|co|uk|io|gov|de|fr|ca|au|me|us|in)[.!?,\s]*", re.I,
)
_DOMAIN_SUFFIX = re.compile(r"\s*dot\s+(?:com|org|net|edu|co|uk|io|gov)[.!?,\s]*", re.I)
# Words that introduce the value itself in name answers: "my name is ...", "it's ...".
_SELF_NAME = re.compile(r"\bmy (?:full |first |last )?name(?:['’]s| is)\b", re.I)
_NAME_BEFORE_SPELLING = re.compile(
    r"(\bname(?:['’]s| is)\s+[^\W\d_]{2,40})\s+pin\b(?=[.,!\s]+"
    r"(?:(?:that|it) (?:will be|is) )?(?:spelled|spelt|spelling)\b)", re.I,
)
_NAME_CUE = re.compile(
    r"\b(?:(?:first |last |sur|full |family )?name(?:'s| is)?|it'?s|this is|i'?m|i am|called|"
    r"spelled|spelt|speaking with|speaking to)\s+",
    re.IGNORECASE,
)
_MONTHS = frozenset(
    """january february march april may june july august september october november
    december jan feb mar apr jun jul aug sep sept oct nov dec""".split()
)
_ORDINALS = frozenset(
    """first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth
    thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth
    thirtieth""".split()
)
_FILLERS = frozenset({"uh", "um", "er", "erm", "the", "my", "a", "and", "is", "it's", "so"})
# Common English words: never treated as part of a name, email or address on their own.
_COMMON = frozenset(
    """a about above after again against all also am an and any anything are aren't as
    ask asked at away back be because been before being below between bit both but by bye
    call called calling came can can't cannot certainly check come coming correct could
    couldn't day did didn't do does doesn't doing don't done down each either else email
    end enough even ever every everything excuse fine first for from get gets getting give
    given go goes going gone good got great had has hasn't have haven't having he hello help
    her here hers herself hi him himself his hold hope how however i i'd i'll i'm i've if in
    into is isn't it it's its itself just keep kind know last later least let let's like
    likely little long look looking lot made make many may maybe me mean mine minute more
    most much must my myself name need needed needs never new next nice no none nope nor not
    nothing now number of off oh ok okay on once one only or other our ours ourselves out
    over own part perfect perhaps please pretty probably provide put quite rather really
    reason right said same say saying second see seem send sent shall she should shouldn't
    so some something sorry sounds spell spelled spelling start starts still such sure
    surname take tell than thank thanks that that's the their theirs them themselves then
    there there's these they they're thing think this those though through to too try trying
    uh um under understand until up upon us use used very wait want wanted was wasn't way
    we we'll we're well were weren't what what's when where whether which while who whole
    whom why will with without won't word words would wouldn't yeah yep yes yet you you'd
    you'll you're you've your yours yourself yourselves address phone mobile book booking
    reservation details information confirm confirmed thing things fine great alright
    actually again already anyway because believe call wrong mistake letter letters capital
    absolutely moment told waiting course hang
    small mm mhm mmhmm hmm huh ah er erm uhm ahh ooh aha monday tuesday wednesday thursday
    friday saturday sunday today tomorrow tonight morning afternoon evening night nights week
    weekend minute minutes hour hours time o'clock pm am noon midnight early late before
    after around about between from leave leaving arrive arriving depart departing departure
    arrival travel trip train taxi bus car plane flight ticket tickets station airport
    restaurant hotel guesthouse room rooms table people person stay place places town city
    centre center area north south east west cheap expensive moderate price range food
    parking internet wifi star stars type kind attraction museum park college hospital
    police reference also another other more less sure fine free open closed near far
    there here go going went drive walk book booked available possible thing anything
    nothing everything someone something bye goodbye welcome much many lot lots""".split()
)

_TOKEN = re.compile(r"[^\W_]+(?:['’][^\W\d_]+)*|@")
_MAX_TURNS = 10
_HAS_DIGIT = re.compile(r"\d")
_NEW_REQUEST = re.compile(r"(?<=[.?!])\s+(?=(?:sorry|actually|can|may|could|please|what)\b)", re.I)
_NON_PERSON = re.compile(
    r"\bname (?:of|for) (?:a |the |this |that |your )*(?:restaurant|hotel|place|shop|company|"
    r"attraction|business|train|street)\b", re.I,
)
_REPEATED_PIECES = re.compile(
    r"(?:(?:\b\d\b[\s,.]+){2}\d\b|(?:\b[a-z]\b[\s,.]+){2}[a-z]\b|"
    r"\b(?:double|triple) \d\b)", re.I,
)

# Recognisers often lose the verb or punctuation of a request. Require a
# personal possessive and a field at the very end, never a value or a denial.
_TRAILING_FIELD = re.compile(
    r"\byour\s+(?:(?:i\.?\s?d\.?|identity|identification|phone|telephone|mobile|account)"
    r"(?:\s+number)?|(?:first |last |full )?name|e[ -]?mail(?: address)?)"
    r"(?:[, ]+please)?[.?!,\s]*$", re.I,
)
_DECLINED_FIELD = re.compile(
    r"\b(?:not|never|do not|don['’]?t|avoid|no need|refuse|won['’]?t|can['’]?t|"
    r"shouldn['’]?t|mustn['’]?t)\b", re.I,
)
# A previous field should not capture quantities in an unrelated request.
_TOPIC = re.compile(
    r"\b(?:i (?:want|would like|need) (?:a|to)|i['’]d (?:also )?like to|"
    r"(?:can|could) (?:i|you) (?:get|have|find|book|reserve|tell)|"
    r"i (?:arrived|departed|leave|depart)|is there (?:a|any))\b", re.I,
)
_SENSITIVE_CUE = re.compile(
    r"\b(?:name|spelled|phone|mobile|id|i d|e[ -]?mail|code|number|passport|address)\b", re.I,
)
_COMPACT_ANSWER = re.compile(
    r"^(?:(?:sure|yes|okay|ok|uh|um|it['’]s|it is|it should be)[, .]+){0,5}"
    r"(?:\d{4,8}|\d{2,4}(?:[\s,.'-]+\d{1,4}){1,5})[.!, ]*$", re.I,
)


# A caller can answer a different question. Exclude only the unrelated
# expression from context guessing. Normal detectors still see the entire turn.
_OTHER_VALUE = re.compile(
    r"(?:[£$€]\s*\d+(?:[.,]\d+)*\b"
    r"|\b\d+(?:[.,]\d+)*\s*(?:%|(?:euros?|cents?|pence|bucks?|quid|pounds?|dollars?|"
    r"items?|coffees?|bags?|miles?|points?|metres?|kilometres?|km|kg|years?|months?|"
    r"weeks?|days?|hours?|minutes?|seconds?|seats?|tickets?|rooms?|books?|nights?)\b)"
    r"|\b(?:[01]?\d|2[0-3]):[0-5]\d(?:\s*[ap]\.?m\.?)?\b"
    r"|\b(?:error|promo|discount|product|voucher|coupon|area|status|tracking|"
    r"order|ticket|flight|invoice|reference|booking)\s+"
    r"(?:(?:code|number|no\.?|ref)\s*)?(?:(?:is|was)\s*)?[:#]?\s*\d{1,12}\b"
    r"|\b(?:party|table|booking|reservation|room)\s+(?:is\s+)?(?:of|for)\s+(?:\d{1,2}|one|two|"
    r"three|four|five|six|seven|eight|nine|ten)\b)",
    re.I,
)
_SCHEDULE = re.compile(
    r"\b(?:appointment|meeting|delivery|flight|train|leaves?|arriv(?:es?|ing)|"
    r"check[ -]?(?:in|out)|reservation|booking|travel|departure|concert|event|trip)\b",
    re.I,
)
_CALENDAR_DATE = re.compile(
    r"\b(?:\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})\b"
)
_DEFERRAL = re.compile(
    r"\b(?:let me (?:check|look|find)|give me (?:a|one) (?:second|moment|minute)|"
    r"(?:rather|want to|need to) (?:speak|talk|wait)|hold (?:on|the line)|"
    r"i(?:'m| am) (?:checking|looking|driving|busy)|i (?:need|ordered|paid|want) |"
    r"costs?|price|balance|refund|how much|by the way|instead|one moment)\b",
    re.I,
)
# Acknowledgements can be followed by a genuine answer. Match only at
# the end of the turn, so "of course, Aubrey" still protects the name.
_PAUSE = re.compile(
    r"\b(?:just a moment|hang on|already told you|of course|never mind|no signal|"
    r"bad reception|breaking up|printed copy|not over the phone|that['’]s private|"
    r"prefer the online form|through the app)(?:,? please)?[\s,.!]*$",
    re.I,
)


@dataclass
class _Tok:
    text: str
    start: int
    end: int
    segment: int = 0

    @property
    def low(self) -> str:
        return self.text.lower().replace("’", "'")


def asked_for(agent_text: str) -> str | None:
    """The kind of personal detail ``agent_text`` asks for, or None.

    >>> asked_for("Okay, and can I have your telephone number, please?")
    'phone'
    >>> asked_for("Your reference number is 4X7Q.") is None
    True
    """
    # A correction can replace a request mid-turn ("Your ID? Sorry, your name?").
    for clause in reversed(_NEW_REQUEST.split(agent_text.strip())):
        if _TRAILING_FIELD.search(clause) and re.search(
            r"\b(?:do not|don['’]?t|never|no need to) (?:need|ask for|send|share|provide|give)\b",
            clause, re.I,
        ):
            continue
        if (
            _REQUEST.search(clause) or _OPEN_FIELD.search(clause)
            or (_TRAILING_FIELD.search(clause) and not _DECLINED_FIELD.search(clause))
        ):
            for kind, pattern in _ASKS:
                if kind == "person_name" and _NON_PERSON.search(clause):
                    continue
                if pattern.search(clause):
                    return kind
    return None


def _volunteered(caller_text: str) -> str | None:
    """A caller who starts giving a detail unasked: "my phone number is 5 6 1."."""
    if not re.search(r"\bmy\b", caller_text, re.IGNORECASE):
        return None
    if re.search(
        r"\b(?:using my name\s*[?.!]*$|(?:do|would) (?:i|you) need my name\b)", caller_text, re.I
    ):
        return None
    # A surname can sound like a credential keyword. Ignore "Pin" only
    # inside an explicitly introduced name followed by a spelling. Never
    # suppress a second, separate PIN cue or a numeric response.
    if (
        _SELF_NAME.search(caller_text)
        and not _HAS_DIGIT.search(caller_text)
        and _NUMBER_WORDS.isdisjoint(_TOKEN.findall(caller_text.lower()))
    ):
        caller_text = _NAME_BEFORE_SPELLING.sub(r"\1", caller_text)
    as_asked = re.sub(r"\bmy\b", "your", caller_text, flags=re.IGNORECASE)
    for kind, pattern in _ASKS:
        if pattern.search(as_asked):
            return kind
    return None


def contextualize_phone(text: str, finding: Finding, expected: str) -> Finding:
    """Keep detected short numbers covered, even when a context guess is suppressed."""
    if finding.kind != "phone" or expected not in {"pin", "otp", "cvv", "private_fragment"}:
        return finding
    if sum(c.isdigit() for c in text[finding.start:finding.end]) > 8:
        return finding
    label, severity, replacement = _KIND_INFO[expected]
    return replace(
        finding, kind=expected, label=label, severity=severity, replacement=replacement,
        explanation="A short number in this context could contain a private code.",
    )


def context_findings(
    text: str, expected: str, *, covered: list[tuple[int, int]] | None = None
) -> list[Finding]:
    """Findings for the pieces of an ``expected`` detail in one caller turn.

    ``covered`` spans (already found by the normal rules) are skipped, so a run
    never overlaps them.
    """
    if expected not in _KIND_INFO:
        raise ValueError(f"cannot expect {expected!r}; choose from {sorted(_KIND_INFO)}")
    unrelated = [m.span() for m in _OTHER_VALUE.finditer(text)]
    schedule = _SCHEDULE.search(text)
    if schedule and not re.search(r"\b(?:born|dob|birth(?:day)?)\b", text, re.I):
        unrelated.extend(m.span() for m in _CALENDAR_DATE.finditer(text))
    covered = sorted([*(covered or ()), *unrelated])
    tokens = []
    i = 0
    for m in _TOKEN.finditer(text):
        while i < len(covered) and covered[i][1] <= m.start():
            i += 1
        if i == len(covered) or m.end() <= covered[i][0]:
            tokens.append(_Tok(m[0], m.start(), m.end(), i))
    words = expected in _WORD_KINDS
    cue_from = _cue_start(text) if expected == "person_name" else None
    if cue_from and _NOT_AN_ANSWER.search(text) and not re.search(r"\bname\b", text, re.I):
        cue_from = None
    # Guess at unknown words only in a short answer ("Hugh Grover."), never in a long turn.
    letters = sum(1 for t in tokens if len(t.text) == 1 and t.text.isalpha())
    # "I need a receipt" contains two single letters but is not a spelling.
    spelling = letters >= 2 and any(
        len(t.text) == 1 and t.text.isalpha() and t.low not in {"a", "i"} for t in tokens
    )
    guess = (
        words
        and (len(tokens) <= 8 or spelling or cue_from is not None)
        and (
            spelling or not (unrelated or schedule or _DEFERRAL.search(text) or _PAUSE.search(text))
        )
        and (
            not _NOT_AN_ANSWER.search(text)
            or "spell" in text.lower() and (spelling or expected == "person_name")
        )
    )
    marks = [_maskable(tokens, i, expected, cue_from, guess) for i in range(len(tokens))]
    if expected == "email" and (_DOMAIN_REPLY.fullmatch(text) or _DOMAIN_SUFFIX.fullmatch(text)):
        marks = ["yes"] * len(tokens)
    if expected == "person_name" and len(tokens) >= 2:
        # The given name can also be a verb or month ("Will", "May"), and
        # the surname a direction ("West"). Require a pair at the start
        # or a confirmation such as "Did you say ...?".
        index = 0
        for pos in range(min(32, len(tokens) - 2)):
            if tokens[pos].low in {"under", "say"} and tokens[pos + 1].start < 64:
                index = pos + 1
        first, second = tokens[index:index + 2]
        if (
            first.segment == second.segment == 0
            and text[first.end:second.start].isspace()
            and all(
                t.text.istitle() and t.text.isalpha() and len(t.text) >= 2
                and t.low not in NOT_NAMES for t in (first, second)
            )
        ):
            marks[index:index + 2] = ["yes", "yes"]
    if expected in {"phone", "id_number", "pin", "otp", "payment_card", "cvv"}:
        # A caller can give a single digit or start a group with several
        # ambiguous digits. "One, one, three" must include the first one.
        for i, tok in enumerate(tokens):
            if tok.low not in {"one", "oh"}:
                continue
            neighbours = tokens[max(0, i - 1):i] + tokens[i + 1:i + 2]
            if (
                len(tokens) == 1
                or any(t.segment == tok.segment and t.low in _NUMBER_WORDS for t in neighbours)
                or (i > 0 and tokens[i - 1].low in {"said", "digit", "at"}
                    and "yes" in marks[i + 1:i + 4])
            ):
                marks[i] = "yes"
    _drop_quantities(tokens, marks)
    # "i d number", "p i n": letters that name the thing, not part of its value.
    for i in range(len(tokens) - 1):
        pair = (tokens[i].low, tokens[i + 1].low)
        after = tokens[i + 2].low if i + 2 < len(tokens) else ""
        if pair == ("i", "d") and after in ("number", "card", "no", "is", "would", "will"):
            marks[i] = marks[i + 1] = "no"
    # Ambiguous tokens count only next to a real piece ("oh" in "5 oh 2", not "oh, sure").
    for i in range(len(tokens)):
        if marks[i] == "maybe":
            if (
                tokens[i].low in {"i", "a"} and i + 1 < len(tokens)
                and tokens[i + 1].low in {"paid", "ordered", "need", "want", "booked"}
            ):
                marks[i] = "no"
                continue
            near = [marks[j] for j in (i - 1, i + 1) if 0 <= j < len(tokens)]
            marks[i] = "yes" if "yes" in near else "no"
    if expected == "person_name":  # names have no digits: "a table for 4" is not a name
        for i, tok in enumerate(tokens):
            if marks[i] == "yes" and (
                tok.low in _NUMBER_WORDS or any(c.isdigit() for c in tok.low)
            ):
                marks[i] = "no"
    # "d a v i d david": a word that repeats letters spelled in the same turn is the value.
    if words:
        spelled = "".join(
            t.low for t, m in zip(tokens, marks, strict=True) if m == "yes" and len(t.text) == 1
        )
        for i, tok in enumerate(tokens):
            if expected == "person_name" and len(spelled) >= 3 and tok.low == spelled:
                marks[i] = "yes"
            if marks[i] != "yes" and len(tok.low) >= 3 and tok.low not in _COMMON:
                if tok.low in spelled or spelled and spelled in tok.low:
                    marks[i] = "yes"
    # "k for kitty", "a as in apple": the word after a spelled letter is part of the value.
    for i in range(len(tokens) - 2):
        if marks[i] == "yes" and len(tokens[i].text) == 1 and tokens[i + 1].low in ("for", "as"):
            nxt = i + 3 if tokens[i + 1].low == "as" and tokens[i + 2].low == "in" else i + 2
            if nxt < len(tokens) and tokens[nxt].text.isalpha():
                marks[nxt] = "yes"

    findings: list[Finding] = []
    label, severity, replacement = _KIND_INFO[expected]
    i = 0
    on = [m in ("yes", "guess") for m in marks]
    while i < len(tokens):
        if not on[i]:
            i += 1
            continue
        j = i
        while True:
            k = j + 1
            while k < len(tokens) and not on[k] and _joins(tokens[k], expected):
                if _gap(text, tokens[k - 1], tokens[k]):
                    break
                k += 1
            if k < len(tokens) and on[k] and not _gap(text, tokens[k - 1], tokens[k]):
                j = k
                continue
            break
        if expected == "email":
            while (
                j + 1 < len(tokens)
                and tokens[j + 1].low in _EMAIL_PARTS
                and not _gap(text, tokens[j], tokens[j + 1])
            ):
                j += 1
        findings.append(
            Finding(
                kind=expected,
                label=label,
                severity=severity,
                explanation=(
                    f"The agent asked for this ({label.lower()}), so it is treated as one "
                    "even though it was said in pieces."
                ),
                start=tokens[i].start,
                end=tokens[j].end,
                replacement=replacement,
                # A run with a digit, a spelled letter or a word after "my name is" is sure;
                # a run of guessed words alone ("Maria Sadek.") is less so.
                confidence=0.9 if "yes" in marks[i : j + 1] else 0.8,
                spoken=True,
            )
        )
        i = j + 1
    return findings


def _drop_quantities(tokens: list[_Tok], marks: list[str]) -> None:
    """Unmark a number said with a unit: "9 15 p m", "4 pm", "five nights", "for 2 people"."""
    for i, tok in enumerate(tokens):
        nxt = [t.low for t in tokens[i + 1 : i + 3]]
        unit = nxt[:1] and (nxt[0] in _UNITS or nxt[:2] in (["p", "m"], ["a", "m"]))
        if not unit or not (tok.low.isdigit() or tok.low in _NUMBER_WORDS or ":" in tok.text):
            continue
        j = i
        while j >= 0 and (tokens[j].low.isdigit() or tokens[j].low in _NUMBER_WORDS):
            marks[j] = "no"
            j -= 1
        if nxt[:2] in (["p", "m"], ["a", "m"]):
            marks[i + 1] = marks[i + 2] = "no"


def _cue_start(text: str) -> tuple[int, int] | None:
    """Where the words after "my name is" / "it's" start and end (at the next , . ; ? !)."""
    matches = list(_NAME_CUE.finditer(text))
    match = matches[-1] if matches else None
    if not match:
        return None
    # Skip what people say before the name: "my name is, uh, ...", "my name is . jimmy".
    lead = re.match(r"(?:[\s,.;:]|\b(?:uh|um|er|erm|say|so|like|well)\b)*", text[match.end() :])
    start = match.end() + lead.end()
    stop = re.search(r"[,.;?!]", text[start:])
    end = start + stop.start() if stop else len(text)
    return start, min(start + 128, end)


def _maskable(
    tokens: list[_Tok],
    i: int,
    expected: str,
    cue_from: tuple[int, int] | None,
    guess: bool = True,
) -> str:
    low = tokens[i].low
    if low in _AMBIGUOUS or low in _SPELLING:
        return "maybe"  # "oh", "hotel": only next to a real piece ("5 oh 2", "h hotel")
    if low.isdigit() or low in _NUMBER_WORDS:
        return "yes"
    if len(low) == 1 and low.isalpha():
        return "yes"
    if re.fullmatch(r"(?=.*\d)[a-z0-9]+", low):  # "xw5", "4nvh", "4th", "cb2"
        return "yes"
    if expected == "dob" and (low in _MONTHS or low in _ORDINALS):
        return "yes"
    if expected not in _WORD_KINDS or low in _EMAIL_PARTS or low == "@":
        return "no"
    if expected == "person_name" and cue_from is not None and _right_after_cue(tokens, i, cue_from):
        return "yes"  # "my name is Will Summer": the words straight after the cue
    if not guess:
        return "no"
    if expected == "person_name" and re.fullmatch(r"[a-z]{1,2}'[^\W\d_]{2,}", low):
        if low.split("'")[0] in {"o", "d", "l", "de"}:
            return "guess"
    return "no" if low in _COMMON or "'" in low else "guess"


def _right_after_cue(tokens: list[_Tok], i: int, cue: tuple[int, int]) -> bool:
    """True for the first three words after "my name is" / "it's" (fillers skipped)."""
    if not cue[0] <= tokens[i].start < cue[1] or tokens[i].low in _FILLERS:
        return False
    preceding = 0
    for index in range(i - 1, -1, -1):
        tok = tokens[index]
        if tok.start < cue[0]:
            break
        if tok.low not in _FILLERS:
            preceding += 1
    return preceding < 3


def _joins(tok: _Tok, expected: str) -> bool:
    return tok.low in _JOINERS or (expected == "email" and tok.low in _EMAIL_PARTS)


def _gap(text: str, left: _Tok, right: _Tok) -> bool:
    """A sentence break (?, !) between two tokens ends the value."""
    return left.segment != right.segment or bool(re.search(r"[?!]", text[left.end : right.start]))


class CallContext:
    """Tracks what the caller is in the middle of giving, across turns.

    Call ``agent_said`` with the agent's words (whole turns or streamed chunks)
    and ``expecting`` before analysing each caller turn, then ``caller_said``
    with that turn's findings.
    """

    def __init__(self) -> None:
        self._agent: list[str] = []
        self._gave_name = False
        self._email_offer = 0
        self.expected: str | None = None
        self._last: str | None = None
        self._turns = 0
        self._empty = 0  # caller turns in a row with nothing found
        self._since = 0  # caller turns since the last request closed

    def agent_said(self, text: str) -> None:
        self._agent.append(text)

    def _read_agent(self, agent: str) -> None:
        """Advance the request. Never keep the previous caller's raw reply."""
        kind = asked_for(agent)
        if not kind and (_NON_PERSON.search(agent) or _MOVING_ON.search(agent)):
            self.reset()
            return
        if self._gave_name and not kind and re.search(r"\bspell\b", agent, re.I):
            # A compound question can get a name first. Switch only when
            # the agent follows that name with a spelling request.
            kind = "person_name"
        if kind in {None, "email"} and _EMAIL_OFFER.search(agent) and not re.search(
            r"\b(?:your e[ -]?mail|e[ -]?mail address)\b", agent, re.I
        ):
            # An incidental delivery offer cannot override an unfinished code.
            if self.expected and self.expected not in _WORD_KINDS:
                return
            self.reset()
            self._email_offer = 2
        elif kind:
            self._email_offer = 0
            self.expected, self._turns, self._empty = kind, 0, 0
        elif (
            _OTHER_QUESTION.search(agent)
            and not _RESUME.search(agent) and not _DIGIT_ASK.search(agent)
        ):
            self.reset()
        elif self._last and _RESUME.search(agent) and not _MOVING_ON.search(agent):
            # A spelling request can follow a weak first answer. Even a long
            # clarification should keep the same field open for the next reply.
            if not self.expected:
                self.expected, self._turns = self._last, 0
            self._empty = 0
        elif self.expected or self._email_offer:
            if (
                _new_question(agent) or not _continues(agent, patient=self._empty == 0)
            ):
                self._email_offer = 0
                self.expected, self._empty = None, 0

    def expecting(self, caller_text: str) -> str | None:
        """What this caller turn is expected to contain (reads the agent's words first)."""
        heard_agent = bool(self._agent)
        if heard_agent:
            agent = " ".join(self._agent)
            self._agent.clear()
            self._read_agent(agent)
        kind = _volunteered(caller_text)
        if (
            not kind and self.expected in _WORD_KINDS and _TOPIC.search(caller_text)
            and not _SENSITIVE_CUE.search(caller_text)
            and not _REPEATED_PIECES.search(caller_text)
            and not re.search(r"\d{3}", caller_text)
        ):
            # Skip guessing on the aside. Keep the pending field for the next reply.
            return None
        if (
            heard_agent and self.expected in {None, "person_name"} and not kind
            and len(caller_text) <= 160 and _HAS_DIGIT.search(caller_text)
            and not _OTHER_QUESTION.search(agent)
            and not re.fullmatch(r"\s*(?:19|20)\d{2}[.?! ]*", caller_text)
            and (_COMPACT_ANSWER.fullmatch(caller_text) or SPOKEN_REPLY.fullmatch(caller_text))
            and not _CALENDAR_DATE.search(caller_text)
            and (not self._last or self._last in _WORD_KINDS or self._since > 6
                 or not _only_pieces(caller_text))
        ):
            return "private_fragment"
        if (
            heard_agent and not self.expected and not kind and len(caller_text) <= 100
            and re.search(r"\b(?:may|can|could) (?:i|we) (?:have|take|know|get) your\b",
                          agent, re.I)
            and re.search(r"\b\d{5,8}\b", caller_text)
            and not _OTHER_VALUE.search(caller_text)
        ):
            # The recogniser retained only the start of a personal question.
            self.expected, self._turns, self._empty = "private_fragment", 0, 0
        if self._email_offer:
            self._email_offer -= 1
            if kind or self.expected:
                self._email_offer = 0
            elif _CODE_FIELD.search(caller_text) or (
                _SPELLED_RUN.search(caller_text) and _only_pieces(caller_text)
            ):
                # A weak hint does not justify retaining a possible code.
                self._email_offer = 0
                self.expected = "private_fragment"
            elif _SPELLED_RUN.search(caller_text) or _DOMAIN_REPLY.fullmatch(caller_text):
                self.expected = "email"
                self._email_offer = 0
        # The question can be lost entirely. A reply of separated digits or
        # letters still needs masking, without making a possible code restorable.
        if (
            heard_agent and self.expected in {None, "person_name"}
            and _REPEATED_PIECES.search(caller_text)
            and _only_pieces(caller_text)
            and (self.expected is None or _HAS_DIGIT.search(caller_text))
            and not (self._last and self._since <= 6 and self.expected is None)
        ):
            return "private_fragment"
        if kind and (self.expected is None or kind in {"pin", "otp", "cvv"}):
            self.expected, self._turns, self._empty = kind, 0, 0
        elif not self.expected and self._last and self._since <= 6 and _only_pieces(caller_text):
            # "8 2 , 4 ." on its own, just after giving a number: still that number.
            self.expected, self._turns = self._last, 0
        if self.expected:
            self._last = self.expected
        return self.expected

    def caller_said(self, result: AnalysisResult) -> None:
        """Record the caller turn's result: the request stays open while details keep coming."""
        self._gave_name = (
            self.expected in {"email", "phone"}
            and any(f.kind == "person_name" for f in result.findings)
            and not any(f.kind == self.expected for f in result.findings)
        )
        if self.expected is None:
            self._since += 1
            return
        self._turns += 1
        found = any(f.kind not in _INTENT_KINDS and f.confidence >= 0.85 for f in result.findings)
        self._empty = 0 if found else self._empty + 1
        # "Sure." before the digits is normal; two empty turns in a row end the request.
        if self._empty >= 2 or self._turns >= _MAX_TURNS:
            self.expected, self._empty, self._since = None, 0, 0

    def reset(self) -> None:
        self._agent.clear()
        self._gave_name = False
        self._email_offer = 0
        self.expected = self._last = None
        self._turns = self._empty = self._since = 0


def _new_question(agent_text: str) -> bool:
    """A question about something else ("Is that for tonight?"), not "could you repeat
    that?" or a read-back ("was that 5 6 1?")."""
    if "?" not in agent_text or _KEEP_GOING.search(agent_text):
        return False
    tokens = _TOKEN.findall(agent_text)
    pieces = sum(1 for t in tokens if t.isdigit() or len(t) == 1 or t.lower() in _NUMBER_WORDS)
    return pieces < len(tokens) / 2


def _only_pieces(caller_text: str) -> bool:
    """A turn made only of digits, number words and single letters ("8 2 , 4 .")."""
    tokens = [t.lower() for t in _TOKEN.findall(caller_text)]
    fillers = {"and", "then", "uh", "um", "followed", "follows", "by", "it's", "is",
               "okay", "sure", "yes", "ok", "alright"}
    pieces = 0
    for t in tokens:
        if t.isdigit() or t in _NUMBER_WORDS or len(t) == 1:
            pieces += len(t) if t.isdigit() else 1
        elif t not in fillers:
            return False
    return pieces >= 2


def _continues(agent_text: str, patient: bool = True) -> bool:
    """The agent's reply keeps the caller going (an ack, a read-back, "and the rest?").

    After a caller turn that gave nothing (``patient=False``) only a short ack or a
    read-back keeps the request open.
    """
    tokens = _TOKEN.findall(agent_text)
    if len(tokens) <= (8 if patient else 5):
        return True
    if patient and _KEEP_GOING.search(agent_text) and len(tokens) <= 16:
        return True
    pieces = sum(1 for t in tokens if t.isdigit() or len(t) == 1 or t.lower() in _NUMBER_WORDS)
    return pieces >= len(tokens) / 2
