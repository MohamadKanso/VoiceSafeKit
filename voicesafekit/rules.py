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


# Short spoken replies lose their field label when a recording is split.
# Match the whole reply before normalisation. Preserve the original offsets
# and never let this fallback displace an explicit credential or a real cue.
_PIECE = (
    r"(?:(?:double|triple|treble)\s{1,4})?"
    r"(?:[a-z0-9]|zero|one|two|three|four|five|six|seven|eight|nine|oh|nought)"
)
_BREAK = r"[\s,.'’\-]{1,8}"
_FILLER = (
    r"(?:yes|yeah|sure|okay|ok|uh|um|erm|ah|mm|hmm|well|certainly|alright|of course|"
    r"so|and|then|afterwards|followed|follows|by|another|also|last|first|digits|phone|mobile|"
    r"it['’]s|it|is|that['’]s|that|would|should|be|next|the|rest|my|id|number)"
)
SPOKEN_REPLY = re.compile(
    r"^[\s,.:]{0,8}(?:" + _FILLER + r"[\s,.:]{1,8}){0,10}"
    r"(?P<v>(?:" + _PIECE + _BREAK + r"){2,31}" + _PIECE
    + r"|(?:\d{1,4}" + _BREAK + r"){2,10}\d{1,4}"
    r"|(?:double|triple)\s+\d[\s,.]+(?:and )?\d{1,2}"
    r"|(?:\d|one|two|three|four|five|six|seven|eight|nine)[\s,.]+(?:double|triple)\s+\d"
    r"|\d{2,4}\s*,\s*\d{2,4}|\d{3,4} +\d{3,4}|\d{5,8})"
    r"(?:[\s,.]{1,8}(?:okay|ok|yes|right|thanks|thank you))?[\s,.!?]{0,8}$", re.I,
)
# A short recogniser output can contain filler before a clearly spelled
# value. Limit the match to the value and keep the surrounding text.
SPELLED_TAIL = re.compile(
    r"(?:\b(?:spell(?:ed|ing)?|spelt|is|be|by|then|last|next|as|number|digits?|it['’]s)"
    r"[,:.\s]{1,8}|^)"
    r"(?P<v>(?:[a-z0-9][ .,\-]{1,6}){2,30}[a-z0-9])"
    r"[\s,.!?]{0,8}$", re.I,
)
# A short value with its field label can be sensitive even when speech
# recognition fused the individual digits into one token.
CUED_REPLY = re.compile(
    r"\b(?:(?:phone|mobile|telephone|account|member|customer|my)\s+number|"
    r"(?:(?:my|your) )?(?:i[ .]?d|identification)(?: number)?|"
    r"verification code|passcode|my code|(?:it|that) (?:should|would) be)"
    r"(?: is| was|['’]s)?[\s,.:]{1,10}(?P<v>\d{3,8})[\s,.!?]{0,8}$", re.I,
)
OTHER_REPLY = re.compile(
    r"\b(?:time|cost|total|price|amount|year|score|version|flight|bus|room|table|"
    r"order|invoice|ticket|booking|error|tracking|reference|model|status|product)"
    r"(?: (?:number|code|no\.?))?(?: is| was|['’]s)?[\s,.:]{1,10}$", re.I,
)
# Times, dates, decimal amounts and contractions.
NON_PRIVATE_REPLY = re.compile(
    r"(?:\b[ap][. ]+m\b|^\d{1,2}[-./]\d{1,2}[-./]\d{2,4}$|"
    r"^\d{4}[-./]\d{1,2}[-./]\d{1,2}$|^\d{1,3},\d{3}$|^i['’]m\b|"
    r"^\d{1,3}\.\d{1,3}\.\d{1,3}$)", re.I,
)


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
# The broad phone pattern counts separators. A split eight-digit reference
# can reach its nine-character threshold even without a phone cue.
REFERENCE_CUE = re.compile(
    r"\b(?:order|ticket|reference|invoice|model|error)\s+(?:number|no\.?)"
    r"(?:\s+(?:is|was)|['’]s)?[ \t:#=-]*$",
    re.IGNORECASE,
)
NOT_QUANTITY = re.compile(_NOT_A_QUANTITY, re.IGNORECASE)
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

# Speech recognition can lose groups of digits, punctuation and even the @.
# Only relax the shape of a value directly after the speaker identifies it.
# Keep the original characters for the audio offsets. Never invent missing digits.
_ASR_PAUSE = r"[ \t.,:;#=…–—-]{0,8}"
_ASR_LINK = (
    r"(?:['’]s\b|[ \t.,:-]{1,6}(?:is|was|would be|will be|should be|it['’]s|it is)\b)?"
    + _ASR_PAUSE + r"(?:(?:um+|uh+|erm|sorry|it['’]s|it is)\b[ \t,:-]{1,5}){0,2}"
)
_CARD_CUE = (
    r"\b(?:(?<!gift )(?<!library )(?<!loyalty )(?<!sim )(?<!membership )"
    r"card[ \t-]+(?:num(?:ber)?s?|no)\b|card(?=[ \t]*#)|"
    r"(?:my|the|your|his|her|credit|debit|payment|bank)[ \t]+card"
    r"(?=['’]s\b|[ \t]+(?:is|was|starts? with|begins? with)\b|[ \t]*[:=])|"
    r"number (?:on|of|for) (?:my|the|your) (?:(?:credit|debit) )?card\b|"
    r"(?:visa|master[ -]?card|amex)(?:[ \t]+(?:number|no\.?))?\b)"
    r"(?:[ \t]+(?:starts?|begins?) with\b)?" + _ASR_LINK
)
_CARD_SEP = r"[ \t,./…–—-]{0,4}"
# A hesitation or a near-homophone has to be between groups. Include it in
# the mask without guessing which digit was spoken or changing general prose.
_CARD_GAP = (
    r"(?:(?<=\d)[-–—][a-z][-–—](?=\d)|"
    + _CARD_SEP + r"(?:(?:um+|uh+|erm|sorry|too|ate|won|tree|free|gate|weight|wait)"
    r"[ \t,./…–—-]{1,4}){0,2})"
)
# Only accept a letter substitution touching a digit. In particular, leave
# the pronoun in "1234. I also need ..." outside the redaction.
_CARD_DIGIT = r"(?:\d|\b(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)\b)"
_CARD_CHAR = r"(?:" + _CARD_DIGIT + r"|[oil](?=[oil]{0,2}\d)|(?<=\d)[oil]\b)"
_CARD_FRAGMENT = (
    # At least three digits, counting short spoken groups left unnormalised
    # after interruptions. Uninterrupted full cards take precedence on ties.
    r"(?=[^.!?\n]{0,80}\d)(?=[oil]{0,3}" + _CARD_DIGIT
    + r"(?:" + _CARD_GAP + r"[oil]{0,3}" + _CARD_DIGIT + r"){2})"
    r"(?P<v>" + _CARD_CHAR + r"(?:" + _CARD_GAP + _CARD_CHAR + r"){2,23})\b"
    r"(?!" + _CARD_GAP + r"\d)(?![ \t]+(?:digits?|characters?|numbers?|years?|months?)\b)"
    + _NOT_A_QUANTITY
)
# A short local phone number can come back in any grouping. Avoid treating
# an order, a date or a quantity as a phone just because it has seven digits.
_PHONE_WORDS = (
    r"\b(?:(?:phone|mobile|cell|telephone|tel)(?:\s+(?:number|no\.?))?"
    r"|contact\s+number)\b" + _ASR_LINK
    + r"|\b(?:call|text|ring|reach|phone)\s+(?:me|us|him|her|them)\s+(?:on|at)\s+"
)
_PERSONAL_NUMBER = r"\b(?:my|his|her|their|our|your)\s+number\b"
# Preserve the existing phone interpretation of conventional local numbers.
_LOCAL_PHONE = (
    _PERSONAL_NUMBER + _IS + r"(?P<v>\d{3,4}[\s.-]?\d{4})\b(?![-.,/ ]?\d)"
    + _NOT_A_QUANTITY
)
# When ASR drops "card" or hears "car", a bare personal number may be a
# credential. Mask the surviving groups without storing them for restoration.
_UNCERTAIN_NUMBER = (
    r"(?:" + _PERSONAL_NUMBER + r"|\bcar[ \t-]+number\b"
    r"|(?:^|[.!?,])[ \t]*number(?=['’]s\b|[ \t]+(?:is|was)\b|[ \t]*[:=]))"
    + _ASR_LINK
)


def _number_run(minimum: int, maximum: int) -> str:
    """Capture one personal number, including its internal pauses and separators."""
    return (
        r"(?P<v>" + _CARD_DIGIT + r"(?:" + _CARD_GAP + _CARD_DIGIT
        + rf"){{{minimum - 1},{maximum - 1}}})\b"
        r"(?!" + _CARD_GAP + r"\d)(?![ \t]+(?:digits?|characters?|numbers?)\b)"
        + _NOT_A_QUANTITY
    )


_SHORT_RUN = _number_run(6, 12)
_EMAIL_CUE = (
    r"\b(?:e[ -]?mail(?:[ \t]+address)?(?:[ \t]+on file)?(?:s\b|\b)"
    r"|(?:send|forward) (?:it|that|the receipt) to\b)"
    r"(?:[ \t]+(?:(?:it|that|the confirmation|the receipt) to|(?:me|us) (?:at|on)|to)\b)?"
    + _ASR_LINK
)
# Each step consumes a complete word and a distinct separator. Bounded steps
# keep long, incomplete spellings from triggering repeated scans of the line.
_MAIL_PART = (
    r"(?!(?:my|your|the|is|was|down|broken|working|not|from|about|visit|check|open|"
    r"website|site|server|link|available|www|https?|address|(?<!\bat )and|or|please|go|use|"
    r"hosted|listed|printed|settings?|provider|client|sent|delayed|see|read|"
    r"through|wrong|correct|unavailable|login|sign|account|inbox|help|support|"
    r"bounced|failed|because|offline|on|try|outage|blocked|delivered|for|email)\b)"
    r"[a-zÀ-ÖØ-öø-ÿĀ-ɏ0-9_][a-zÀ-ÖØ-öø-ÿĀ-ɏ0-9_+'’\u0300-\u036f-]{0,63}"
)
_MAIL_GAP = r"(?:[ \t]{0,4}[@.,][ \t]{0,4}|[ \t]{1,4})"
_MAIL_DOT = r"(?:[ \t]{0,3}\.[ \t]{0,3}|[ \t]{1,3}(?:dot|period)[ \t]{0,3})"
_MAIL_TLD = (
    r"(?:(?:co|org|com|ac)" + _MAIL_DOT + r"(?:uk|au|nz|in|za)|"
    r"com|net|org|edu|gov|co|uk|io|me|ca|us|ie|au|de|fr|dev|info|biz|ai|app|xyz|tech)"
)
_MAIL_PROVIDER = r"(?:g[ -]?mail|gm|googlemail|outlook|hot[ -]?mail|yahoo|icloud|protonmail)"
_ASR_EMAIL = (
    r"(?P<v>(?:" + _MAIL_PART + _MAIL_GAP + r"){0,23}?"
    + _MAIL_PART + r"(?:" + _MAIL_DOT + _MAIL_TLD
    + r"|[ \t]*(?:at[ \t]*)?" + _MAIL_PROVIDER + r"[ \t]*(?:com|net|org)"
    + r"|[ \t]+(?:com|org|net)"
    # A truncated domain is still sensitive after an explicit @, or a
    # spoken 'at' plus a known provider. Prefer a full address when available.
    r"|[ \t]{0,3}@[ \t]{0,3}[a-z0-9-]{2,63}(?![ \t]{0,3}\.[ \t]{0,3}[a-z0-9])"
    r"|[ \t]+at[ \t]+" + _MAIL_PROVIDER + r"(?![ \t]{0,3}\.[ \t]{0,3}[a-z0-9])))"
    r"\b(?![._+-]?[a-z0-9]*@)(?![ \t]+(?:dot|period)\b)"
    r"(?![ \t]+(?:" + _MAIL_PROVIDER + r"|com|org|net)\b)"
)
# A weak sound-alike for "email" alone is ambiguous. Require a possessive,
# a linking verb and a single mixed username/domain with digits and a TLD.
# Do not extend this fallback to ordinary prose or standalone website names.
_MISHEARD_MAIL = (
    r"\b(?:my|your|his|her|their|our)[ \t]+"
    r"(?:mail|[ei][ -]?(?:male|mel|mill|mell|meal)|[ae]m{1,2}o)"
    r"(?:[ \t]+(?:address|addresses))?(?:['’]s|[ \t]+(?:is|was))\b"
    + _ASR_PAUSE
    + r"(?P<v>[a-z][a-z._-]{0,40}\d{1,16}[a-z]{2,24}" + _MAIL_DOT + _MAIL_TLD
    + r")\b(?![._+-][a-z0-9]|@)"
)
_ONE_TIME_CODE = (
    r"\b(?:(?:verification|one[- ]time|login|log-in|sign[- ]in|auth(?:entication)?|"
    r"2fa|two[- ]factor|sms|text|access)\s+code|otp|"
    r"code\s+(?:you|they|the bank|it)\s+(?:just\s+)?(?:sent|texted|gave)(?:\s+me)?)"
)

# A full date is only identifying here when the speaker gives a birth cue.
# Keep date formats shared between "born on ..." and "... is my birthday".
_MONTH = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
    r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
)
_ORDINAL = (
    r"(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|"
    r"thirteenth|fourteenth|fifteenth|sixteenth|seventeenth|eighteenth|nineteenth|"
    r"twentieth|thirtieth|(?:twenty|thirty)[ -](?:first|second|third|fourth|fifth|sixth|"
    r"seventh|eighth|ninth))"
)
_DAY = r"(?:\d{1,2}(?:st|nd|rd|th)?|" + _ORDINAL + ")"
_DAY_MONTH = (
    r"(?:" + _MONTH + r"\s+(?:the\s+)?" + _DAY
    + "|" + _DAY + r"\s+(?:of\s+)?(?:" + _MONTH + r"|the\s+" + _ORDINAL + r"))"
)
_YEAR = (
    r"(?:\d{4}|two\s+thousand(?:\s+(?:and\s+)?(?:twenty[ -])?(?:one|two|three|four|"
    r"five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|"
    r"seventeen|eighteen|nineteen|twenty|\d{1,2}))?)"
)
_BIRTH_CUE = r"(?:dob|d[. ]o[. ]b\.?|date of birth|birth[ -]?date|birthday)"
_BIRTH_DATE = (
    r"(?:\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|\d{4}[-/.]\d{1,2}[-/.]\d{1,2}"
    r"|" + _DAY_MONTH + r",?\s*" + _YEAR + r")\b"
)

# Keep the second detail separate. A telephone extension, expiry date or
# spelling can otherwise survive a perfectly successful first replacement.
_UNIT = r"(?:oh|zero|one|two|three|four|five|six|seven|eight|nine)"
_TWO_DIGITS = (
    r"(?:" + _UNIT + r"[ -]" + _UNIT + r"|ten|eleven|twelve|thirteen|fourteen|"
    r"fifteen|sixteen|seventeen|eighteen|nineteen|(?:twenty|thirty|forty|fifty|sixty|"
    r"seventy|eighty|ninety)(?:[ -]" + _UNIT + r")?)"
)
_EXTENSION = r"(?:ext(?:ension)?\.?|x(?=\d))"
_DIAL_NUMBER = r"(?<!\w)\+?\d(?:[ ().-]{0,3}\d){6,14}"
_EXPIRY_OBJECT = (
    r"(?:passport|driv(?:er['’]?s?|ing)\s+licen[cs]e|identity card|id card|"
    r"(?:my|your|his|her|their|the) id|"
    r"(?<!gift )(?<!loyalty )(?<!library )(?<!membership )(?<!sim )card)"
)
_EXPIRY_CUE = (
    r"(?:expir(?:y|ation)(?: date)?|expir(?:es?|ing)|valid (?:through|thru|until)|"
    r"good (?:through|thru))"
)
_EXPIRY_VALUE = (
    r"(?:" + _BIRTH_DATE + r"|(?:next|this)\s+" + _MONTH
    + r"|" + _MONTH + r"[ ,]+" + _YEAR + r"|(?:0?[1-9]|1[0-2])"
    r"(?:[ /.-]?(?:20)?\d{2})|20\d{2}|"
    + _TWO_DIGITS + r"\s+slash\s+(?:" + _TWO_DIGITS + r"|\d{2,4}))\b"
)

# Keep weak introductions case-sensitive ("it is ..."). Explicit name fields
# and introductions ending in "calling" or "speaking" can be all lower case.
_LETTER = "A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ\u0300-\u036f"
_NAME_WORD = (
    rf"[A-ZÀ-ÖØ-Þ](?:[{_LETTER}]{{1,39}}|(?=['’]))(?:[-'’][{_LETTER}]{{1,32}}){{0,2}}"
)
_PARTICLE = r"(?:(?:de(?: la| los)?|del|da|dos|van(?: der| den)?|von|al|bin|di|du)\s+)?"
_MIDDLE = r"(?:[A-Z]\.?\s+)?"
_NAME_TAIL = (
    r"\s+(?!(?:And|I|Please|Speaking|Calling|Here|Thanks|Thank|Hello|Today|Sorry|From|"
    r"Can|My|Yes|With|That|How|Is|The|About)\b)" + _MIDDLE + _PARTICLE + _NAME_WORD
)
_FULL_NAME = _NAME_WORD + "(?:" + _NAME_TAIL + r"){1,2}"
_ANY_NAME = _NAME_WORD + "(?:" + _NAME_TAIL + r"){0,2}"
_FIELD_WORD = (
    r"(?!(?:and|or|is|was|for|here|speaking|calling|please|thanks|with|from|at|my|on|"
    r"first|last|surname|name|that|this|in|but|so|the|i|it|you|to|can|how|who|about|"
    r"phone|email|number|date|born|dob|address|pin|code|passport|as|by|which|"
    r"correct|again|sorry|thank|yes|yeah|spe(?:lled|lt)|like|hello|also|then|today|"
    r"tomorrow|yesterday|now|uh|um|erm|er|hi|okay|ok|right|just|actually|me|well|"
    r"next|we|he|she|they|need|want|would|could|if|because|there)\b)"
    rf"[{_LETTER}](?:[{_LETTER}]{{1,39}}|(?=['’]))(?:[-'’][{_LETTER}]{{1,32}}){{0,2}}"
)
_FIELD_TAIL = r"\s+(?!(?:i|a)\b)" + _MIDDLE + _PARTICLE + _FIELD_WORD
_FIELD_NAME = _FIELD_WORD + "(?:" + _FIELD_TAIL + r"){0,2}"
_FULL_FIELD_NAME = _FIELD_WORD + "(?:" + _FIELD_TAIL + r"){1,2}"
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
    road avenue house guest guesthouse lodge inn hotel village college university centre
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
    correct incorrect wrong right missing changed spelled spelt misspelled misspelt
    required optional blank empty invalid unavailable unknown entered listed showing
    saved registered already different what when where why how do does did should
    tell check change please working available update unable app website
    call booking reservation order payment delivery i we they me she he
    now only about after before since again any more need want some other
    been getting personal details form field fields send text mobile contact
    bus train plane car taxi foot bike card cash default ltd limited inc company
    forgotten included displayed omitted printed too long short needed allowed
    urgent important amazing excellent regarding perfect emergency wonderful
    running feeling having making doing hoping waiting trying planning asking wishing
    getting ringing bad late early sick worried confused sorry busy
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
        kind="email",
        label="Email address",
        severity="medium",
        confidence=0.83,
        explanation=(
            "An email cue precedes an address with missing or misplaced separators. "
            "Check the recording for words the transcript may have lost."
        ),
        replacement="[email removed]",
        pattern=re.compile(_EMAIL_CUE + _ASR_EMAIL, re.IGNORECASE),
    ),
    PatternRule(
        kind="email",
        label="Email address",
        severity="medium",
        confidence=0.8,
        explanation=(
            "A possible email address follows a misheard introduction. "
            "Listen for the start and end of the address before sharing."
        ),
        replacement="[email removed]",
        pattern=re.compile(_MISHEARD_MAIL, re.IGNORECASE),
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
        pattern=re.compile("(?:" + _PHONE_WORDS + ")" + _SHORT_RUN, re.IGNORECASE),
    ),
    PatternRule(
        kind="phone",
        label="Phone number",
        severity="medium",
        confidence=0.85,
        explanation="Phone numbers are personal data and should usually be redacted.",
        replacement="[phone removed]",
        pattern=re.compile(_LOCAL_PHONE, re.IGNORECASE),
    ),
    PatternRule(
        kind="private_fragment",
        label="Unidentified personal number",
        severity="medium",
        confidence=0.85,
        explanation=(
            "The transcript includes a number that may be incomplete or misheard. "
            "Listen for any missing digits before sharing."
        ),
        replacement="[detail removed]",
        pattern=re.compile(_UNCERTAIN_NUMBER + _SHORT_RUN, re.IGNORECASE),
    ),
    PatternRule(
        kind="phone",
        label="Phone number",
        severity="medium",
        confidence=0.85,
        explanation="A local number followed by an extension identifies a phone line.",
        replacement="[phone removed]",
        pattern=re.compile(
            r"(?P<v>" + _DIAL_NUMBER + r")(?=[,; ]{0,8}" + _EXTENSION
            + r"[: #\t]{0,6}(?:\d|" + _TWO_DIGITS + r"))",
            re.IGNORECASE,
        ),
    ),
    PatternRule(
        kind="phone_extension",
        label="Phone extension",
        severity="medium",
        confidence=0.85,
        explanation="An extension can route a call directly to an individual.",
        replacement="[extension removed]",
        pattern=re.compile(
            r"(?:" + _DIAL_NUMBER + r"[,; ]{0,8}" + _EXTENSION
            + r"|\b(?:my|your|his|her|office|desk|phone|direct|dial)\s+"
            r"(?:phone\s+)?ext(?:ension)?\.?)"
            r"(?:['’]s|\s+(?:is|number|no\.?))?[: #\t]{0,6}"
            r"(?P<v>\d(?:[ -]?\d){0,6}|" + _TWO_DIGITS + r")\b(?![ -]\d)"
            r"(?![ -]" + _UNIT + r"\b)"
            + _NOT_A_QUANTITY,
            re.IGNORECASE,
        ),
    ),
    PatternRule(
        kind="expiry",
        label="Card or ID expiry",
        severity="high",
        confidence=0.85,
        explanation="An expiry date is a verification detail on a card or ID.",
        replacement="[expiry removed]",
        pattern=re.compile(
            r"\b(?:" + _EXPIRY_OBJECT + r"\b(?:['’]s)?"
            r"(?:\s+(?:number|no\.?))?(?:\s+is)?(?:[:\s,]+[a-z]{0,3}\d(?:[ -]?\d){4,18})?"
            r"|[3456](?:[ -]?\d){12,18}\b[^.!?\n\d]{0,35}?)"
            r"[,;:\s]{1,8}(?:(?:and|with)\s+)?(?:(?:the|its)\s+)?"
            + _EXPIRY_CUE + r"(?:['’]s|\s+(?:is|was|on|in|at the end of))?[: ,]{1,8}"
            r"(?P<v>" + _EXPIRY_VALUE + r")" + _NOT_A_QUANTITY,
            re.IGNORECASE,
        ),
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
    # A misheard full number can fail the card checksum, while a shorter
    # substring passes it. Give the entire run equal priority, after cards
    # so a fully recognised card still wins an exact tie.
    PatternRule(
        kind="private_fragment",
        label="Unidentified personal number",
        severity="high",
        confidence=0.85,
        explanation=(
            "The number could contain misheard card digits. "
            "Review the entire number before sharing."
        ),
        replacement="[detail removed]",
        pattern=re.compile(
            "(?:" + _UNCERTAIN_NUMBER + "|" + _PHONE_WORDS + ")" + _number_run(13, 19),
            re.IGNORECASE,
        ),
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
            r"\b(?:born|" + _BIRTH_CUE + "|" + _MONTH + r"\s+baby)(?:['’]s)?"
            r"(?:\s+(?:on|in)\s+(?:(?:my|the|your)\s+)?"
            r"(?:account|record|file|system|form|passport|profile|card|id))?"
            r"(?:\s*[,?:-])?(?:\s*(?:yes|yeah|sure)[, ])?"
            r"(?:\s*(?:it['’]s|that['’]s|is|was|on|would be|should be))?"
            r"(?:\s*[,?:])?\s*(?:the\s+)?(?:"
            + _BIRTH_DATE + r"|in\s+" + _YEAR + r",?\s+(?:on\s+)?(?:the\s+)?"
            + _DAY_MONTH + r"\b)",
            re.IGNORECASE,
        ),
    ),
    PatternRule(
        kind="dob",
        label="Date of birth",
        severity="medium",
        confidence=0.80,
        explanation="The speaker identified a date as their date of birth.",
        replacement="[date of birth removed]",
        pattern=re.compile(
            r"\b(?P<v>" + _BIRTH_DATE + r")[,\s]+(?:(?:that['’]s|that is|is|was|for)\s+)?"
            r"(?:(?:my|his|her|their|the)\s+)?" + _BIRTH_CUE + r"\b",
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
            r"\b(?:ssn|social security(?:\s+number)?|social)(?:\b|(?=\d))[^.!\n\d]{0,36}?"
            r"(?P<v>(?!000|666|9\d{2})\d(?:[ -]?\d){8})\b(?![ -]?\d)",
            re.IGNORECASE,
        ),
    ),
    PatternRule(
        kind="id_number",
        label="Partial identification number",
        severity="high",
        confidence=0.85,
        explanation="The last four digits can be used to verify an identity.",
        replacement="[ID digits removed]",
        pattern=re.compile(
            r"\b(?:last|final)\s+(?:four|4)(?:\s+digits)?(?:\s+of\s+"
            r"(?:(?:my|the|your)\s+)?(?:ssn|social(?: security)?|account|id)(?: number)?)?"
            r"(?:['’]s|\s+(?:are|is|were|was))?\s*[:,]?\s{0,4}"
            r"(?P<v>\d(?:[ -]?\d){3})(?![ -]?\d)\b" + _NOT_A_QUANTITY,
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
            _ONE_TIME_CODE + r"(?:\s*[,?:=])?(?:\s*(?:is|was|it['’]s|it says))?"
            r"\s*(?P<v>\d(?:[ ,-]{0,2}\d){3,7})\b",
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
        pattern=re.compile(
            r"(?:"
            + _PIN_NOUN + r"(?:[?.!]\s*(?:(?:it['’]s|it is|that['’]s|yes|yeah)[, ]+)?|"
            + _SAME_SENTENCE + r")"
            r"|\b(?:four|4|six|6)[ -]digit\s+(?:code|number)\b[^.?!\n\d]{0,24}"
            r"\b(?:atm|cash machine|cashpoint|debit card|bank card)\b[^.?!\n\d]{0,12})"
            + _PIN_VALUE,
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
        # "it's 2468, that's my pin"
        pattern=re.compile(
            r"\b(?=\d)" + _PIN_VALUE + r"[^.!?\n\d]{0,25}?\b(?:my|the|your|his|her|our|their)\s+"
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
            r"\b(?=(?:pass)?code)" + _OTHER_CODES + r"(?:pass)?code(?:['’]s)?\b" + _SAME_SENTENCE
            + r"(?:[.?!]\s*(?:it['’]s|it is|it says|that['’]s)\s+)?"
            + _CODE_VALUE,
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
            r"typed in|put in|sent me|gave me|just came through|just received|"
            r"expired[, ]+(?:the )?new one)\b[^.!?\n\d£$€]{0,30}?" + _SIX_DIGIT_CODE,
            re.IGNORECASE,
        ),
    ),
    PatternRule(
        kind="otp",
        label="One-time or verification code",
        severity="high",
        confidence=0.85,
        explanation="A short code sent by text can give someone access to an account.",
        replacement="[verification code removed]",
        pattern=re.compile(
            r"\b(?:text(?: message)?|sms|authenticator(?: app)?|texted me)"
            r"(?:\s+from\s+(?:you(?: guys)?|them|(?:my|the) bank))?"
            r"(?:['’]s|\s+(?:with|says|said|reads|shows|showing|is|has|was))?[,:\s]+"
            r"(?:(?:it['’]s|it is|saying)\s+)?"
            r"(?!(?:19|20)\d\d\b)" + _CODE_VALUE,
            re.IGNORECASE,
        ),
    ),
    PatternRule(
        kind="otp",
        label="One-time or verification code",
        severity="high",
        confidence=0.85,
        explanation="The speaker identified the number as a verification code.",
        replacement="[verification code removed]",
        pattern=re.compile(
            r"\b(?=\d)" + _CODE_VALUE
            + r"[,\s]+(?:(?:that['’]s|that is|is|was)\s+)?(?:(?:my|your|the)\s+)?"
            r"(?:" + _ONE_TIME_CODE + r"|\bcode (?:my bank|you|they) (?:sent|texted))\b",
            re.IGNORECASE,
        ),
    ),
    PatternRule(
        kind="payment_card_partial",
        label="Partial card reference",
        severity="medium",
        confidence=0.92,
        explanation="The final digits of a card can be used for identity checks.",
        replacement="[partial card reference removed]",
        pattern=re.compile(
            r"\b(?:last|final)[ -](?:four|4)(?: digits?)? (?:of|on|from) "
            r"(?:(?:my|the|your|his|her) )?(?:(?:credit|debit|payment) )?card"
            r"(?: number)?(?:[ ,]+(?:are|is|were|was|at))?" + _ASR_PAUSE
            + r"(?P<v>\d(?:[ .,-]{0,3}\d){3})\b(?![ .,-]{0,3}\d)" + _NOT_A_QUANTITY,
            re.IGNORECASE,
        ),
    ),
    PatternRule(
        kind="payment_card_partial",
        label="Incomplete card number",
        severity="high",
        confidence=0.85,
        explanation=(
            "The speaker introduced a card number, but only a fragment was recognised. "
            "Check the recording for digits the transcript may have lost."
        ),
        replacement="[partial card reference removed]",
        pattern=re.compile(_CARD_CUE + _CARD_FRAGMENT, re.IGNORECASE),
    ),
    PatternRule(
        kind="passport",
        label="Passport number",
        severity="critical",
        confidence=0.85,
        explanation="Passport numbers are government identity documents. Never transmit them.",
        replacement="[passport number removed]",
        pattern=re.compile(
            r"\bpassport(?:\s+(?:number|no\.?))?(?:['’]s|\s*(?:is|was|=|:|,|\?))?\s*"
            r"(?P<v>(?=[A-Z]{0,10}\d)[A-Z0-9](?:[A-Z0-9]|(?<=\d)[ -]\d){5,10})\b"
            r"(?![ -]\d)",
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
        explanation="The caller introduced themselves after a greeting.",
        replacement="[name removed]",
        pattern=re.compile(
            r"\b(?:hi(?: there)?|hello|hey|good (?:morning|afternoon|evening|day))"
            r"[\s,.!]{1,12}this is\s+"
            r"(?P<v>" + _FULL_FIELD_NAME + r")(?=\s*(?:[,.!;]|$|speaking\b|calling\b))",
            re.IGNORECASE,
        ),
    ),
    PatternRule(
        kind="person_name",
        label="Person name",
        severity="medium",
        confidence=0.8,
        explanation="A speaker gave their name after a greeting.",
        replacement="[name removed]",
        # Only a greeting plus an introduction supports a lone first name.
        # Keep case for a single name and require a natural stopping point.
        pattern=re.compile(
            r"\b" + _any_of("hi", "hello", "hi there", "hey", "good morning",
                              "good afternoon", "good evening", "good day")
            + r"[\s,.!]{1,12}" + _anycase("this is")
            + r"\s+(?P<v>(?!(?:Urgent|Important|Regarding|About|Amazing|Perfect|"
            r"Excellent|Reception|Emergency|Fine|Great|Wonderful)\b)"
            + _NAME_WORD + r")(?=\s*(?:[,.!;]|$|"
            + _any_of("speaking", "calling", "here", "from") + r"\b))"
        ),
    ),
    PatternRule(
        kind="name_spelling",
        label="Spelled name",
        severity="medium",
        confidence=0.85,
        explanation="A spoken spelling can reveal a name even after the name is masked.",
        replacement="[spelling removed]",
        pattern=re.compile(
            r"\b(?:spelled|spelt|spells?|spelling(?: is)?|(?:first|last|my|full|sur) ?name is)"
            r"(?:\s+(?:it|like|out|as|that|is|for you)){0,3}"
            r"[\s,:.]{1,8}(?P<v>[a-z](?:[\s.,]{1,6}[a-z]){2,31})\b", re.I,
        ),
    ),
    PatternRule(
        kind="name_spelling",
        label="Spelled name",
        severity="medium",
        confidence=0.85,
        explanation="A name spelled letter by letter can still identify a caller.",
        replacement="[spelling removed]",
        pattern=re.compile(
            r"\b(?:(?:it['’]s|i['’]m|this is|i am)\s+" + _FULL_FIELD_NAME
            + r"|(?:my|his|her|their)\s+(?:(?:first|last|full)\s+)?(?:sur)?name"
            r"(?:['’]s|\s+is)?(?:\s+" + _FIELD_NAME + r")?)"
            r"[,;:\s]{1,8}(?:(?:spelled|spelt|that['’]s|spelling is)\s+)?"
            rf"(?P<v>[{_LETTER}](?:\s*-\s*[{_LETTER}]){{1,31}})\b(?!-)",
            re.IGNORECASE,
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
            r"\b(?:(?:my|his|her|their)\s+(?:full |legal |preferred )?name|"
            r"(?:full|legal|first|last|middle|given|family|preferred)\s+name|surname|"
            r"(?:" + "|".join(_RELATIONS) + r")['’]s\s+name|^name|name(?=\s+(?:on|for)\b))"
            r"(?:\s+(?:on|for)\s+(?:the |my )?(?:account|booking|reservation|order|file))?"
            r"(?:['’]s|\s+(?:is|was|would be|should be)|\s*[:,])"
            r"[\s,.:]{1,12}(?:(?:uh|um|erm|er)[\s,.:]{1,8}){0,2}"
            r"(?P<v>(?:[a-z]\.\s*){0,2}" + _FIELD_NAME + ")",
            re.IGNORECASE,
        ),
    ),
    PatternRule(
        kind="person_name",
        label="Person name",
        severity="medium",
        confidence=0.8,
        explanation="The speaker supplied a name.",
        replacement="[name removed]",
        pattern=re.compile(
            r"\b" + _any_of("the name is", "the name's") + r"\s+(?P<v>" + _ANY_NAME + ")"
        ),
    ),
    PatternRule(
        kind="person_name",
        label="Person name",
        severity="medium",
        confidence=0.8,
        explanation="The speaker provided a first name or surname.",
        replacement="[name removed]",
        pattern=re.compile(
            r"\b(?:first name|last name|surname|family name|given name)"
            r"\s+(?P<v>" + _FIELD_WORD + r")(?=\s*(?:[.,;!?]|$|(?:last name|surname)\b))",
            re.IGNORECASE,
        ),
    ),
    PatternRule(
        kind="person_name",
        label="Person name",
        severity="medium",
        confidence=0.8,
        explanation="The caller identified themselves by name.",
        replacement="[name removed]",
        pattern=re.compile(
            r"\b(?:you['’]re speaking (?:to|with)|you are speaking (?:to|with)|"
            r"i['’]m called|i am called|i go by|(?:i['’]m|i am) calling on behalf of)"
            r"\s+(?P<v>" + _FIELD_NAME + ")",
            re.IGNORECASE,
        ),
    ),
    PatternRule(
        kind="person_name",
        label="Person name",
        severity="medium",
        confidence=0.8,
        explanation="The caller identified themselves by name.",
        replacement="[name removed]",
        pattern=re.compile(
            r"\b(?:it['’]s|this is|i['’]m|i am)\s+(?P<v>" + _FULL_FIELD_NAME
            + r")\s+(?:calling|speaking|here)\b",
            re.IGNORECASE,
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
            + r"(?:['’][Ss]|['’][Ll][Ll])?(?:\s+" + _any_of("is", "was", "be")
            + r")?\s+" + _anycase("under")
            + r"\s+(?P<v>(?:" + _NAME_WORD + r",\s+)?" + _FULL_NAME + ")"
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
            + r"\b,?\s+)(?P<v>" + _FULL_NAME + r"),?\s+"
            + _any_of("here", "speaking", "calling", "that's me", "that is me") + r"\b"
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
