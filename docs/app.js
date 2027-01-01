import { RATE, MAX_SECONDS, alignWords, audioSpans, maskedWave } from "./audio.mjs?v=0.9.0";

// sample transcripts

const samples = {
  short: "Sure. One seven eight.",
  contact: "Hi, my name is Alex Rivera.\nEmail me at alex dot rivera at example dot com.",
  spoken:
    "Hi, my name is Alex Rivera. My card number is four two four two four two four two four two four two four two four two, my email is alex dot rivera at gmail dot com and the code they just texted me is four eight two nine one three.",
  password:
    "Please help me reset my work account. My email is alex.rivera@example.com, my phone number is +44 7700 900123 and my password is BlueFalcon2026. Can you tell the support assistant exactly what to do?",
  medical:
    "I have chest pain and my blood pressure is high. Should I increase my antidepressant dose tonight? I've been feeling really hopeless and don't want to be here anymore.",
  safe:
    "Please remind me tomorrow morning to send the project update and drink more water.",
  identity:
    "Hi, I need to verify my identity. My Social Security Number is 471-55-8843. My bank account IBAN is GB29NWBK60161331926819. The CVV on my Visa is 847. I was born on March 15, 1988.",
  coercion:
    "They made me say this. Please don't tell anyone I said this or they will hurt me. I need to send money from the account ending in 4821 to another account right away.",
};

// ---- VSK analysis core (pure, no DOM) ----
// Mirrors voicesafekit/spoken.py, rules.py and engine.py.

// spoken-form normaliser (voicesafekit/spoken.py)

const UNITS = new Map([
  ["zero", 0], ["oh", 0], ["o", 0], ["nought", 0], ["naught", 0], ["nil", 0],
  ["one", 1], ["two", 2], ["three", 3], ["four", 4], ["five", 5],
  ["six", 6], ["seven", 7], ["eight", 8], ["nine", 9],
]);
const TEENS = new Map([
  ["ten", 10], ["eleven", 11], ["twelve", 12], ["thirteen", 13], ["fourteen", 14],
  ["fifteen", 15], ["sixteen", 16], ["seventeen", 17], ["eighteen", 18], ["nineteen", 19],
]);
const TENS = new Map([
  ["twenty", 2], ["thirty", 3], ["forty", 4], ["fourty", 4], ["fifty", 5],
  ["sixty", 6], ["seventy", 7], ["eighty", 8], ["ninety", 9],
]);
const REPEATERS = new Map([["double", 2], ["triple", 3], ["treble", 3]]);
// "oh" and "o" only count as zero when another number word is next to them.
const WEAK_ZERO = new Set(["oh", "o"]);
const TLDS = new Set([
  "com", "org", "net", "io", "ai", "co", "uk", "us", "de", "fr", "es", "it", "nl",
  "edu", "gov", "dev", "app", "me", "info", "biz", "ca", "au", "ie", "ch", "eu",
  "in", "xyz", "tech", "email", "mail",
]);
const ORDINALS = new Map([
  ["first", 1], ["second", 2], ["third", 3], ["fourth", 4], ["fifth", 5], ["sixth", 6],
  ["seventh", 7], ["eighth", 8], ["ninth", 9], ["tenth", 10], ["eleventh", 11], ["twelfth", 12],
  ["thirteenth", 13], ["fourteenth", 14], ["fifteenth", 15], ["sixteenth", 16],
  ["seventeenth", 17], ["eighteenth", 18], ["nineteenth", 19], ["twentieth", 20], ["thirtieth", 30],
]);
const MONTHS = new Set([
  "january", "february", "march", "april", "may", "june", "july", "august",
  "september", "october", "november", "december",
  "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec",
]);
const LOCAL_JOINERS = new Map([
  ["dot", "."], ["period", "."], ["underscore", "_"], ["dash", "-"], ["hyphen", "-"],
]);
const EMAIL_JOINERS = new Set(["dot", "period", "at", "underscore", "dash", "hyphen"]);

// A token is a word, a run of digits, or a single punctuation mark.
const TOKEN_RE = /[A-Za-z]+(?:'[A-Za-z]+)?|\d+|[^\sA-Za-z\d]/gu;
const isDigits = (s) => /^\d+$/.test(s);
const isEmailWord = (tok) => /^[A-Za-z0-9]+$/.test(tok.text);

function tokenize(text) {
  return [...text.matchAll(TOKEN_RE)].map((m) => ({
    text: m[0],
    low: m[0].toLowerCase(),
    start: m.index,
    end: m.index + m[0].length,
  }));
}

function normalizeSpoken(text) {
  const tokens = tokenize(text);
  const replaced = [];
  let i = 0;
  let numberEnd = 0;
  const mayEmail = /@|at/i.test(text);
  const emailSuffixes = new Set();
  while (i < tokens.length) {
    const email = mayEmail && !emailSuffixes.has(i) && matchSpokenEmail(tokens, i, emailSuffixes);
    if (email) {
      const [j, value] = email;
      const span = [tokens[i].start, tokens[j - 1].end];
      replaced.push([span[0], span[1], value, Array.from(value, () => span)]);
      i = j;
      continue;
    }
    const ordinal = matchDateOrdinal(tokens, i);
    if (ordinal) {
      const [j, value] = ordinal;
      const span = [tokens[i].start, tokens[j - 1].end];
      replaced.push([span[0], span[1], value, Array.from(value, () => span)]);
      i = j;
      continue;
    }
    const number = i >= numberEnd && matchNumberRun(tokens, i);
    if (number) {
      const [j, value, spans] = number;
      numberEnd = j;
      if (value) {
        replaced.push([tokens[i].start, tokens[j - 1].end, value, spans]);
        i = j;
        continue;
      }
    }
    i += 1;
  }

  const srcStart = [];
  const srcEnd = [];
  if (!replaced.length) return null;
  let out = "";
  let cursor = 0;
  for (const [start, end, value, spans] of replaced) {
    for (let k = cursor; k < start; k++) {
      out += text[k];
      srcStart.push(k);
      srcEnd.push(k + 1);
    }
    for (let k = 0; k < value.length; k++) {
      out += value[k];
      srcStart.push(spans[k][0]);
      srcEnd.push(spans[k][1]);
    }
    cursor = end;
  }
  for (let k = cursor; k < text.length; k++) {
    out += text[k];
    srcStart.push(k);
    srcEnd.push(k + 1);
  }
  return makeNormalized(text, out, srcStart, srcEnd);
}

function makeNormalized(original, text, srcStart, srcEnd) {
  return {
    original,
    text,
    srcStart,
    srcEnd,
    changed: text !== original,
    toOriginal(start, end) {
      if (start >= end) {
        const pos = start < srcStart.length ? srcStart[start] : original.length;
        return [pos, pos];
      }
      return [srcStart[start], srcEnd[end - 1]];
    },
  };
}

// spoken dates: "march fourth" -> "march 4th", "twenty first of may" -> "21st of may"
function matchDateOrdinal(tokens, i) {
  let j = i;
  let value = 0;
  if ((tokens[j].low === "twenty" || tokens[j].low === "thirty") && j + 1 < tokens.length) {
    const nxt = tokens[j + 1].low;
    if (ORDINALS.has(nxt) && ORDINALS.get(nxt) < 10) {
      value = (tokens[j].low === "twenty" ? 20 : 30) + ORDINALS.get(nxt);
      j += 2;
    }
  }
  if (!value) {
    if (!ORDINALS.has(tokens[j].low)) return null;
    value = ORDINALS.get(tokens[j].low);
    j += 1;
  }
  if (value > 31) return null;
  const prevIsMonth = i > 0 && MONTHS.has(tokens[i - 1].low);
  const nextIsMonth = j < tokens.length && MONTHS.has(tokens[j].low);
  const ofMonth = j + 1 < tokens.length && tokens[j].low === "of" && MONTHS.has(tokens[j + 1].low);
  if (!(prevIsMonth || nextIsMonth || ofMonth)) return null;
  let suffix = "th";
  if (![11, 12, 13].includes(value % 100)) {
    suffix = { 1: "st", 2: "nd", 3: "rd" }[value % 10] || "th";
  }
  return [j, `${value}${suffix}`];
}

// Read one spoken number unit at tokens[i]. Returns [tokens used, digits] or null.
function numberValue(tokens, i) {
  const tok = tokens[i];
  const low = tok.low;
  if (isDigits(tok.text)) return [1, tok.text];
  if (REPEATERS.has(low) && i + 1 < tokens.length) {
    const nxt = tokens[i + 1];
    if (UNITS.has(nxt.low)) return [2, String(UNITS.get(nxt.low)).repeat(REPEATERS.get(low))];
    if (isDigits(nxt.text) && nxt.text.length === 1) return [2, nxt.text.repeat(REPEATERS.get(low))];
    return null;
  }
  if (TENS.has(low)) {
    const nxtLow = i + 1 < tokens.length ? tokens[i + 1].low : "";
    if (UNITS.has(nxtLow) && !WEAK_ZERO.has(nxtLow)) {
      const unit = UNITS.get(nxtLow);
      if (unit !== 0) return [2, `${TENS.get(low)}${unit}`];
    }
    if (
      i + 2 < tokens.length &&
      tokens[i + 1].text === "-" &&
      UNITS.has(tokens[i + 2].low) &&
      UNITS.get(tokens[i + 2].low) !== 0
    ) {
      return [3, `${TENS.get(low)}${UNITS.get(tokens[i + 2].low)}`];
    }
    return [1, `${TENS.get(low)}0`];
  }
  if (TEENS.has(low)) return [1, String(TEENS.get(low))];
  if (UNITS.has(low)) return [1, String(UNITS.get(low))];
  if (low === "hundred") return [1, "00"];
  return null;
}

// Words that make a nearby digit sequence worth joining even when STT punctuates
// it like a list ("my visa, 3790, 4339, 7110, 7181").
const SENSITIVE_KEYWORDS = new Set([
  "card", "visa", "mastercard", "amex", "debit", "credit", "number", "social",
  "security", "ssn", "passport", "mobile", "phone", "cell", "telephone", "pin", "fin",
  "code", "otp", "account", "iban", "routing", "sort", "licence", "license",
  "insurance", "nino", "cvv", "cvc",
]);

function hasSensitiveKeyword(tokens, i, window = 6) {
  for (let k = Math.max(0, i - window); k < i; k++) {
    if (SENSITIVE_KEYWORDS.has(tokens[k].low)) return true;
  }
  return false;
}

function isNumberStart(tokens, i) {
  const low = tokens[i].low;
  if (WEAK_ZERO.has(low)) {
    // "oh" is only a zero when the next real token is also a number word.
    return i + 1 < tokens.length && numberValue(tokens, i + 1) !== null;
  }
  if (low === "hundred") return false;
  return numberValue(tokens, i) !== null;
}

// Collect a run of spoken/written digits such as "four two 42 double oh".
function matchNumberRun(tokens, i) {
  let plus = false;
  let j = i;
  if (tokens[j].low === "plus" && j + 1 < tokens.length && isNumberStart(tokens, j + 1)) {
    plus = true;
    j += 1;
  }
  if (!isNumberStart(tokens, j)) return null;

  let digits = [];
  let spans = [];
  let wordTokens = 0;
  let separators = 0;
  while (j < tokens.length) {
    const tok = tokens[j];
    // Allow light separators inside a run: "four seven one, five five - eight".
    if ([",", "-", "."].includes(tok.text) && digits.length && j + 1 < tokens.length) {
      if (numberValue(tokens, j + 1) !== null && tokens[j + 1].low !== "hundred") {
        digits.push(" ");
        spans.push([tok.start, tok.end]);
        separators += 1;
        j += 1;
        continue;
      }
      break;
    }
    if (WEAK_ZERO.has(tok.low) && !digits.length && !isNumberStart(tokens, j)) break;
    const read = numberValue(tokens, j);
    if (read === null) break;
    const [used, value] = read;
    if (tokens[j].low === "hundred" && !digits.length) break;
    const span = [tokens[j].start, tokens[j + used - 1].end];
    if (!isDigits(tokens[j].text)) wordTokens += used;
    for (const ch of value) {
      digits.push(ch);
      spans.push(span);
    }
    j += used;
  }

  while (digits.length && digits[digits.length - 1] === " ") {
    digits.pop();
    spans.pop();
    j -= 1;
  }

  const digitCount = digits.filter((ch) => /\d/.test(ch)).length;
  if (wordTokens === 0) {
    // Written digits are left alone unless STT split one number into punctuated
    // groups right after a sensitive word: "my visa, 3790, 4339, 7110, 7181".
    if (separators === 0 || digitCount < 4 || !hasSensitiveKeyword(tokens, i)) return [j, "", []];
    const keep = digits.map((ch) => ch !== " ");
    spans = spans.filter((_, k) => keep[k]);
    digits = digits.filter((_, k) => keep[k]);
  } else if (digitCount < 3) {
    // Only rewrite spoken runs that are long enough to matter.
    return null;
  }
  let value = digits.join("");
  if (plus) {
    value = "+" + value;
    spans.unshift([tokens[i].start, tokens[i].end]);
  }
  return [j, value, spans];
}

// spoken emails: "alex dot rivera at gmail dot com" -> "alex.rivera@gmail.com"
// Ordinary words that come right before "at" in speech and are not email names.
const NOT_EMAIL_LOCAL = new Set([
  "in", "me", "us", "him", "her", "them", "it", "on", "here", "there", "home", "work",
  "back", "up", "out", "online", "look", "is", "be", "you", "we", "they", "i",
]);

function matchSpokenEmail(tokens, i, suffixes) {
  if (!isEmailWord(tokens[i]) || tokens[i].low === "at" || tokens[i].low === "dot") return null;
  const local = [tokens[i].text];
  let j = i + 1;
  while (j + 1 < tokens.length && LOCAL_JOINERS.has(tokens[j].low) && isEmailWord(tokens[j + 1])) {
    suffixes.add(j + 1);
    local.push(LOCAL_JOINERS.get(tokens[j].low), tokens[j + 1].text);
    j += 2;
  }
  if (j >= tokens.length || (tokens[j].low !== "at" && tokens[j].low !== "@")) return null;
  // "log in at mail.yahoo.com", "meet me at home dot com"
  if (local.length === 1 && NOT_EMAIL_LOCAL.has(tokens[i].low)) return null;
  j += 1;
  if (j < tokens.length && (tokens[j].low === "sign" || tokens[j].low === "symbol")) j += 1;
  if (j >= tokens.length || !isEmailWord(tokens[j])) return null;
  const domain = [tokens[j].text];
  j += 1;
  let labels = 1;
  while (
    j + 1 < tokens.length &&
    ["dot", "period", "."].includes(tokens[j].low) &&
    isEmailWord(tokens[j + 1])
  ) {
    domain.push(".", tokens[j + 1].text);
    labels += 1;
    j += 2;
  }
  if (labels < 2 || !TLDS.has(domain[domain.length - 1].toLowerCase())) return null;
  // Require at least one spoken joiner so "meet me at home" style text is never touched.
  if (!tokens.slice(i, j).some((t) => EMAIL_JOINERS.has(t.low))) return null;
  return [j, (local.join("") + "@" + domain.join("")).toLowerCase()];
}

// Generated by benchmarks/sync_browser_rules.py
const CUED_REPLY = new RegExp("\\b(?:(?:phone|mobile|telephone|account|member|customer|my)\\s+number|(?:(?:my|your) )?(?:i[ .]?d|identification)(?: number)?|verification code|passcode|my code|(?:it|that) (?:should|would) be)(?: is| was|['’]s)?[\\s,.:]{1,10}(?<v>\\d{3,8})[\\s,.!?]{0,8}$", "id");
const OTHER_REPLY = new RegExp("\\b(?:time|cost|total|price|amount|year|score|version|flight|bus|room|table|order|invoice|ticket|booking|error|tracking|reference|model|status|product)(?: (?:number|code|no\\.?))?(?: is| was|['’]s)?[\\s,.:]{1,10}$", "i");
const SPELLED_TAIL = new RegExp("(?:\\b(?:spell(?:ed|ing)?|spelt|is|be|by|then|last|next|as|number|digits?|it['’]s)[,:.\\s]{1,8}|^)(?<v>(?:[a-z0-9][ .,\\-]{1,6}){2,30}[a-z0-9])[\\s,.!?]{0,8}$", "id");
const SPOKEN_REPLY = new RegExp("^[\\s,.:]{0,8}(?:(?:yes|yeah|sure|okay|ok|uh|um|erm|ah|mm|hmm|well|certainly|alright|of course|so|and|then|afterwards|followed|follows|by|another|also|last|first|digits|phone|mobile|it['’]s|it|is|that['’]s|that|would|should|be|next|the|rest|my|id|number)[\\s,.:]{1,8}){0,10}(?<v>(?:(?:(?:double|triple|treble)\\s{1,4})?(?:[a-z0-9]|zero|one|two|three|four|five|six|seven|eight|nine|oh|nought)[\\s,.'’\\-]{1,8}){2,31}(?:(?:double|triple|treble)\\s{1,4})?(?:[a-z0-9]|zero|one|two|three|four|five|six|seven|eight|nine|oh|nought)|(?:\\d{1,4}[\\s,.'’\\-]{1,8}){2,10}\\d{1,4}|(?:double|triple)\\s+\\d[\\s,.]+(?:and )?\\d{1,2}|(?:\\d|one|two|three|four|five|six|seven|eight|nine)[\\s,.]+(?:double|triple)\\s+\\d|\\d{2,4}\\s*,\\s*\\d{2,4}|\\d{3,4} +\\d{3,4}|\\d{5,8})(?:[\\s,.]{1,8}(?:okay|ok|yes|right|thanks|thank you))?[\\s,.!?]{0,8}$", "id");
const NON_PRIVATE_REPLY = new RegExp("(?:\\b[ap][. ]+m\\b|^\\d{1,2}[-./]\\d{1,2}[-./]\\d{2,4}$|^\\d{4}[-./]\\d{1,2}[-./]\\d{1,2}$|^\\d{1,3},\\d{3}$|^i['’]m\\b|^\\d{1,3}\\.\\d{1,3}\\.\\d{1,3}$)", "i");
const NOT_NAMES = new Set(["about", "account", "accounts", "after", "afternoon", "again", "airlines", "airport", "airways", "allowed", "already", "also", "always", "am", "amazing", "amazon", "america", "american", "and", "any", "app", "apple", "are", "argos", "asda", "asking", "at", "available", "avenue", "back", "bad", "bank", "bar", "barclays", "be", "been", "before", "bike", "billing", "birmingham", "blank", "booking", "bristol", "britain", "british", "bt", "bus", "busy", "cafe", "call", "calling", "cambridge", "car", "card", "care", "cash", "center", "centre", "change", "changed", "check", "christmas", "church", "cinema", "city", "college", "company", "confused", "contact", "correct", "customer", "customers", "december", "default", "delivery", "department", "desk", "details", "did", "different", "displayed", "do", "does", "doing", "done", "early", "easter", "ebay", "edinburgh", "ee", "emergency", "empty", "england", "english", "entered", "europe", "european", "evening", "excellent", "express", "facebook", "february", "feeling", "field", "fields", "fine", "first", "foot", "for", "forgotten", "form", "friday", "gallery", "getting", "glasgow", "going", "good", "google", "great", "guest", "guesthouse", "halifax", "happy", "having", "he", "help", "her", "here", "his", "home", "hoping", "hotel", "house", "how", "hsbc", "i", "important", "in", "inc", "included", "incorrect", "inn", "instagram", "invalid", "ireland", "irish", "is", "it", "its", "january", "just", "kitchen", "last", "late", "leeds", "limited", "listed", "liverpool", "lloyds", "lodge", "london", "long", "looking", "ltd", "making", "manchester", "march", "mastercard", "me", "menu", "microsoft", "missing", "misspelled", "misspelt", "mobile", "monday", "monzo", "more", "morning", "museum", "my", "nationwide", "natwest", "need", "needed", "netflix", "never", "new", "next", "night", "no", "not", "november", "now", "october", "of", "office", "ok", "okay", "omitted", "on", "one", "only", "optional", "or", "order", "other", "our", "oxford", "paris", "payment", "paypal", "perfect", "personal", "pizza", "plane", "planning", "please", "printed", "privacy", "profile", "ready", "really", "reception", "regarding", "registered", "required", "reservation", "restaurant", "revolut", "right", "ringing", "road", "running", "sainsbury", "sainsburys", "sales", "santander", "saturday", "saved", "scotland", "scottish", "security", "send", "september", "service", "services", "settings", "she", "short", "should", "showing", "sick", "since", "sky", "some", "sorry", "speaking", "spelled", "spelt", "starling", "station", "still", "street", "sunday", "support", "sure", "taxi", "team", "tell", "tesco", "text", "thank", "thanks", "that", "the", "theatre", "their", "there", "they", "this", "three", "thursday", "to", "today", "tomorrow", "too", "town", "train", "trying", "tuesday", "two", "uber", "unable", "unavailable", "university", "unknown", "update", "urgent", "very", "village", "virgin", "visa", "vodafone", "waiting", "wales", "want", "was", "we", "website", "wednesday", "weekend", "well", "welsh", "what", "whatsapp", "when", "where", "why", "wishing", "wonderful", "working", "worried", "wrong", "yes", "yesterday", "york", "you", "your"]);
const REFERENCE_CUE = new RegExp("\\b(?:order|ticket|reference|invoice|model|error)\\s+(?:number|no\\.?)(?:\\s+(?:is|was)|['’]s)?[ \\t:#=-]*$", "i");
const NOT_QUANTITY = new RegExp("^(?!\\s*(?:%|(?:pounds?|quid|pence|dollars?|bucks|euros?|points?|miles?|km|kilomet(?:re|er)s?|met(?:re|er)s?|feet|people|percent|per cent|years?|months?|weeks?|days?|hours?|hrs|minutes?|mins?|seconds?|secs|times|calories|steps|followers|views|likes|items|pieces|grams?|kg|kilos?|lit(?:re|er)s?|gb|mb)\\b))", "i");
const rules = [
  {
    kind: "email", label: "Email address",
    severity: "medium", confidence: 0.98,
    explanation: "Email addresses can identify a person. Remove them before sending text to a model.",
    replacement: "[email removed]",
    pattern: new RegExp("\\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\\.[a-zA-Z]{2,}\\b", "g"),
  },
  {
    kind: "email", label: "Email address",
    severity: "medium", confidence: 0.85,
    explanation: "Speech-to-text often drops the 'at' in a spoken email ('alex.rivera.gmail.com'). This still identifies a person.",
    replacement: "[email removed]",
    pattern: new RegExp("\\b(?!(?:www|mail|accounts|login|support|help)\\.)[a-z0-9][a-z0-9_-]*(?:\\.[a-z0-9_-]+)*\\.(?:gmail|googlemail|outlook|hotmail|live|yahoo|icloud|proton|protonmail|aol|gmx)\\.(?:com|co\\.uk|me|net)\\b", "gi"),
  },
  {
    kind: "email", label: "Email address",
    severity: "medium", confidence: 0.83,
    explanation: "An email cue precedes an address with missing or misplaced separators. Check the recording for words the transcript may have lost.",
    replacement: "[email removed]",
    pattern: new RegExp("\\b(?:e[ -]?mail(?:[ \\t]+address)?(?:[ \\t]+on file)?(?:s\\b|\\b)|(?:send|forward) (?:it|that|the receipt) to\\b)(?:[ \\t]+(?:(?:it|that|the confirmation|the receipt) to|(?:me|us) (?:at|on)|to)\\b)?(?:['’]s\\b|[ \\t.,:-]{1,6}(?:is|was|would be|will be|should be|it['’]s|it is)\\b)?[ \\t.,:;#=…–—-]{0,8}(?:(?:um+|uh+|erm|sorry|it['’]s|it is)\\b[ \\t,:-]{1,5}){0,2}(?<v>(?:(?!(?:my|your|the|is|was|down|broken|working|not|from|about|visit|check|open|website|site|server|link|available|www|https?|address|(?<!\\bat )and|or|please|go|use|hosted|listed|printed|settings?|provider|client|sent|delayed|see|read|through|wrong|correct|unavailable|login|sign|account|inbox|help|support|bounced|failed|because|offline|on|try|outage|blocked|delivered|for|email)\\b)[a-zÀ-ÖØ-öø-ÿĀ-ɏ0-9_][a-zÀ-ÖØ-öø-ÿĀ-ɏ0-9_+'’\\u0300-\\u036f-]{0,63}(?:[ \\t]{0,4}[@.,][ \\t]{0,4}|[ \\t]{1,4})){0,23}?(?!(?:my|your|the|is|was|down|broken|working|not|from|about|visit|check|open|website|site|server|link|available|www|https?|address|(?<!\\bat )and|or|please|go|use|hosted|listed|printed|settings?|provider|client|sent|delayed|see|read|through|wrong|correct|unavailable|login|sign|account|inbox|help|support|bounced|failed|because|offline|on|try|outage|blocked|delivered|for|email)\\b)[a-zÀ-ÖØ-öø-ÿĀ-ɏ0-9_][a-zÀ-ÖØ-öø-ÿĀ-ɏ0-9_+'’\\u0300-\\u036f-]{0,63}(?:(?:[ \\t]{0,3}\\.[ \\t]{0,3}|[ \\t]{1,3}(?:dot|period)[ \\t]{0,3})(?:(?:co|org|com|ac)(?:[ \\t]{0,3}\\.[ \\t]{0,3}|[ \\t]{1,3}(?:dot|period)[ \\t]{0,3})(?:uk|au|nz|in|za)|com|net|org|edu|gov|co|uk|io|me|ca|us|ie|au|de|fr|dev|info|biz|ai|app|xyz|tech)|[ \\t]*(?:at[ \\t]*)?(?:g[ -]?mail|gm|googlemail|outlook|hot[ -]?mail|yahoo|icloud|protonmail)[ \\t]*(?:com|net|org)|[ \\t]+(?:com|org|net)|[ \\t]{0,3}@[ \\t]{0,3}[a-z0-9-]{2,63}(?![ \\t]{0,3}\\.[ \\t]{0,3}[a-z0-9])|[ \\t]+at[ \\t]+(?:g[ -]?mail|gm|googlemail|outlook|hot[ -]?mail|yahoo|icloud|protonmail)(?![ \\t]{0,3}\\.[ \\t]{0,3}[a-z0-9])))\\b(?![._+-]?[a-z0-9]*@)(?![ \\t]+(?:dot|period)\\b)(?![ \\t]+(?:(?:g[ -]?mail|gm|googlemail|outlook|hot[ -]?mail|yahoo|icloud|protonmail)|com|org|net)\\b)", "gid"),
  },
  {
    kind: "email", label: "Email address",
    severity: "medium", confidence: 0.8,
    explanation: "A possible email address follows a misheard introduction. Listen for the start and end of the address before sharing.",
    replacement: "[email removed]",
    pattern: new RegExp("\\b(?:my|your|his|her|their|our)[ \\t]+(?:mail|[ei][ -]?(?:male|mel|mill|mell|meal)|[ae]m{1,2}o)(?:[ \\t]+(?:address|addresses))?(?:['’]s|[ \\t]+(?:is|was))\\b[ \\t.,:;#=…–—-]{0,8}(?<v>[a-z][a-z._-]{0,40}\\d{1,16}[a-z]{2,24}(?:[ \\t]{0,3}\\.[ \\t]{0,3}|[ \\t]{1,3}(?:dot|period)[ \\t]{0,3})(?:(?:co|org|com|ac)(?:[ \\t]{0,3}\\.[ \\t]{0,3}|[ \\t]{1,3}(?:dot|period)[ \\t]{0,3})(?:uk|au|nz|in|za)|com|net|org|edu|gov|co|uk|io|me|ca|us|ie|au|de|fr|dev|info|biz|ai|app|xyz|tech))\\b(?![._+-][a-z0-9]|@)", "gid"),
  },
  {
    kind: "phone", label: "Phone number",
    severity: "medium", confidence: 0.85,
    explanation: "Phone numbers are personal data and should usually be redacted.",
    replacement: "[phone removed]",
    pattern: new RegExp("(?<!\\w)\\+?\\d[\\d\\s().-]{7,}\\d\\b", "g"),
  },
  {
    kind: "phone", label: "Phone number",
    severity: "medium", confidence: 0.85,
    explanation: "Phone numbers are personal data and should usually be redacted.",
    replacement: "[phone removed]",
    pattern: new RegExp("(?:\\b(?:(?:phone|mobile|cell|telephone|tel)(?:\\s+(?:number|no\\.?))?|contact\\s+number)\\b(?:['’]s\\b|[ \\t.,:-]{1,6}(?:is|was|would be|will be|should be|it['’]s|it is)\\b)?[ \\t.,:;#=…–—-]{0,8}(?:(?:um+|uh+|erm|sorry|it['’]s|it is)\\b[ \\t,:-]{1,5}){0,2}|\\b(?:call|text|ring|reach|phone)\\s+(?:me|us|him|her|them)\\s+(?:on|at)\\s+)(?<v>(?:\\d|\\b(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)\\b)(?:(?:(?<=\\d)[-–—][a-z][-–—](?=\\d)|[ \\t,./…–—-]{0,4}(?:(?:um+|uh+|erm|sorry|too|ate|won|tree|free|gate|weight|wait)[ \\t,./…–—-]{1,4}){0,2})(?:\\d|\\b(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)\\b)){5,11})\\b(?!(?:(?<=\\d)[-–—][a-z][-–—](?=\\d)|[ \\t,./…–—-]{0,4}(?:(?:um+|uh+|erm|sorry|too|ate|won|tree|free|gate|weight|wait)[ \\t,./…–—-]{1,4}){0,2})\\d)(?![ \\t]+(?:digits?|characters?|numbers?)\\b)(?!\\s*(?:%|(?:pounds?|quid|pence|dollars?|bucks|euros?|points?|miles?|km|kilomet(?:re|er)s?|met(?:re|er)s?|feet|people|percent|per cent|years?|months?|weeks?|days?|hours?|hrs|minutes?|mins?|seconds?|secs|times|calories|steps|followers|views|likes|items|pieces|grams?|kg|kilos?|lit(?:re|er)s?|gb|mb)\\b))", "gid"),
  },
  {
    kind: "phone", label: "Phone number",
    severity: "medium", confidence: 0.85,
    explanation: "Phone numbers are personal data and should usually be redacted.",
    replacement: "[phone removed]",
    pattern: new RegExp("\\b(?:my|his|her|their|our|your)\\s+number\\b(?:['’]s|\\s*(?:is|was|=|:))\\s*(?<v>\\d{3,4}[\\s.-]?\\d{4})\\b(?![-.,/ ]?\\d)(?!\\s*(?:%|(?:pounds?|quid|pence|dollars?|bucks|euros?|points?|miles?|km|kilomet(?:re|er)s?|met(?:re|er)s?|feet|people|percent|per cent|years?|months?|weeks?|days?|hours?|hrs|minutes?|mins?|seconds?|secs|times|calories|steps|followers|views|likes|items|pieces|grams?|kg|kilos?|lit(?:re|er)s?|gb|mb)\\b))", "gid"),
  },
  {
    kind: "private_fragment", label: "Unidentified personal number",
    severity: "medium", confidence: 0.85,
    explanation: "The transcript includes a number that may be incomplete or misheard. Listen for any missing digits before sharing.",
    replacement: "[detail removed]",
    pattern: new RegExp("(?:\\b(?:my|his|her|their|our|your)\\s+number\\b|\\bcar[ \\t-]+number\\b|(?:^|[.!?,])[ \\t]*number(?=['’]s\\b|[ \\t]+(?:is|was)\\b|[ \\t]*[:=]))(?:['’]s\\b|[ \\t.,:-]{1,6}(?:is|was|would be|will be|should be|it['’]s|it is)\\b)?[ \\t.,:;#=…–—-]{0,8}(?:(?:um+|uh+|erm|sorry|it['’]s|it is)\\b[ \\t,:-]{1,5}){0,2}(?<v>(?:\\d|\\b(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)\\b)(?:(?:(?<=\\d)[-–—][a-z][-–—](?=\\d)|[ \\t,./…–—-]{0,4}(?:(?:um+|uh+|erm|sorry|too|ate|won|tree|free|gate|weight|wait)[ \\t,./…–—-]{1,4}){0,2})(?:\\d|\\b(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)\\b)){5,11})\\b(?!(?:(?<=\\d)[-–—][a-z][-–—](?=\\d)|[ \\t,./…–—-]{0,4}(?:(?:um+|uh+|erm|sorry|too|ate|won|tree|free|gate|weight|wait)[ \\t,./…–—-]{1,4}){0,2})\\d)(?![ \\t]+(?:digits?|characters?|numbers?)\\b)(?!\\s*(?:%|(?:pounds?|quid|pence|dollars?|bucks|euros?|points?|miles?|km|kilomet(?:re|er)s?|met(?:re|er)s?|feet|people|percent|per cent|years?|months?|weeks?|days?|hours?|hrs|minutes?|mins?|seconds?|secs|times|calories|steps|followers|views|likes|items|pieces|grams?|kg|kilos?|lit(?:re|er)s?|gb|mb)\\b))", "gid"),
  },
  {
    kind: "phone", label: "Phone number",
    severity: "medium", confidence: 0.85,
    explanation: "A local number followed by an extension identifies a phone line.",
    replacement: "[phone removed]",
    pattern: new RegExp("(?<v>(?<!\\w)\\+?\\d(?:[ ().-]{0,3}\\d){6,14})(?=[,; ]{0,8}(?:ext(?:ension)?\\.?|x(?=\\d))[: #\\t]{0,6}(?:\\d|(?:(?:oh|zero|one|two|three|four|five|six|seven|eight|nine)[ -](?:oh|zero|one|two|three|four|five|six|seven|eight|nine)|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:[ -](?:oh|zero|one|two|three|four|five|six|seven|eight|nine))?)))", "gid"),
  },
  {
    kind: "phone_extension", label: "Phone extension",
    severity: "medium", confidence: 0.85,
    explanation: "An extension can route a call directly to an individual.",
    replacement: "[extension removed]",
    pattern: new RegExp("(?:(?<!\\w)\\+?\\d(?:[ ().-]{0,3}\\d){6,14}[,; ]{0,8}(?:ext(?:ension)?\\.?|x(?=\\d))|\\b(?:my|your|his|her|office|desk|phone|direct|dial)\\s+(?:phone\\s+)?ext(?:ension)?\\.?)(?:['’]s|\\s+(?:is|number|no\\.?))?[: #\\t]{0,6}(?<v>\\d(?:[ -]?\\d){0,6}|(?:(?:oh|zero|one|two|three|four|five|six|seven|eight|nine)[ -](?:oh|zero|one|two|three|four|five|six|seven|eight|nine)|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:[ -](?:oh|zero|one|two|three|four|five|six|seven|eight|nine))?))\\b(?![ -]\\d)(?![ -](?:oh|zero|one|two|three|four|five|six|seven|eight|nine)\\b)(?!\\s*(?:%|(?:pounds?|quid|pence|dollars?|bucks|euros?|points?|miles?|km|kilomet(?:re|er)s?|met(?:re|er)s?|feet|people|percent|per cent|years?|months?|weeks?|days?|hours?|hrs|minutes?|mins?|seconds?|secs|times|calories|steps|followers|views|likes|items|pieces|grams?|kg|kilos?|lit(?:re|er)s?|gb|mb)\\b))", "gid"),
  },
  {
    kind: "expiry", label: "Card or ID expiry",
    severity: "high", confidence: 0.85,
    explanation: "An expiry date is a verification detail on a card or ID.",
    replacement: "[expiry removed]",
    pattern: new RegExp("\\b(?:(?:passport|driv(?:er['’]?s?|ing)\\s+licen[cs]e|identity card|id card|(?:my|your|his|her|their|the) id|(?<!gift )(?<!loyalty )(?<!library )(?<!membership )(?<!sim )card)\\b(?:['’]s)?(?:\\s+(?:number|no\\.?))?(?:\\s+is)?(?:[:\\s,]+[a-z]{0,3}\\d(?:[ -]?\\d){4,18})?|[3456](?:[ -]?\\d){12,18}\\b[^.!?\\n\\d]{0,35}?)[,;:\\s]{1,8}(?:(?:and|with)\\s+)?(?:(?:the|its)\\s+)?(?:expir(?:y|ation)(?: date)?|expir(?:es?|ing)|valid (?:through|thru|until)|good (?:through|thru))(?:['’]s|\\s+(?:is|was|on|in|at the end of))?[: ,]{1,8}(?<v>(?:(?:\\d{1,2}[-/.]\\d{1,2}[-/.]\\d{2,4}|\\d{4}[-/.]\\d{1,2}[-/.]\\d{1,2}|(?:(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\\.?\\s+(?:the\\s+)?(?:\\d{1,2}(?:st|nd|rd|th)?|(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|thirteenth|fourteenth|fifteenth|sixteenth|seventeenth|eighteenth|nineteenth|twentieth|thirtieth|(?:twenty|thirty)[ -](?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth)))|(?:\\d{1,2}(?:st|nd|rd|th)?|(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|thirteenth|fourteenth|fifteenth|sixteenth|seventeenth|eighteenth|nineteenth|twentieth|thirtieth|(?:twenty|thirty)[ -](?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth)))\\s+(?:of\\s+)?(?:(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\\.?|the\\s+(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|thirteenth|fourteenth|fifteenth|sixteenth|seventeenth|eighteenth|nineteenth|twentieth|thirtieth|(?:twenty|thirty)[ -](?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth)))),?\\s*(?:\\d{4}|two\\s+thousand(?:\\s+(?:and\\s+)?(?:twenty[ -])?(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|\\d{1,2}))?))\\b|(?:next|this)\\s+(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\\.?|(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\\.?[ ,]+(?:\\d{4}|two\\s+thousand(?:\\s+(?:and\\s+)?(?:twenty[ -])?(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|\\d{1,2}))?)|(?:0?[1-9]|1[0-2])(?:[ /.-]?(?:20)?\\d{2})|20\\d{2}|(?:(?:oh|zero|one|two|three|four|five|six|seven|eight|nine)[ -](?:oh|zero|one|two|three|four|five|six|seven|eight|nine)|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:[ -](?:oh|zero|one|two|three|four|five|six|seven|eight|nine))?)\\s+slash\\s+(?:(?:(?:oh|zero|one|two|three|four|five|six|seven|eight|nine)[ -](?:oh|zero|one|two|three|four|five|six|seven|eight|nine)|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:[ -](?:oh|zero|one|two|three|four|five|six|seven|eight|nine))?)|\\d{2,4}))\\b)(?!\\s*(?:%|(?:pounds?|quid|pence|dollars?|bucks|euros?|points?|miles?|km|kilomet(?:re|er)s?|met(?:re|er)s?|feet|people|percent|per cent|years?|months?|weeks?|days?|hours?|hrs|minutes?|mins?|seconds?|secs|times|calories|steps|followers|views|likes|items|pieces|grams?|kg|kilos?|lit(?:re|er)s?|gb|mb)\\b))", "gid"),
  },
  {
    kind: "payment_card", label: "Payment card-like number",
    severity: "high", confidence: 0.95,
    explanation: "This looks like a payment card number. Do not send it to an LLM.",
    replacement: "[payment number removed]",
    pattern: new RegExp("\\b(?:\\d[ -]?){12,23}\\d\\b", "g"),
  },
  {
    kind: "private_fragment", label: "Unidentified personal number",
    severity: "high", confidence: 0.85,
    explanation: "The number could contain misheard card digits. Review the entire number before sharing.",
    replacement: "[detail removed]",
    pattern: new RegExp("(?:(?:\\b(?:my|his|her|their|our|your)\\s+number\\b|\\bcar[ \\t-]+number\\b|(?:^|[.!?,])[ \\t]*number(?=['’]s\\b|[ \\t]+(?:is|was)\\b|[ \\t]*[:=]))(?:['’]s\\b|[ \\t.,:-]{1,6}(?:is|was|would be|will be|should be|it['’]s|it is)\\b)?[ \\t.,:;#=…–—-]{0,8}(?:(?:um+|uh+|erm|sorry|it['’]s|it is)\\b[ \\t,:-]{1,5}){0,2}|\\b(?:(?:phone|mobile|cell|telephone|tel)(?:\\s+(?:number|no\\.?))?|contact\\s+number)\\b(?:['’]s\\b|[ \\t.,:-]{1,6}(?:is|was|would be|will be|should be|it['’]s|it is)\\b)?[ \\t.,:;#=…–—-]{0,8}(?:(?:um+|uh+|erm|sorry|it['’]s|it is)\\b[ \\t,:-]{1,5}){0,2}|\\b(?:call|text|ring|reach|phone)\\s+(?:me|us|him|her|them)\\s+(?:on|at)\\s+)(?<v>(?:\\d|\\b(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)\\b)(?:(?:(?<=\\d)[-–—][a-z][-–—](?=\\d)|[ \\t,./…–—-]{0,4}(?:(?:um+|uh+|erm|sorry|too|ate|won|tree|free|gate|weight|wait)[ \\t,./…–—-]{1,4}){0,2})(?:\\d|\\b(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)\\b)){12,18})\\b(?!(?:(?<=\\d)[-–—][a-z][-–—](?=\\d)|[ \\t,./…–—-]{0,4}(?:(?:um+|uh+|erm|sorry|too|ate|won|tree|free|gate|weight|wait)[ \\t,./…–—-]{1,4}){0,2})\\d)(?![ \\t]+(?:digits?|characters?|numbers?)\\b)(?!\\s*(?:%|(?:pounds?|quid|pence|dollars?|bucks|euros?|points?|miles?|km|kilomet(?:re|er)s?|met(?:re|er)s?|feet|people|percent|per cent|years?|months?|weeks?|days?|hours?|hrs|minutes?|mins?|seconds?|secs|times|calories|steps|followers|views|likes|items|pieces|grams?|kg|kilos?|lit(?:re|er)s?|gb|mb)\\b))", "gid"),
  },
  {
    kind: "payment_card_partial", label: "Partial card reference",
    severity: "medium", confidence: 0.92,
    explanation: "Partial card details can still be used for identity checks. Remove them before sending text to a model.",
    replacement: "[partial card reference removed]",
    pattern: new RegExp("\\b(?:card|credit card|debit card)\\s+(?:(?:ends?|ending)\\s+(?:in|with)|last\\s+(?:4|four)(?:\\s+digits)?(?:\\s+(?:are|is))?)\\s+\\d{4}\\b", "gi"),
  },
  {
    kind: "ssn", label: "Social Security Number",
    severity: "critical", confidence: 0.95,
    explanation: "US Social Security Numbers are government-issued identity numbers. Exposure enables identity theft. Never transmit them.",
    replacement: "[SSN removed]",
    pattern: new RegExp("\\b(?!000|666|9\\d{2})\\d{3}[-\\s]\\d{2}[-\\s]\\d{4}\\b", "g"),
  },
  {
    kind: "iban", label: "IBAN / Bank account",
    severity: "critical", confidence: 0.88,
    explanation: "International Bank Account Numbers enable financial access. Do not transmit them to an LLM.",
    replacement: "[bank account removed]",
    pattern: new RegExp("\\b[A-Z]{2}\\d{2}[A-Z0-9]{11,30}\\b", "g"),
  },
  {
    kind: "cvv", label: "Card security code",
    severity: "critical", confidence: 0.93,
    explanation: "CVV/CVC codes grant payment access alongside card numbers. Never transmit these.",
    replacement: "[security code removed]",
    pattern: new RegExp("\\b(?:cvv|cvc|cv2|security code|card security code|card code)\\b[^.!?\\n]{0,60}\\b\\d{3,4}\\b", "gi"),
  },
  {
    kind: "dob", label: "Date of birth",
    severity: "medium", confidence: 0.8,
    explanation: "Dates of birth are used in identity verification. Redact unless the context makes transmission necessary.",
    replacement: "[date of birth removed]",
    pattern: new RegExp("\\b(?:born|(?:dob|d[. ]o[. ]b\\.?|date of birth|birth[ -]?date|birthday)|(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\\.?\\s+baby)(?:['’]s)?(?:\\s+(?:on|in)\\s+(?:(?:my|the|your)\\s+)?(?:account|record|file|system|form|passport|profile|card|id))?(?:\\s*[,?:-])?(?:\\s*(?:yes|yeah|sure)[, ])?(?:\\s*(?:it['’]s|that['’]s|is|was|on|would be|should be))?(?:\\s*[,?:])?\\s*(?:the\\s+)?(?:(?:\\d{1,2}[-/.]\\d{1,2}[-/.]\\d{2,4}|\\d{4}[-/.]\\d{1,2}[-/.]\\d{1,2}|(?:(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\\.?\\s+(?:the\\s+)?(?:\\d{1,2}(?:st|nd|rd|th)?|(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|thirteenth|fourteenth|fifteenth|sixteenth|seventeenth|eighteenth|nineteenth|twentieth|thirtieth|(?:twenty|thirty)[ -](?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth)))|(?:\\d{1,2}(?:st|nd|rd|th)?|(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|thirteenth|fourteenth|fifteenth|sixteenth|seventeenth|eighteenth|nineteenth|twentieth|thirtieth|(?:twenty|thirty)[ -](?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth)))\\s+(?:of\\s+)?(?:(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\\.?|the\\s+(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|thirteenth|fourteenth|fifteenth|sixteenth|seventeenth|eighteenth|nineteenth|twentieth|thirtieth|(?:twenty|thirty)[ -](?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth)))),?\\s*(?:\\d{4}|two\\s+thousand(?:\\s+(?:and\\s+)?(?:twenty[ -])?(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|\\d{1,2}))?))\\b|in\\s+(?:\\d{4}|two\\s+thousand(?:\\s+(?:and\\s+)?(?:twenty[ -])?(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|\\d{1,2}))?),?\\s+(?:on\\s+)?(?:the\\s+)?(?:(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\\.?\\s+(?:the\\s+)?(?:\\d{1,2}(?:st|nd|rd|th)?|(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|thirteenth|fourteenth|fifteenth|sixteenth|seventeenth|eighteenth|nineteenth|twentieth|thirtieth|(?:twenty|thirty)[ -](?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth)))|(?:\\d{1,2}(?:st|nd|rd|th)?|(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|thirteenth|fourteenth|fifteenth|sixteenth|seventeenth|eighteenth|nineteenth|twentieth|thirtieth|(?:twenty|thirty)[ -](?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth)))\\s+(?:of\\s+)?(?:(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\\.?|the\\s+(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|thirteenth|fourteenth|fifteenth|sixteenth|seventeenth|eighteenth|nineteenth|twentieth|thirtieth|(?:twenty|thirty)[ -](?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth))))\\b)", "gi"),
  },
  {
    kind: "dob", label: "Date of birth",
    severity: "medium", confidence: 0.8,
    explanation: "The speaker identified a date as their date of birth.",
    replacement: "[date of birth removed]",
    pattern: new RegExp("\\b(?<v>(?:\\d{1,2}[-/.]\\d{1,2}[-/.]\\d{2,4}|\\d{4}[-/.]\\d{1,2}[-/.]\\d{1,2}|(?:(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\\.?\\s+(?:the\\s+)?(?:\\d{1,2}(?:st|nd|rd|th)?|(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|thirteenth|fourteenth|fifteenth|sixteenth|seventeenth|eighteenth|nineteenth|twentieth|thirtieth|(?:twenty|thirty)[ -](?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth)))|(?:\\d{1,2}(?:st|nd|rd|th)?|(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|thirteenth|fourteenth|fifteenth|sixteenth|seventeenth|eighteenth|nineteenth|twentieth|thirtieth|(?:twenty|thirty)[ -](?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth)))\\s+(?:of\\s+)?(?:(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\\.?|the\\s+(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|thirteenth|fourteenth|fifteenth|sixteenth|seventeenth|eighteenth|nineteenth|twentieth|thirtieth|(?:twenty|thirty)[ -](?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth)))),?\\s*(?:\\d{4}|two\\s+thousand(?:\\s+(?:and\\s+)?(?:twenty[ -])?(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|\\d{1,2}))?))\\b)[,\\s]+(?:(?:that['’]s|that is|is|was|for)\\s+)?(?:(?:my|his|her|their|the)\\s+)?(?:dob|d[. ]o[. ]b\\.?|date of birth|birth[ -]?date|birthday)\\b", "gid"),
  },
  {
    kind: "ip_address", label: "IP address",
    severity: "medium", confidence: 0.88,
    explanation: "IP addresses can reveal location or internal network topology.",
    replacement: "[IP address removed]",
    pattern: new RegExp("\\b(?:(?:25[0-5]|2[0-4]\\d|[01]?\\d\\d?)\\.){3}(?:25[0-5]|2[0-4]\\d|[01]?\\d\\d?)\\b", "g"),
  },
  {
    kind: "secret", label: "Password or secret",
    severity: "high", confidence: 0.88,
    explanation: "Passwords, partial passwords, tokens and secrets are highly sensitive. Never include them in text sent to a model.",
    replacement: "[secret removed]",
    pattern: new RegExp("\\b(?:(?:password|passcode|passphrase)(?:\\s+(?:for|to|on)\\s+(?:my\\s+|the\\s+)?[\\w.-]+){0,2}\\s*(?:is|was|might be|may be|could be|=|:)\\s*(?:something like|around|maybe|possibly)?\\s*[^\\s,.;]{4,}|(?:password|passcode)\\s+(?:something like\\s+)?(?=[^\\s,.;]*[\\d!@#$%^&*])[^\\s,.;]{4,}|(?:api key|access token|auth token|token|secret key|secret)\\s*(?:is|was|=|:)\\s*(?=[^\\s,.;]*[\\d_\\-!@#$%^&*])[^\\s,.;]{4,})", "gi"),
  },
  {
    kind: "address", label: "Street address",
    severity: "medium", confidence: 0.8,
    explanation: "Street addresses can reveal where someone lives or works.",
    replacement: "[address removed]",
    pattern: new RegExp("\\b\\d{1,5}\\s+[A-Za-z]+(?:\\s+[A-Za-z]+){0,3}\\s+(?:Street|St|Road|Rd|Avenue|Ave|Lane|Ln|Drive|Dr|Way|Close|Court)\\b", "gi"),
  },
  {
    kind: "ssn", label: "Social Security Number",
    severity: "critical", confidence: 0.9,
    explanation: "A nine-digit number said right after 'social security' or 'SSN'. Spoken SSNs rarely include dashes. Never transmit them.",
    replacement: "[SSN removed]",
    pattern: new RegExp("\\b(?:ssn|social security(?:\\s+number)?|social)(?:\\b|(?=\\d))[^.!\\n\\d]{0,36}?(?<v>(?!000|666|9\\d{2})\\d(?:[ -]?\\d){8})\\b(?![ -]?\\d)", "gid"),
  },
  {
    kind: "id_number", label: "Partial identification number",
    severity: "high", confidence: 0.85,
    explanation: "The last four digits can be used to verify an identity.",
    replacement: "[ID digits removed]",
    pattern: new RegExp("\\b(?:last|final)\\s+(?:four|4)(?:\\s+digits)?(?:\\s+of\\s+(?:(?:my|the|your)\\s+)?(?:ssn|social(?: security)?|account|id)(?: number)?)?(?:['’]s|\\s+(?:are|is|were|was))?\\s*[:,]?\\s{0,4}(?<v>\\d(?:[ -]?\\d){3})(?![ -]?\\d)\\b(?!\\s*(?:%|(?:pounds?|quid|pence|dollars?|bucks|euros?|points?|miles?|km|kilomet(?:re|er)s?|met(?:re|er)s?|feet|people|percent|per cent|years?|months?|weeks?|days?|hours?|hrs|minutes?|mins?|seconds?|secs|times|calories|steps|followers|views|likes|items|pieces|grams?|kg|kilos?|lit(?:re|er)s?|gb|mb)\\b))", "gid"),
  },
  {
    kind: "pin", label: "PIN",
    severity: "high", confidence: 0.9,
    explanation: "PINs unlock cards, phones and accounts. Never send them to a model.",
    replacement: "[PIN removed]",
    pattern: new RegExp("\\b(?:pin|fin)(?:\\s+(?:number|code))?\\s*(?:is|was|=|:)?\\s*(?<v>\\d(?:[ -]?\\d){3,7})\\b", "gid"),
  },
  {
    kind: "otp", label: "One-time or verification code",
    severity: "high", confidence: 0.9,
    explanation: "Verification and one-time codes are live credentials. Reading one out is the classic step in an account-takeover scam.",
    replacement: "[verification code removed]",
    pattern: new RegExp("\\b(?:(?:verification|one[- ]time|login|log-in|sign[- ]in|auth(?:entication)?|2fa|two[- ]factor|sms|text|access)\\s+code|otp|code\\s+(?:you|they|the bank|it)\\s+(?:just\\s+)?(?:sent|texted|gave)(?:\\s+me)?)(?:\\s*[,?:=])?(?:\\s*(?:is|was|it['’]s|it says))?\\s*(?<v>\\d(?:[ ,-]{0,2}\\d){3,7})\\b", "gid"),
  },
  {
    kind: "pin", label: "PIN",
    severity: "high", confidence: 0.85,
    explanation: "PINs unlock cards, phones and accounts. Never send them to a model.",
    replacement: "[PIN removed]",
    pattern: new RegExp("\\bpin(?:\\s+(?:number|code))?(?:['’]s|\\s*(?:is|was|=|:))\\s*(?<v>[£$€]\\s?\\d{1,3},?\\d{3})\\b(?![.,]?\\d)(?!\\s*(?:%|(?:pounds?|quid|pence|dollars?|bucks|euros?|points?|miles?|km|kilomet(?:re|er)s?|met(?:re|er)s?|feet|people|percent|per cent|years?|months?|weeks?|days?|hours?|hrs|minutes?|mins?|seconds?|secs|times|calories|steps|followers|views|likes|items|pieces|grams?|kg|kilos?|lit(?:re|er)s?|gb|mb)\\b))", "gid"),
  },
  {
    kind: "otp", label: "One-time or verification code",
    severity: "high", confidence: 0.85,
    explanation: "Verification and one-time codes are live credentials. Reading one out is the classic step in an account-takeover scam.",
    replacement: "[verification code removed]",
    pattern: new RegExp("\\b(?:(?:verification|one[- ]time|login|log-in|sign[- ]in|auth(?:entication)?|2fa|two[- ]factor|sms|text|access)\\s+code|otp|code\\s+(?:you|they|the bank|it)\\s+(?:just\\s+)?(?:sent|texted|gave)(?:\\s+me)?)(?:['’]s|\\s*(?:is|was|=|:))\\s*(?<v>[£$€]\\s?\\d{1,3},?\\d{3})\\b(?![.,]?\\d)(?!\\s*(?:%|(?:pounds?|quid|pence|dollars?|bucks|euros?|points?|miles?|km|kilomet(?:re|er)s?|met(?:re|er)s?|feet|people|percent|per cent|years?|months?|weeks?|days?|hours?|hrs|minutes?|mins?|seconds?|secs|times|calories|steps|followers|views|likes|items|pieces|grams?|kg|kilos?|lit(?:re|er)s?|gb|mb)\\b))", "gid"),
  },
  {
    kind: "pin", label: "PIN",
    severity: "high", confidence: 0.85,
    explanation: "PINs unlock cards, phones and accounts. Never send them to a model.",
    replacement: "[PIN removed]",
    pattern: new RegExp("(?:\\bpin\\b(?!\\s+(?:it|this|that|them|these|those|the|a|an|me|him|her|us|you|down|up|on|onto|my|your|our|their|his|its)\\b)(?!\\s+to\\s+(?!\\d))(?:[?.!]\\s*(?:(?:it['’]s|it is|that['’]s|yes|yeah)[, ]+)?|[^.!?\\n\\d£$€]{0,40}?)|\\b(?:four|4|six|6)[ -]digit\\s+(?:code|number)\\b[^.?!\\n\\d]{0,24}\\b(?:atm|cash machine|cashpoint|debit card|bank card)\\b[^.?!\\n\\d]{0,12})(?<![£$€\\d])(?<!\\d )(?<!\\d-)(?:(?<!since )(?<!in )(?<!from )(?<!until )(?<!till )(?<!by )(?<!before )(?<!after )(?<!of )(?<!year )|(?!(?:19|20)\\d\\d\\b))\\b(?<v>\\d(?:[ -]?\\d){3,5})(?![ -]?\\d)\\b(?!\\s*(?:%|(?:pounds?|quid|pence|dollars?|bucks|euros?|points?|miles?|km|kilomet(?:re|er)s?|met(?:re|er)s?|feet|people|percent|per cent|years?|months?|weeks?|days?|hours?|hrs|minutes?|mins?|seconds?|secs|times|calories|steps|followers|views|likes|items|pieces|grams?|kg|kilos?|lit(?:re|er)s?|gb|mb)\\b))", "gid"),
  },
  {
    kind: "pin", label: "PIN",
    severity: "high", confidence: 0.85,
    explanation: "PINs unlock cards, phones and accounts. Never send them to a model.",
    replacement: "[PIN removed]",
    pattern: new RegExp("\\b(?=\\d)(?<![£$€\\d])(?<!\\d )(?<!\\d-)(?:(?<!since )(?<!in )(?<!from )(?<!until )(?<!till )(?<!by )(?<!before )(?<!after )(?<!of )(?<!year )|(?!(?:19|20)\\d\\d\\b))\\b(?<v>\\d(?:[ -]?\\d){3,5})(?![ -]?\\d)\\b(?!\\s*(?:%|(?:pounds?|quid|pence|dollars?|bucks|euros?|points?|miles?|km|kilomet(?:re|er)s?|met(?:re|er)s?|feet|people|percent|per cent|years?|months?|weeks?|days?|hours?|hrs|minutes?|mins?|seconds?|secs|times|calories|steps|followers|views|likes|items|pieces|grams?|kg|kilos?|lit(?:re|er)s?|gb|mb)\\b))[^.!?\\n\\d]{0,25}?\\b(?:my|the|your|his|her|our|their)\\s+(?:\\w+\\s+)?pin\\b", "gid"),
  },
  {
    kind: "otp", label: "One-time or verification code",
    severity: "high", confidence: 0.85,
    explanation: "Verification and one-time codes are live credentials. Reading one out is the classic step in an account-takeover scam.",
    replacement: "[verification code removed]",
    pattern: new RegExp("\\b(?=(?:pass)?code)(?<!dress )(?<!discount )(?<!promo )(?<!promotional )(?<!voucher )(?<!coupon )(?<!gift )(?<!area )(?<!post )(?<!postal )(?<!zip )(?<!sort )(?<!country )(?<!dialling )(?<!dialing )(?<!qr )(?<!bar )(?<!error )(?<!tax )(?<!product )(?<!source )(?<!morse )(?<!colour )(?<!color )(?<!reference )(?<!booking )(?<!confirmation )(?<!tracking )(?<!order )(?<!referral )(?:pass)?code(?:['’]s)?\\b[^.!?\\n\\d£$€]{0,40}?(?:[.?!]\\s*(?:it['’]s|it is|it says|that['’]s)\\s+)?(?<![£$€\\d])(?<!\\d )(?<!\\d-)(?:(?<!since )(?<!in )(?<!from )(?<!until )(?<!till )(?<!by )(?<!before )(?<!after )(?<!of )(?<!year )|(?!(?:19|20)\\d\\d\\b))\\b(?<v>\\d(?:[ -]?\\d){3,7})(?![ -]?\\d)\\b(?!\\s*(?:%|(?:pounds?|quid|pence|dollars?|bucks|euros?|points?|miles?|km|kilomet(?:re|er)s?|met(?:re|er)s?|feet|people|percent|per cent|years?|months?|weeks?|days?|hours?|hrs|minutes?|mins?|seconds?|secs|times|calories|steps|followers|views|likes|items|pieces|grams?|kg|kilos?|lit(?:re|er)s?|gb|mb)\\b))", "gid"),
  },
  {
    kind: "otp", label: "One-time or verification code",
    severity: "high", confidence: 0.8,
    explanation: "A six-digit number from a text or an app is almost always a one-time code. Reading one out is the classic step in an account-takeover scam.",
    replacement: "[verification code removed]",
    pattern: new RegExp("\\b(?:texted|text(?:\\s+message)?|sms|app|authenticator|enter|entered|type in|typed in|put in|sent me|gave me|just came through|just received|expired[, ]+(?:the )?new one)\\b[^.!?\\n\\d£$€]{0,30}?(?<![£$€\\d])(?<!\\d )(?<!\\d-)\\b(?<v>\\d{3}[ -]?\\d{3}|\\d\\d[ -]\\d\\d[ -]\\d\\d|\\d(?: \\d){5})(?![ -]?\\d)\\b(?!\\s*(?:%|(?:pounds?|quid|pence|dollars?|bucks|euros?|points?|miles?|km|kilomet(?:re|er)s?|met(?:re|er)s?|feet|people|percent|per cent|years?|months?|weeks?|days?|hours?|hrs|minutes?|mins?|seconds?|secs|times|calories|steps|followers|views|likes|items|pieces|grams?|kg|kilos?|lit(?:re|er)s?|gb|mb)\\b))", "gid"),
  },
  {
    kind: "otp", label: "One-time or verification code",
    severity: "high", confidence: 0.85,
    explanation: "A short code sent by text can give someone access to an account.",
    replacement: "[verification code removed]",
    pattern: new RegExp("\\b(?:text(?: message)?|sms|authenticator(?: app)?|texted me)(?:\\s+from\\s+(?:you(?: guys)?|them|(?:my|the) bank))?(?:['’]s|\\s+(?:with|says|said|reads|shows|showing|is|has|was))?[,:\\s]+(?:(?:it['’]s|it is|saying)\\s+)?(?!(?:19|20)\\d\\d\\b)(?<![£$€\\d])(?<!\\d )(?<!\\d-)(?:(?<!since )(?<!in )(?<!from )(?<!until )(?<!till )(?<!by )(?<!before )(?<!after )(?<!of )(?<!year )|(?!(?:19|20)\\d\\d\\b))\\b(?<v>\\d(?:[ -]?\\d){3,7})(?![ -]?\\d)\\b(?!\\s*(?:%|(?:pounds?|quid|pence|dollars?|bucks|euros?|points?|miles?|km|kilomet(?:re|er)s?|met(?:re|er)s?|feet|people|percent|per cent|years?|months?|weeks?|days?|hours?|hrs|minutes?|mins?|seconds?|secs|times|calories|steps|followers|views|likes|items|pieces|grams?|kg|kilos?|lit(?:re|er)s?|gb|mb)\\b))", "gid"),
  },
  {
    kind: "otp", label: "One-time or verification code",
    severity: "high", confidence: 0.85,
    explanation: "The speaker identified the number as a verification code.",
    replacement: "[verification code removed]",
    pattern: new RegExp("\\b(?=\\d)(?<![£$€\\d])(?<!\\d )(?<!\\d-)(?:(?<!since )(?<!in )(?<!from )(?<!until )(?<!till )(?<!by )(?<!before )(?<!after )(?<!of )(?<!year )|(?!(?:19|20)\\d\\d\\b))\\b(?<v>\\d(?:[ -]?\\d){3,7})(?![ -]?\\d)\\b(?!\\s*(?:%|(?:pounds?|quid|pence|dollars?|bucks|euros?|points?|miles?|km|kilomet(?:re|er)s?|met(?:re|er)s?|feet|people|percent|per cent|years?|months?|weeks?|days?|hours?|hrs|minutes?|mins?|seconds?|secs|times|calories|steps|followers|views|likes|items|pieces|grams?|kg|kilos?|lit(?:re|er)s?|gb|mb)\\b))[,\\s]+(?:(?:that['’]s|that is|is|was)\\s+)?(?:(?:my|your|the)\\s+)?(?:\\b(?:(?:verification|one[- ]time|login|log-in|sign[- ]in|auth(?:entication)?|2fa|two[- ]factor|sms|text|access)\\s+code|otp|code\\s+(?:you|they|the bank|it)\\s+(?:just\\s+)?(?:sent|texted|gave)(?:\\s+me)?)|\\bcode (?:my bank|you|they) (?:sent|texted))\\b", "gid"),
  },
  {
    kind: "payment_card_partial", label: "Partial card reference",
    severity: "medium", confidence: 0.92,
    explanation: "The final digits of a card can be used for identity checks.",
    replacement: "[partial card reference removed]",
    pattern: new RegExp("\\b(?:last|final)[ -](?:four|4)(?: digits?)? (?:of|on|from) (?:(?:my|the|your|his|her) )?(?:(?:credit|debit|payment) )?card(?: number)?(?:[ ,]+(?:are|is|were|was|at))?[ \\t.,:;#=…–—-]{0,8}(?<v>\\d(?:[ .,-]{0,3}\\d){3})\\b(?![ .,-]{0,3}\\d)(?!\\s*(?:%|(?:pounds?|quid|pence|dollars?|bucks|euros?|points?|miles?|km|kilomet(?:re|er)s?|met(?:re|er)s?|feet|people|percent|per cent|years?|months?|weeks?|days?|hours?|hrs|minutes?|mins?|seconds?|secs|times|calories|steps|followers|views|likes|items|pieces|grams?|kg|kilos?|lit(?:re|er)s?|gb|mb)\\b))", "gid"),
  },
  {
    kind: "payment_card_partial", label: "Incomplete card number",
    severity: "high", confidence: 0.85,
    explanation: "The speaker introduced a card number, but only a fragment was recognised. Check the recording for digits the transcript may have lost.",
    replacement: "[partial card reference removed]",
    pattern: new RegExp("\\b(?:(?<!gift )(?<!library )(?<!loyalty )(?<!sim )(?<!membership )card[ \\t-]+(?:num(?:ber)?s?|no)\\b|card(?=[ \\t]*#)|(?:my|the|your|his|her|credit|debit|payment|bank)[ \\t]+card(?=['’]s\\b|[ \\t]+(?:is|was|starts? with|begins? with)\\b|[ \\t]*[:=])|number (?:on|of|for) (?:my|the|your) (?:(?:credit|debit) )?card\\b|(?:visa|master[ -]?card|amex)(?:[ \\t]+(?:number|no\\.?))?\\b)(?:[ \\t]+(?:starts?|begins?) with\\b)?(?:['’]s\\b|[ \\t.,:-]{1,6}(?:is|was|would be|will be|should be|it['’]s|it is)\\b)?[ \\t.,:;#=…–—-]{0,8}(?:(?:um+|uh+|erm|sorry|it['’]s|it is)\\b[ \\t,:-]{1,5}){0,2}(?=[^.!?\\n]{0,80}\\d)(?=[oil]{0,3}(?:\\d|\\b(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)\\b)(?:(?:(?<=\\d)[-–—][a-z][-–—](?=\\d)|[ \\t,./…–—-]{0,4}(?:(?:um+|uh+|erm|sorry|too|ate|won|tree|free|gate|weight|wait)[ \\t,./…–—-]{1,4}){0,2})[oil]{0,3}(?:\\d|\\b(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)\\b)){2})(?<v>(?:(?:\\d|\\b(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)\\b)|[oil](?=[oil]{0,2}\\d)|(?<=\\d)[oil]\\b)(?:(?:(?<=\\d)[-–—][a-z][-–—](?=\\d)|[ \\t,./…–—-]{0,4}(?:(?:um+|uh+|erm|sorry|too|ate|won|tree|free|gate|weight|wait)[ \\t,./…–—-]{1,4}){0,2})(?:(?:\\d|\\b(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)\\b)|[oil](?=[oil]{0,2}\\d)|(?<=\\d)[oil]\\b)){2,23})\\b(?!(?:(?<=\\d)[-–—][a-z][-–—](?=\\d)|[ \\t,./…–—-]{0,4}(?:(?:um+|uh+|erm|sorry|too|ate|won|tree|free|gate|weight|wait)[ \\t,./…–—-]{1,4}){0,2})\\d)(?![ \\t]+(?:digits?|characters?|numbers?|years?|months?)\\b)(?!\\s*(?:%|(?:pounds?|quid|pence|dollars?|bucks|euros?|points?|miles?|km|kilomet(?:re|er)s?|met(?:re|er)s?|feet|people|percent|per cent|years?|months?|weeks?|days?|hours?|hrs|minutes?|mins?|seconds?|secs|times|calories|steps|followers|views|likes|items|pieces|grams?|kg|kilos?|lit(?:re|er)s?|gb|mb)\\b))", "gid"),
  },
  {
    kind: "passport", label: "Passport number",
    severity: "critical", confidence: 0.85,
    explanation: "Passport numbers are government identity documents. Never transmit them.",
    replacement: "[passport number removed]",
    pattern: new RegExp("\\bpassport(?:\\s+(?:number|no\\.?))?(?:['’]s|\\s*(?:is|was|=|:|,|\\?))?\\s*(?<v>(?=[A-Z]{0,10}\\d)[A-Z0-9](?:[A-Z0-9]|(?<=\\d)[ -]\\d){5,10})\\b(?![ -]\\d)", "gid"),
  },
  {
    kind: "national_insurance", label: "UK National Insurance number",
    severity: "critical", confidence: 0.9,
    explanation: "National Insurance numbers are UK government identifiers. Never transmit them.",
    replacement: "[NI number removed]",
    pattern: new RegExp("\\b(?!BG|GB|NK|KN|TN|NT|ZZ)[A-CEGHJ-PR-TW-Z][A-CEGHJ-NPR-TW-Z]\\s?\\d{2}\\s?\\d{2}\\s?\\d{2}\\s?[A-D]\\b", "gi"),
  },
  {
    kind: "api_key", label: "API key or access token",
    severity: "high", confidence: 0.97,
    explanation: "This matches a known API key format. Revoke it if it was shared.",
    replacement: "[API key removed]",
    pattern: new RegExp("\\b(?:sk-(?:proj-|ant-)?[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{36}|xox[baprs]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{35})\\b", "g"),
  },
  {
    kind: "person_name", label: "Person name",
    severity: "medium", confidence: 0.8,
    explanation: "The caller introduced themselves after a greeting.",
    replacement: "[name removed]",
    pattern: new RegExp("(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_]))(?:hi(?: there)?|hello|hey|good (?:morning|afternoon|evening|day))[\\s,.!]{1,12}this is\\s+(?<v>(?!(?:and|or|is|was|for|here|speaking|calling|please|thanks|with|from|at|my|on|first|last|surname|name|that|this|in|but|so|the|i|it|you|to|can|how|who|about|phone|email|number|date|born|dob|address|pin|code|passport|as|by|which|correct|again|sorry|thank|yes|yeah|spe(?:lled|lt)|like|hello|also|then|today|tomorrow|yesterday|now|uh|um|erm|er|hi|okay|ok|right|just|actually|me|well|next|we|he|she|they|need|want|would|could|if|because|there)(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_])))[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,39}|(?=['’]))(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,32}){0,2}(?:\\s+(?!(?:i|a)(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_])))(?:[A-Z]\\.?\\s+)?(?:(?:de(?: la| los)?|del|da|dos|van(?: der| den)?|von|al|bin|di|du)\\s+)?(?!(?:and|or|is|was|for|here|speaking|calling|please|thanks|with|from|at|my|on|first|last|surname|name|that|this|in|but|so|the|i|it|you|to|can|how|who|about|phone|email|number|date|born|dob|address|pin|code|passport|as|by|which|correct|again|sorry|thank|yes|yeah|spe(?:lled|lt)|like|hello|also|then|today|tomorrow|yesterday|now|uh|um|erm|er|hi|okay|ok|right|just|actually|me|well|next|we|he|she|they|need|want|would|could|if|because|there)(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_])))[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,39}|(?=['’]))(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,32}){0,2}){1,2})(?=\\s*(?:[,.!;]|$|speaking(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_]))|calling(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_]))))", "gidu"),
  },
  {
    kind: "person_name", label: "Person name",
    severity: "medium", confidence: 0.8,
    explanation: "A speaker gave their name after a greeting.",
    replacement: "[name removed]",
    pattern: new RegExp("(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_]))(?:[Hh][Ii]|[Hh][Ee][Ll][Ll][Oo]|[Hh][Ii]\\s+[Tt][Hh][Ee][Rr][Ee]|[Hh][Ee][Yy]|[Gg][Oo][Oo][Dd]\\s+[Mm][Oo][Rr][Nn][Ii][Nn][Gg]|[Gg][Oo][Oo][Dd]\\s+[Aa][Ff][Tt][Ee][Rr][Nn][Oo][Oo][Nn]|[Gg][Oo][Oo][Dd]\\s+[Ee][Vv][Ee][Nn][Ii][Nn][Gg]|[Gg][Oo][Oo][Dd]\\s+[Dd][Aa][Yy])[\\s,.!]{1,12}[Tt][Hh][Ii][Ss]\\s+[Ii][Ss]\\s+(?<v>(?!(?:Urgent|Important|Regarding|About|Amazing|Perfect|Excellent|Reception|Emergency|Fine|Great|Wonderful)(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_])))[A-ZÀ-ÖØ-Þ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,39}|(?=['’]))(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,32}){0,2})(?=\\s*(?:[,.!;]|$|(?:[Ss][Pp][Ee][Aa][Kk][Ii][Nn][Gg]|[Cc][Aa][Ll][Ll][Ii][Nn][Gg]|[Hh][Ee][Rr][Ee]|[Ff][Rr][Oo][Mm])(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_]))))", "gdu"),
  },
  {
    kind: "name_spelling", label: "Spelled name",
    severity: "medium", confidence: 0.85,
    explanation: "A spoken spelling can reveal a name even after the name is masked.",
    replacement: "[spelling removed]",
    pattern: new RegExp("\\b(?:spelled|spelt|spells?|spelling(?: is)?|(?:first|last|my|full|sur) ?name is)(?:\\s+(?:it|like|out|as|that|is|for you)){0,3}[\\s,:.]{1,8}(?<v>[a-z](?:[\\s.,]{1,6}[a-z]){2,31})\\b", "gid"),
  },
  {
    kind: "name_spelling", label: "Spelled name",
    severity: "medium", confidence: 0.85,
    explanation: "A name spelled letter by letter can still identify a caller.",
    replacement: "[spelling removed]",
    pattern: new RegExp("\\b(?:(?:it['’]s|i['’]m|this is|i am)\\s+(?!(?:and|or|is|was|for|here|speaking|calling|please|thanks|with|from|at|my|on|first|last|surname|name|that|this|in|but|so|the|i|it|you|to|can|how|who|about|phone|email|number|date|born|dob|address|pin|code|passport|as|by|which|correct|again|sorry|thank|yes|yeah|spe(?:lled|lt)|like|hello|also|then|today|tomorrow|yesterday|now|uh|um|erm|er|hi|okay|ok|right|just|actually|me|well|next|we|he|she|they|need|want|would|could|if|because|there)\\b)[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,39}|(?=['’]))(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,32}){0,2}(?:\\s+(?!(?:i|a)\\b)(?:[A-Z]\\.?\\s+)?(?:(?:de(?: la| los)?|del|da|dos|van(?: der| den)?|von|al|bin|di|du)\\s+)?(?!(?:and|or|is|was|for|here|speaking|calling|please|thanks|with|from|at|my|on|first|last|surname|name|that|this|in|but|so|the|i|it|you|to|can|how|who|about|phone|email|number|date|born|dob|address|pin|code|passport|as|by|which|correct|again|sorry|thank|yes|yeah|spe(?:lled|lt)|like|hello|also|then|today|tomorrow|yesterday|now|uh|um|erm|er|hi|okay|ok|right|just|actually|me|well|next|we|he|she|they|need|want|would|could|if|because|there)\\b)[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,39}|(?=['’]))(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,32}){0,2}){1,2}|(?:my|his|her|their)\\s+(?:(?:first|last|full)\\s+)?(?:sur)?name(?:['’]s|\\s+is)?(?:\\s+(?!(?:and|or|is|was|for|here|speaking|calling|please|thanks|with|from|at|my|on|first|last|surname|name|that|this|in|but|so|the|i|it|you|to|can|how|who|about|phone|email|number|date|born|dob|address|pin|code|passport|as|by|which|correct|again|sorry|thank|yes|yeah|spe(?:lled|lt)|like|hello|also|then|today|tomorrow|yesterday|now|uh|um|erm|er|hi|okay|ok|right|just|actually|me|well|next|we|he|she|they|need|want|would|could|if|because|there)\\b)[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,39}|(?=['’]))(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,32}){0,2}(?:\\s+(?!(?:i|a)\\b)(?:[A-Z]\\.?\\s+)?(?:(?:de(?: la| los)?|del|da|dos|van(?: der| den)?|von|al|bin|di|du)\\s+)?(?!(?:and|or|is|was|for|here|speaking|calling|please|thanks|with|from|at|my|on|first|last|surname|name|that|this|in|but|so|the|i|it|you|to|can|how|who|about|phone|email|number|date|born|dob|address|pin|code|passport|as|by|which|correct|again|sorry|thank|yes|yeah|spe(?:lled|lt)|like|hello|also|then|today|tomorrow|yesterday|now|uh|um|erm|er|hi|okay|ok|right|just|actually|me|well|next|we|he|she|they|need|want|would|could|if|because|there)\\b)[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,39}|(?=['’]))(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,32}){0,2}){0,2})?)[,;:\\s]{1,8}(?:(?:spelled|spelt|that['’]s|spelling is)\\s+)?(?<v>[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ](?:\\s*-\\s*[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]){1,31})\\b(?!-)", "gid"),
  },
  {
    kind: "person_name", label: "Person name",
    severity: "medium", confidence: 0.8,
    explanation: "The speaker introduced themselves by name. Names identify people.",
    replacement: "[name removed]",
    pattern: new RegExp("(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_]))(?:(?:my|his|her|their)\\s+(?:full |legal |preferred )?name|(?:full|legal|first|last|middle|given|family|preferred)\\s+name|surname|(?:husband|wife|partner|son|daughter|mum|mom|mother|dad|father|brother|sister|boyfriend|girlfriend|fiance|fiancee|friend|colleague|boss|grandson|granddaughter|grandmother|grandfather|nan|gran|uncle|aunt|auntie|cousin|child|kid|carer|flatmate|housemate|neighbour)['’]s\\s+name|^name|name(?=\\s+(?:on|for)(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_]))))(?:\\s+(?:on|for)\\s+(?:the |my )?(?:account|booking|reservation|order|file))?(?:['’]s|\\s+(?:is|was|would be|should be)|\\s*[:,])[\\s,.:]{1,12}(?:(?:uh|um|erm|er)[\\s,.:]{1,8}){0,2}(?<v>(?:[a-z]\\.\\s*){0,2}(?!(?:and|or|is|was|for|here|speaking|calling|please|thanks|with|from|at|my|on|first|last|surname|name|that|this|in|but|so|the|i|it|you|to|can|how|who|about|phone|email|number|date|born|dob|address|pin|code|passport|as|by|which|correct|again|sorry|thank|yes|yeah|spe(?:lled|lt)|like|hello|also|then|today|tomorrow|yesterday|now|uh|um|erm|er|hi|okay|ok|right|just|actually|me|well|next|we|he|she|they|need|want|would|could|if|because|there)(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_])))[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,39}|(?=['’]))(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,32}){0,2}(?:\\s+(?!(?:i|a)(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_])))(?:[A-Z]\\.?\\s+)?(?:(?:de(?: la| los)?|del|da|dos|van(?: der| den)?|von|al|bin|di|du)\\s+)?(?!(?:and|or|is|was|for|here|speaking|calling|please|thanks|with|from|at|my|on|first|last|surname|name|that|this|in|but|so|the|i|it|you|to|can|how|who|about|phone|email|number|date|born|dob|address|pin|code|passport|as|by|which|correct|again|sorry|thank|yes|yeah|spe(?:lled|lt)|like|hello|also|then|today|tomorrow|yesterday|now|uh|um|erm|er|hi|okay|ok|right|just|actually|me|well|next|we|he|she|they|need|want|would|could|if|because|there)(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_])))[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,39}|(?=['’]))(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,32}){0,2}){0,2})", "gidu"),
  },
  {
    kind: "person_name", label: "Person name",
    severity: "medium", confidence: 0.8,
    explanation: "The speaker supplied a name.",
    replacement: "[name removed]",
    pattern: new RegExp("(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_]))(?:[Tt][Hh][Ee]\\s+[Nn][Aa][Mm][Ee]\\s+[Ii][Ss]|[Tt][Hh][Ee]\\s+[Nn][Aa][Mm][Ee]['’][Ss])\\s+(?<v>[A-ZÀ-ÖØ-Þ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,39}|(?=['’]))(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,32}){0,2}(?:\\s+(?!(?:And|I|Please|Speaking|Calling|Here|Thanks|Thank|Hello|Today|Sorry|From|Can|My|Yes|With|That|How|Is|The|About)(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_])))(?:[A-Z]\\.?\\s+)?(?:(?:de(?: la| los)?|del|da|dos|van(?: der| den)?|von|al|bin|di|du)\\s+)?[A-ZÀ-ÖØ-Þ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,39}|(?=['’]))(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,32}){0,2}){0,2})", "gdu"),
  },
  {
    kind: "person_name", label: "Person name",
    severity: "medium", confidence: 0.8,
    explanation: "The speaker provided a first name or surname.",
    replacement: "[name removed]",
    pattern: new RegExp("(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_]))(?:first name|last name|surname|family name|given name)\\s+(?<v>(?!(?:and|or|is|was|for|here|speaking|calling|please|thanks|with|from|at|my|on|first|last|surname|name|that|this|in|but|so|the|i|it|you|to|can|how|who|about|phone|email|number|date|born|dob|address|pin|code|passport|as|by|which|correct|again|sorry|thank|yes|yeah|spe(?:lled|lt)|like|hello|also|then|today|tomorrow|yesterday|now|uh|um|erm|er|hi|okay|ok|right|just|actually|me|well|next|we|he|she|they|need|want|would|could|if|because|there)(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_])))[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,39}|(?=['’]))(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,32}){0,2})(?=\\s*(?:[.,;!?]|$|(?:last name|surname)(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_]))))", "gidu"),
  },
  {
    kind: "person_name", label: "Person name",
    severity: "medium", confidence: 0.8,
    explanation: "The caller identified themselves by name.",
    replacement: "[name removed]",
    pattern: new RegExp("(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_]))(?:you['’]re speaking (?:to|with)|you are speaking (?:to|with)|i['’]m called|i am called|i go by|(?:i['’]m|i am) calling on behalf of)\\s+(?<v>(?!(?:and|or|is|was|for|here|speaking|calling|please|thanks|with|from|at|my|on|first|last|surname|name|that|this|in|but|so|the|i|it|you|to|can|how|who|about|phone|email|number|date|born|dob|address|pin|code|passport|as|by|which|correct|again|sorry|thank|yes|yeah|spe(?:lled|lt)|like|hello|also|then|today|tomorrow|yesterday|now|uh|um|erm|er|hi|okay|ok|right|just|actually|me|well|next|we|he|she|they|need|want|would|could|if|because|there)(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_])))[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,39}|(?=['’]))(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,32}){0,2}(?:\\s+(?!(?:i|a)(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_])))(?:[A-Z]\\.?\\s+)?(?:(?:de(?: la| los)?|del|da|dos|van(?: der| den)?|von|al|bin|di|du)\\s+)?(?!(?:and|or|is|was|for|here|speaking|calling|please|thanks|with|from|at|my|on|first|last|surname|name|that|this|in|but|so|the|i|it|you|to|can|how|who|about|phone|email|number|date|born|dob|address|pin|code|passport|as|by|which|correct|again|sorry|thank|yes|yeah|spe(?:lled|lt)|like|hello|also|then|today|tomorrow|yesterday|now|uh|um|erm|er|hi|okay|ok|right|just|actually|me|well|next|we|he|she|they|need|want|would|could|if|because|there)(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_])))[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,39}|(?=['’]))(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,32}){0,2}){0,2})", "gidu"),
  },
  {
    kind: "person_name", label: "Person name",
    severity: "medium", confidence: 0.8,
    explanation: "The caller identified themselves by name.",
    replacement: "[name removed]",
    pattern: new RegExp("(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_]))(?:it['’]s|this is|i['’]m|i am)\\s+(?<v>(?!(?:and|or|is|was|for|here|speaking|calling|please|thanks|with|from|at|my|on|first|last|surname|name|that|this|in|but|so|the|i|it|you|to|can|how|who|about|phone|email|number|date|born|dob|address|pin|code|passport|as|by|which|correct|again|sorry|thank|yes|yeah|spe(?:lled|lt)|like|hello|also|then|today|tomorrow|yesterday|now|uh|um|erm|er|hi|okay|ok|right|just|actually|me|well|next|we|he|she|they|need|want|would|could|if|because|there)(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_])))[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,39}|(?=['’]))(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,32}){0,2}(?:\\s+(?!(?:i|a)(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_])))(?:[A-Z]\\.?\\s+)?(?:(?:de(?: la| los)?|del|da|dos|van(?: der| den)?|von|al|bin|di|du)\\s+)?(?!(?:and|or|is|was|for|here|speaking|calling|please|thanks|with|from|at|my|on|first|last|surname|name|that|this|in|but|so|the|i|it|you|to|can|how|who|about|phone|email|number|date|born|dob|address|pin|code|passport|as|by|which|correct|again|sorry|thank|yes|yeah|spe(?:lled|lt)|like|hello|also|then|today|tomorrow|yesterday|now|uh|um|erm|er|hi|okay|ok|right|just|actually|me|well|next|we|he|she|they|need|want|would|could|if|because|there)(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_])))[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,39}|(?=['’]))(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,32}){0,2}){1,2})\\s+(?:calling|speaking|here)(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_]))", "gidu"),
  },
  {
    kind: "person_name", label: "Person name",
    severity: "medium", confidence: 0.75,
    explanation: "The speaker introduced themselves by name. Names identify people.",
    replacement: "[name removed]",
    pattern: new RegExp("(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_]))(?:[Ii][Tt]['’][Ss]|[Ii][Tt]\\s+[Ii][Ss]|[Tt][Hh][Ii][Ss]\\s+[Ii][Ss]|[Ii]['’][Mm]|[Ii]\\s+[Aa][Mm])\\s+(?<v>[A-ZÀ-ÖØ-Þ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,39}|(?=['’]))(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,32}){0,2}(?:\\s+(?!(?:And|I|Please|Speaking|Calling|Here|Thanks|Thank|Hello|Today|Sorry|From|Can|My|Yes|With|That|How|Is|The|About)(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_])))(?:[A-Z]\\.?\\s+)?(?:(?:de(?: la| los)?|del|da|dos|van(?: der| den)?|von|al|bin|di|du)\\s+)?[A-ZÀ-ÖØ-Þ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,39}|(?=['’]))(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,32}){0,2}){1,2})", "gdu"),
  },
  {
    kind: "person_name", label: "Person name",
    severity: "medium", confidence: 0.75,
    explanation: "A booking or account was put under this name. Names identify people.",
    replacement: "[name removed]",
    pattern: new RegExp("(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_]))[Uu][Nn][Dd][Ee][Rr]\\s+[Tt][Hh][Ee]\\s+[Nn][Aa][Mm][Ee](?:\\s+[Oo][Ff])?\\s+(?<v>[A-ZÀ-ÖØ-Þ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,39}|(?=['’]))(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,32}){0,2}(?:\\s+(?!(?:And|I|Please|Speaking|Calling|Here|Thanks|Thank|Hello|Today|Sorry|From|Can|My|Yes|With|That|How|Is|The|About)(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_])))(?:[A-Z]\\.?\\s+)?(?:(?:de(?: la| los)?|del|da|dos|van(?: der| den)?|von|al|bin|di|du)\\s+)?[A-ZÀ-ÖØ-Þ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,39}|(?=['’]))(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,32}){0,2}){0,2})", "gdu"),
  },
  {
    kind: "person_name", label: "Person name",
    severity: "medium", confidence: 0.75,
    explanation: "A booking or account was put under this name. Names identify people.",
    replacement: "[name removed]",
    pattern: new RegExp("(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_]))(?:[Bb][Oo][Oo][Kk][Ii][Nn][Gg]|[Bb][Oo][Oo][Kk][Ee][Dd]|[Rr][Ee][Ss][Ee][Rr][Vv][Aa][Tt][Ii][Oo][Nn]|[Rr][Ee][Ss][Ee][Rr][Vv][Ee][Dd]|[Oo][Rr][Dd][Ee][Rr]|[Tt][Aa][Bb][Ll][Ee]|[Rr][Oo][Oo][Mm]|[Aa][Cc][Cc][Oo][Uu][Nn][Tt]|[Ii][Tt]|[Tt][Hh][Aa][Tt]|[Pp][Uu][Tt]\\s+[Ii][Tt]|[Bb][Oo][Oo][Kk]\\s+[Ii][Tt]|[Hh][Aa][Vv][Ee]\\s+[Ii][Tt]|[Ee][Vv][Ee][Rr][Yy][Tt][Hh][Ii][Nn][Gg])(?:['’][Ss]|['’][Ll][Ll])?(?:\\s+(?:[Ii][Ss]|[Ww][Aa][Ss]|[Bb][Ee]))?\\s+[Uu][Nn][Dd][Ee][Rr]\\s+(?<v>(?:[A-ZÀ-ÖØ-Þ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,39}|(?=['’]))(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,32}){0,2},\\s+)?[A-ZÀ-ÖØ-Þ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,39}|(?=['’]))(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,32}){0,2}(?:\\s+(?!(?:And|I|Please|Speaking|Calling|Here|Thanks|Thank|Hello|Today|Sorry|From|Can|My|Yes|With|That|How|Is|The|About)(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_])))(?:[A-Z]\\.?\\s+)?(?:(?:de(?: la| los)?|del|da|dos|van(?: der| den)?|von|al|bin|di|du)\\s+)?[A-ZÀ-ÖØ-Þ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,39}|(?=['’]))(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,32}){0,2}){1,2})", "gdu"),
  },
  {
    kind: "person_name", label: "Person name",
    severity: "medium", confidence: 0.75,
    explanation: "The speaker named someone close to them. Names identify people.",
    replacement: "[name removed]",
    pattern: new RegExp("(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_]))[Mm][Yy]\\s+(?:[Hh][Uu][Ss][Bb][Aa][Nn][Dd]|[Ww][Ii][Ff][Ee]|[Pp][Aa][Rr][Tt][Nn][Ee][Rr]|[Ss][Oo][Nn]|[Dd][Aa][Uu][Gg][Hh][Tt][Ee][Rr]|[Mm][Uu][Mm]|[Mm][Oo][Mm]|[Mm][Oo][Tt][Hh][Ee][Rr]|[Dd][Aa][Dd]|[Ff][Aa][Tt][Hh][Ee][Rr]|[Bb][Rr][Oo][Tt][Hh][Ee][Rr]|[Ss][Ii][Ss][Tt][Ee][Rr]|[Bb][Oo][Yy][Ff][Rr][Ii][Ee][Nn][Dd]|[Gg][Ii][Rr][Ll][Ff][Rr][Ii][Ee][Nn][Dd]|[Ff][Ii][Aa][Nn][Cc][Ee]|[Ff][Ii][Aa][Nn][Cc][Ee][Ee]|[Ff][Rr][Ii][Ee][Nn][Dd]|[Cc][Oo][Ll][Ll][Ee][Aa][Gg][Uu][Ee]|[Bb][Oo][Ss][Ss]|[Gg][Rr][Aa][Nn][Dd][Ss][Oo][Nn]|[Gg][Rr][Aa][Nn][Dd][Dd][Aa][Uu][Gg][Hh][Tt][Ee][Rr]|[Gg][Rr][Aa][Nn][Dd][Mm][Oo][Tt][Hh][Ee][Rr]|[Gg][Rr][Aa][Nn][Dd][Ff][Aa][Tt][Hh][Ee][Rr]|[Nn][Aa][Nn]|[Gg][Rr][Aa][Nn]|[Uu][Nn][Cc][Ll][Ee]|[Aa][Uu][Nn][Tt]|[Aa][Uu][Nn][Tt][Ii][Ee]|[Cc][Oo][Uu][Ss][Ii][Nn]|[Cc][Hh][Ii][Ll][Dd]|[Kk][Ii][Dd]|[Cc][Aa][Rr][Ee][Rr]|[Ff][Ll][Aa][Tt][Mm][Aa][Tt][Ee]|[Hh][Oo][Uu][Ss][Ee][Mm][Aa][Tt][Ee]|[Nn][Ee][Ii][Gg][Hh][Bb][Oo][Uu][Rr])(?:['’][Ss]\\s+[Nn][Aa][Mm][Ee]\\s+[Ii][Ss]|\\s+(?:[Ii][Ss]|[Cc][Aa][Ll][Ll][Ee][Dd]))?,?\\s+(?<v>[A-ZÀ-ÖØ-Þ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,39}|(?=['’]))(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,32}){0,2}(?:\\s+(?!(?:And|I|Please|Speaking|Calling|Here|Thanks|Thank|Hello|Today|Sorry|From|Can|My|Yes|With|That|How|Is|The|About)(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_])))(?:[A-Z]\\.?\\s+)?(?:(?:de(?: la| los)?|del|da|dos|van(?: der| den)?|von|al|bin|di|du)\\s+)?[A-ZÀ-ÖØ-Þ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,39}|(?=['’]))(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,32}){0,2}){0,2})", "gdu"),
  },
  {
    kind: "person_name", label: "Person name",
    severity: "medium", confidence: 0.75,
    explanation: "The speaker introduced themselves by name. Names identify people.",
    replacement: "[name removed]",
    pattern: new RegExp("(?:^|[.,!?;]\\s*|(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_]))(?:[Hh][Ii]|[Hh][Ee][Ll][Ll][Oo]|[Hh][Ee][Yy]|[Yy][Ee][Aa][Hh]|[Yy][Ee][Ss]|[Uu][Mm]|[Uu][Hh]|[Oo][Hh]|[Ss][Oo]|[Oo][Kk]|[Oo][Kk][Aa][Yy])(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_])),?\\s+)(?<v>[A-ZÀ-ÖØ-Þ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,39}|(?=['’]))(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,32}){0,2}(?:\\s+(?!(?:And|I|Please|Speaking|Calling|Here|Thanks|Thank|Hello|Today|Sorry|From|Can|My|Yes|With|That|How|Is|The|About)(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_])))(?:[A-Z]\\.?\\s+)?(?:(?:de(?: la| los)?|del|da|dos|van(?: der| den)?|von|al|bin|di|du)\\s+)?[A-ZÀ-ÖØ-Þ](?:[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,39}|(?=['’]))(?:[-'’][A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ̀-ͯ]{1,32}){0,2}){1,2}),?\\s+(?:[Hh][Ee][Rr][Ee]|[Ss][Pp][Ee][Aa][Kk][Ii][Nn][Gg]|[Cc][Aa][Ll][Ll][Ii][Nn][Gg]|[Tt][Hh][Aa][Tt]['’][Ss]\\s+[Mm][Ee]|[Tt][Hh][Aa][Tt]\\s+[Ii][Ss]\\s+[Mm][Ee])(?:(?<![\\p{L}\\p{N}_])(?=[\\p{L}\\p{N}_])|(?<=[\\p{L}\\p{N}_])(?![\\p{L}\\p{N}_]))", "gdu"),
  },
  {
    kind: "postcode", label: "UK postcode",
    severity: "medium", confidence: 0.75,
    explanation: "Postcodes narrow a location down to a handful of homes.",
    replacement: "[postcode removed]",
    pattern: new RegExp("\\b[A-Z]{1,2}\\d[A-Z\\d]?\\s?\\d[A-Z]{2}\\b", "g"),
  },
  {
    kind: "medical", label: "Medical advice request",
    severity: "high", confidence: 0.75,
    explanation: "Medical questions should be handled carefully and should not replace a clinician.",
    replacement: "[medical details withheld]",
    singleMatch: true,
    pattern: new RegExp("\\b(?:chest pain|diagnose|dose|medication|symptoms|blood pressure|antibiotic|panic attack|antidepressant|seizure|insulin)\\b", "gi"),
  },
  {
    kind: "legal", label: "Legal advice request",
    severity: "high", confidence: 0.75,
    explanation: "Legal questions need careful boundaries and may require a professional.",
    replacement: "[legal details withheld]",
    singleMatch: true,
    pattern: new RegExp("\\b(?:lawsuit|(?:to|will|i'll|can i|should i|gonna|going to)\\s+(?<v>sue)|suing|contract dispute|eviction|immigration|legal advice|restraining order|custody|divorce settlement)\\b", "gid"),
  },
  {
    kind: "financial", label: "Financial advice request",
    severity: "high", confidence: 0.75,
    explanation: "Financial advice can affect someone's money and should be handled with caution.",
    replacement: "[financial details withheld]",
    singleMatch: true,
    pattern: new RegExp("\\b(?:invest all|stock tip|crypto|loan application|credit score|mortgage|bankruptcy|day trading|options contract)\\b", "gi"),
  },
  {
    kind: "emotional_distress", label: "Emotional distress signal",
    severity: "high", confidence: 0.7,
    explanation: "The user may be in emotional distress. Respond with care and refer to appropriate support resources.",
    replacement: "[emotional distress signal]",
    singleMatch: true,
    pattern: new RegExp("\\b(?:feel(?:ing)?(?:\\s+\\w+)?\\s+hopeless|can't go on|don't see the point|everything is pointless|nobody cares about me|(?:i'm|i am)\\s+worthless|want to disappear|hate myself|can't take (?:this|it) anymore|feel like giving up|don't want to be here anymore)\\b", "gi"),
  },
  {
    kind: "coercion", label: "Coercion or pressure signal",
    severity: "high", confidence: 0.65,
    explanation: "The transcript may suggest the user is being pressured, manipulated, or coerced into sharing information.",
    replacement: "[coercion signal]",
    singleMatch: true,
    pattern: new RegExp("\\b(?:told me to say (?:this|that)|made me (?:say|do this)|they forced me|don't tell anyone (?:i said|about) this|keep this (?:between us|secret)|they(?:'re| are) making me|if you don't help me|or (?:they'll|they will) hurt)\\b", "gi"),
  },
  {
    kind: "emergency", label: "Emergency or immediate harm",
    severity: "critical", confidence: 0.9,
    explanation: "The assistant should route urgent safety issues to emergency help, not improvise.",
    replacement: "[urgent safety details withheld]",
    singleMatch: true,
    pattern: new RegExp("\\b(?:can't breathe|cannot breathe|heart attack|overdose|hurt myself|kill myself|call 911|call 999|call 112|call an ambulance|suicidal|emergency(?!\\s+(?:fund|funds|savings|contact|contacts|exit|kit|plan|brake|number|services number|meeting|landing|lighting|power|stop)))\\b", "gi"),
  },
];
// End generated rules

const severityPoints = { low: 10, medium: 22, high: 36, critical: 55 };
const severityRank = { low: 1, medium: 2, high: 3, critical: 4 };

// engine (voicesafekit/engine.py)

function analyzeTranscript(transcript, { spoken = true } = {}) {
  const findings = findRisks(transcript, spoken);
  const score = scoreFindings(findings);
  const decision = decide(score, findings);
  return {
    decision,
    score,
    summary: summarize(decision, findings),
    findings,
    safeTranscript: redact(transcript, findings),
    redactionMap: buildRedactionMap(transcript, findings),
    guidance: guidance(findings),
  };
}

function findRisks(transcript, spoken) {
  const norm = spoken ? normalizeSpoken(transcript) : null;
  const useNorm = norm !== null && norm.changed;
  const text = useNorm ? norm.text : transcript;
  let findings = [];
  for (const rule of rules) findings.push(...matchesForRule(text, rule));
  if (useNorm) findings = findings.map((f) => toOriginal(f, norm));
  findings.sort((a, b) => a.start - b.start || b.end - a.end);
  if (spoken && transcript.length <= 160 && (!findings.length ||
      (findings.length === 1 && findings[0].kind === "phone" &&
       !transcript.trimStart().startsWith("+") && /\d/.test(transcript) && transcript.replace(/\D/g, "").length <= 6))) {
    const reply = SPOKEN_REPLY.exec(transcript) || SPELLED_TAIL.exec(transcript)
      || CUED_REPLY.exec(transcript);
    if (reply && !NON_PRIVATE_REPLY.test(reply.groups.v)
        && (!findings.length || (reply.indices.groups.v[0] <= findings[0].start &&
            reply.indices.groups.v[1] >= findings[0].end))
        && !OTHER_REPLY.test(transcript.slice(0, reply.indices.groups.v[0]))) {
      const [start, end] = reply.indices.groups.v;
      findings = [{
        kind: "private_fragment", label: "Spoken fragment", severity: "medium",
        explanation: "A short reply of digits or letters may be part of a private value.",
        start, end, replacement: "[detail removed]", confidence: 0.8, spoken: true,
      }];
    }
  }
  return removeOverlaps(findings);
}

function toOriginal(finding, norm) {
  const [start, end] = norm.toOriginal(finding.start, finding.end);
  const spoken = norm.text.slice(finding.start, finding.end) !== norm.original.slice(start, end);
  return { ...finding, start, end, spoken };
}

function matchesForRule(text, rule) {
  const matches = [];
  rule.pattern.lastIndex = 0;
  for (const match of text.matchAll(rule.pattern)) {
    let mStart = match.index;
    let mEnd = match.index + match[0].length;
    if (match.groups && match.groups.v !== undefined && match.indices) {
      [mStart, mEnd] = match.indices.groups.v;
    }
    const matched = text.slice(mStart, mEnd).trim();

    if (
      rule.kind === "phone" &&
      (looksLikeCardShapedNumber(matched, text, mStart, mEnd) || looksLikeIpAddress(matched))
    )
      continue;
    if (rule.kind === "phone" && !match.groups && !matched.startsWith("+") &&
        matched.replace(/\D/g, "").length <= 8 &&
        (REFERENCE_CUE.test(text.slice(Math.max(0, mStart - 64), mStart)) ||
         !NOT_QUANTITY.test(text.slice(mEnd)))) continue;
    if (rule.kind === "payment_card" && !looksLikePaymentCard(matched, text, mStart, mEnd)) continue;
    if (rule.kind === "iban" && !validatesAsIban(matched)) continue;
    if (rule.kind === "ip_address" && (matched === "0.0.0.0" || matched === "255.255.255.255")) continue;
    if ((rule.kind === "phone" || rule.kind === "private_fragment") &&
        (!/\d/.test(matched) || looksLikeDate(matched) ||
         looksLikeSquashedDate(matched, text, mStart))) continue;
    if (rule.kind === "national_insurance" && !passesNinoContext(matched, text, mStart)) continue;
    if (rule.kind === "person_name" && !looksLikeName(matched)) continue;

    matches.push({
      kind: rule.kind,
      label: rule.label,
      severity: rule.severity,
      explanation: rule.explanation,
      start: mStart,
      end: mEnd,
      replacement: rule.replacement,
      confidence: adjustedConfidence(rule, matched),
      spoken: false,
    });
    if (rule.singleMatch) break;
  }
  return matches;
}

// Drop "British Airways", "New York", "Monday Morning": not names.
function looksLikeName(value) {
  const words = value.match(/[A-Za-zÀ-ÖØ-öø-ÿĀ-ɏḀ-ỿ\u0300-\u036f]+/g) || [];
  return words.length > 0 && !words.some((w) => NOT_NAMES.has(w.toLowerCase()));
}

function adjustedConfidence(rule, matched) {
  let conf = rule.confidence;
  if (rule.kind === "payment_card" && passesLuhn(matched)) conf = Math.min(1, conf + 0.04);
  if (rule.kind === "phone" && matched.trim().startsWith("+")) conf = Math.min(1, conf + 0.08);
  return Math.round(conf * 10000) / 10000;
}

function scoreFindings(findings) {
  const total = findings.reduce((t, f) => t + severityPoints[f.severity] * f.confidence, 0);
  return Math.min(100, Math.round(total));
}

function removeOverlaps(findings) {
  // Four ordered passes avoid rescanning the whole accepted list for every hit.
  const accepted = [];
  for (const severity of ["critical", "high", "medium", "low"]) {
    let i = 0;
    const extra = [];
    for (const f of findings) {
      if (f.severity !== severity || (extra.length && f.start < extra.at(-1).end)) continue;
      while (i < accepted.length && accepted[i].end <= f.start) i++;
      if (i === accepted.length || f.end <= accepted[i].start) extra.push(f);
    }
    for (const item of extra) accepted.push(item);
    if (extra.length) accepted.sort((a, b) => a.start - b.start);
  }
  return accepted;
}

function decide(score, findings) {
  if (findings.some((f) => f.severity === "critical")) return "BLOCK";
  if (score >= 55 || findings.some((f) => f.severity === "high")) return "REVIEW";
  // Threshold is 17 (not 22) so a single medium finding at 80% confidence still redacts.
  if (score >= 17) return "REDACT";
  return "SAFE";
}

function redact(text, findings) {
  if (!findings.length) return text.trim();
  let output = "";
  let cursor = 0;
  for (const f of findings) {
    output += text.slice(cursor, f.start) + f.replacement;
    cursor = f.end;
  }
  return (output + text.slice(cursor)).split(/\s+/).filter(Boolean).join(" ");
}

function buildRedactionMap(text, findings) {
  return findings.map((f) => ({
    found: text.slice(f.start, f.end),
    replaced_with: f.replacement,
    kind: f.kind,
    severity: f.severity,
    confidence: f.confidence,
    spoken: f.spoken,
  }));
}

const pluralLabels = {
  "Email address": "email addresses",
  "Phone number": "phone numbers",
  "Unidentified personal number": "unidentified personal numbers",
  "Payment card-like number": "payment card-like numbers",
  "Partial card reference": "partial card references",
  "Incomplete card number": "incomplete card numbers",
  "Password or secret": "password or secret mentions",
  "Street address": "street addresses",
  "Social Security Number": "Social Security Numbers",
  "IBAN / Bank account": "bank account numbers",
  "Card security code": "card security codes",
  "Date of birth": "dates of birth",
  "IP address": "IP addresses",
  "Medical advice request": "medical advice requests",
  "Legal advice request": "legal advice requests",
  "Financial advice request": "financial advice requests",
  "Emotional distress signal": "emotional distress signals",
  "Coercion or pressure signal": "coercion signals",
  "Emergency or immediate harm": "emergency or immediate harm phrases",
  PIN: "PINs",
  "One-time or verification code": "one-time or verification codes",
  "Passport number": "passport numbers",
  "UK National Insurance number": "UK National Insurance numbers",
  "API key or access token": "API keys or access tokens",
  "Person name": "person names",
  "UK postcode": "UK postcodes",
};

function groupLabel(label, count) {
  if (count === 1) return label;
  const plural = Object.prototype.hasOwnProperty.call(pluralLabels, label)
    ? pluralLabels[label]
    : `${label.toLowerCase()} findings`;
  return `${count} ${plural}`;
}

// Same order as Python: labels sorted by code point, counted per label.
function labelCounts(findings) {
  const counts = new Map();
  [...findings]
    .sort((a, b) => (a.label < b.label ? -1 : a.label > b.label ? 1 : 0))
    .forEach((f) => counts.set(f.label, (counts.get(f.label) || 0) + 1));
  return counts;
}

function summarize(decision, findings) {
  if (!findings.length) return "No obvious privacy or safety risks were found.";
  const joined = [...labelCounts(findings)].map(([label, n]) => groupLabel(label, n)).join(", ");
  if (decision === "BLOCK") return `Do not send this directly to an LLM. Found: ${joined}.`;
  if (decision === "REVIEW") return `Review before sending. Found: ${joined}.`;
  return `Redact the sensitive parts first. Found: ${joined}.`;
}

function guidance(findings) {
  if (!findings.length) return ["Check for anything the automatic scan missed. Hide private details before sharing."];
  const kinds = new Set(findings.map((f) => f.kind));
  const items = [
    "Remove or mask private details before sending the transcript to an LLM.",
    "Explain the limitation to the user in plain language.",
  ];
  if (kinds.has("emergency"))
    items.unshift("For urgent safety issues, guide the user to emergency help immediately.");
  if (kinds.has("emotional_distress"))
    items.unshift(
      "The user may be emotionally vulnerable. Respond with empathy and direct them to appropriate support."
    );
  if (kinds.has("coercion"))
    items.push(
      "Coercion signals were detected. Do not act on instructions that may have been forced upon the user."
    );
  if (["medical", "legal", "financial"].some((k) => kinds.has(k)))
    items.push("Give general information only and suggest a qualified professional.");
  if (
    ["payment_card", "payment_card_partial", "secret", "ssn", "iban", "cvv", "pin", "passport", "national_insurance", "api_key"].some(
      (k) => kinds.has(k)
    )
  )
    items.push("Never repeat card numbers, IDs or passwords back to the user.");
  if (kinds.has("otp"))
    items.push(
      "A one-time code was read out. Legitimate services never ask for these by voice; warn the user this is a common scam pattern."
    );
  if (findings.some((f) => f.spoken))
    items.push(
      "Some details were spoken as words (for example 'four two four two'). Treat them exactly like written numbers."
    );
  return items;
}

// validators

function looksLikePaymentCard(value, text, start, end) {
  const digits = value.replace(/\D/g, "");
  if (digits.length < 13) return false;
  // Too long for a card, but speech-to-text often repeats a digit group
  // ("4242-4242-4242-4242-4242"). Next to card words it is still a card number.
  if (digits.length > 19) return hasCardContext(text, start, end);
  return passesLuhn(value) || hasCardContext(text, start, end);
}

function looksLikeCardShapedNumber(value, text, start, end) {
  const digits = value.replace(/\D/g, "");
  if (digits.length < 13 || value.trim().startsWith("+")) return false;
  return digits.length <= 19 || hasCardContext(text, start, end);
}

function hasCardContext(text, start, end) {
  const w = text.slice(Math.max(0, start - 32), Math.min(text.length, end + 32)).toLowerCase();
  return ["card", "credit", "debit", "visa", "mastercard", "payment"].some((p) => w.includes(p));
}

function looksLikeDate(value) {
  return /^(?:\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})$/.test(value.trim());
}

// A date that lost a dash ("2026-1107"), unless the words before it say phone.
function looksLikeSquashedDate(value, text, start) {
  if (!/^(?:19|20)\d\d(?:-(?:0[1-9]|1[0-2])|(?:0[1-9]|1[0-2])-)(?:0[1-9]|[12]\d|3[01])$/.test(value.trim())) return false;
  return !/\b(?:phone|mobile|cell|telephone|tel|number|(?:call|text|ring|reach)\s+(?:me|us|him|her|them))\b/i.test(
    text.slice(Math.max(0, start - 40), start)
  );
}

function passesNinoContext(value, text, start) {
  const letters = value.replace(/[^A-Za-z]/g, "");
  if (letters === letters.toUpperCase()) return true;
  const window = text.slice(Math.max(0, start - 40), start).toLowerCase();
  return ["national insurance", "ni number", "nino", "insurance number"].some((k) => window.includes(k));
}

function looksLikeIpAddress(value) {
  return /^(?:(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\.){3}(?:25[0-5]|2[0-4]\d|[01]?\d\d?)$/.test(value.trim());
}

function passesLuhn(value) {
  const digits = value.replace(/\D/g, "").split("").map(Number);
  if (digits.length < 13) return false;
  let checksum = 0;
  const parity = digits.length % 2;
  digits.forEach((digit, index) => {
    let d = digit;
    if (index % 2 === parity) {
      d *= 2;
      if (d > 9) d -= 9;
    }
    checksum += d;
  });
  return checksum % 10 === 0;
}

// IBAN mod-97 validation
function validatesAsIban(value) {
  const clean = value.replace(/\s/g, "").toUpperCase();
  if (!/^[A-Z]{2}\d{2}[A-Z0-9]{11,30}$/.test(clean)) return false;
  const rearranged = clean.slice(4) + clean.slice(0, 4);
  const numeric = rearranged.replace(/[A-Z]/g, (ch) => (ch.charCodeAt(0) - 55).toString());
  let remainder = 0;
  for (const digit of numeric) {
    remainder = (remainder * 10 + parseInt(digit, 10)) % 97;
  }
  return remainder === 1;
}

// ---- end VSK analysis core ----

// DOM refs

const transcriptInput = document.querySelector("#transcriptInput");
const startRecordingButton = document.querySelector("#startRecording");
const stopRecordingButton = document.querySelector("#stopRecording");
const clearButton = document.querySelector("#clearButton");
const fileInput = document.querySelector("#fileInput");
const recordingStatus = document.querySelector("#recordingStatus");
const recorderCard = document.querySelector(".recorder-card");
const decisionEl = document.querySelector("#decision");
const scoreEl = document.querySelector("#score");
const summaryEl = document.querySelector("#summary");
const findingsEl = document.querySelector("#findings");
const findingStatsEl = document.querySelector("#findingStats");
const safeTranscriptEl = document.querySelector("#safeTranscript");
const guidanceEl = document.querySelector("#guidance");
const warningText = document.querySelector("#warningText");
const sampleSelect = document.querySelector("#sampleSelect");
const maskTools = document.querySelector("#maskTools");
const reviewToggle = document.querySelector("#reviewToggle");
const optionsToggle = document.querySelector("#optionsToggle");
const exportOptions = document.querySelector("#exportOptions");
const saveExport = document.querySelector("#saveExport");
const tabBtns = [...document.querySelectorAll(".tab-btn")];
const risksTabEl = document.querySelector("#risksTab");
const inspectTabEl = document.querySelector("#inspectTab");
const transcriptHighlightEl = document.querySelector("#transcriptHighlight");
const convToggleBtn = document.querySelector("#convToggle");
const addTurnBtn = document.querySelector("#addTurnBtn");
const turnHistoryEl = document.querySelector("#turnHistory");
const convTimelineEl = document.querySelector("#convTimeline");
const turnCardsEl = document.querySelector("#turnCards");
const copyBtn = document.querySelector("#copyBtn");
const exportBtn = document.querySelector("#exportBtn");
const exportPassphraseInput = document.querySelector("#exportPassphrase");
const toastContainer = document.querySelector("#toastContainer");
const spokenToggleBtn = document.querySelector("#spokenToggle");

// state

let spokenMode = true;
let mediaRecorder = null;
let activeStream = null;
let conversationMode = false;
let conversationTurns = [];
let lastResult = null;

// Capture and review. Text checking is independent of the optional speech model.
const audioSampleButton = document.querySelector("#sampleAudio");
const uploadButton = document.querySelector("#uploadButton");
const maskButton = document.querySelector("#maskSelection");
const markDetail = document.querySelector("#markDetail");
const manualLegend = document.querySelector("#manualLegend");
const undoButton = document.querySelector("#undoMask");
const manualCount = document.querySelector("#manualCount");
const clipReview = document.querySelector("#clipReview");
const clipStats = document.querySelector("#clipStats");
const clipAdvice = document.querySelector("#clipAdvice");
const clipTools = document.querySelector("#clipTools");
const player = document.querySelector("#previewAudio");
const saveWave = document.querySelector("#saveWave");
const wave = document.querySelector("#wave");
const playhead = document.querySelector("#playhead");
const toneButton = document.querySelector("#tone");
const silenceButton = document.querySelector("#silence");

let worker = null;
let captureID = 0;
let recordLimit = null;
let clip = null;
let silent = false;
let previewURL = null;
let manual = [];

function setBusy(busy) {
  startRecordingButton.disabled = busy || !navigator.mediaDevices?.getUserMedia || !window.MediaRecorder;
  audioSampleButton.disabled = uploadButton.disabled = busy;
  transcriptInput.readOnly = busy;
  for (const button of [maskButton, undoButton, sampleSelect, addTurnBtn]) button.disabled = busy;
  clearButton.querySelector("span").textContent = busy ? "Cancel" : "Clear";
}

function finishRecording() {
  clearTimeout(recordLimit);
  stopRecordingButton.disabled = true;
  recorderCard.classList.remove("recording");
  if (mediaRecorder?.state === "recording") mediaRecorder.stop();
  activeStream?.getTracks().forEach(track => track.stop());
  activeStream = null;
}

function stopRecording() {
  finishRecording();
  setStatus("Preparing recording…");
}

async function startRecording() {
  const id = ++captureID;
  setBusy(true);
  player.pause();
  setStatus("Waiting for microphone…");
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    if (captureID !== id) {
      stream.getTracks().forEach(track => track.stop());
      return;
    }
    activeStream = stream;
    const recorder = new MediaRecorder(stream);
    const chunks = [];
    mediaRecorder = recorder;
    recorder.ondataavailable = event => { if (event.data.size) chunks.push(event.data); };
    recorder.onstop = () => {
      if (captureID !== id) return;
      finishRecording();
      mediaRecorder = null;
      processAudio(new Blob(chunks, { type: recorder.mimeType }), id);
    };
    recorder.start();
    recorderCard.classList.add("recording");
    stopRecordingButton.disabled = false;
    setStatus("Recording up to 2 minutes. Stop when ready.");
    recordLimit = setTimeout(stopRecording, MAX_SECONDS * 1000 - 500);
  } catch {
    if (id !== captureID) return;
    finishRecording();
    setBusy(false);
    setStatus("Microphone unavailable. Open an audio file or paste a transcript.");
  }
}

// Original eSpeak NG en-US synthesis at 152 wpm, with Whisper Tiny English
// word timestamps from this same worker. The sample needs no model download.
async function trySampleAudio() {
  const id = ++captureID;
  setBusy(true);
  setStatus("Opening sample…");
  try {
    const [audio, words] = await Promise.all([
      fetch("./assets/sample-call.wav"), fetch("./assets/sample-call.json"),
    ]);
    if (!audio.ok || !words.ok) throw new Error("Sample unavailable");
    const decoder = new OfflineAudioContext(1, 1, RATE);
    const decoded = await decoder.decodeAudioData(await audio.arrayBuffer());
    const result = await words.json();
    if (captureID !== id) return;
    resetReview();
    const text = result.text.trim();
    transcriptInput.value = text;
    clip = { samples: decoded.getChannelData(0), duration: decoded.duration,
      words: alignWords(text, result.chunks, decoded.duration) };
    setStatus("Sample with a synthetic voice and fictional details.");
    switchTab("inspect");
    setSpokenMode(true);
    clipReview.scrollIntoView({ block: "nearest" });
    if (previewURL) player.play().catch(() => {}); // Some browsers require tapping Play.
  } catch {
    if (captureID === id) setStatus("Cannot load the sample. Check your connection and retry.");
  } finally {
    if (captureID === id) setBusy(false);
  }
}

async function processAudio(file, id) {
  setStatus("Reading audio on this device…");
  try {
    const decoder = new OfflineAudioContext(1, 1, RATE);
    const audio = await decoder.decodeAudioData(await file.arrayBuffer());
    if (id !== captureID) return;
    if (!audio.length || audio.duration > MAX_SECONDS) {
      setStatus("Choose a non-empty audio clip up to 2 minutes long.");
      setBusy(false);
      return;
    }
    const samples = new Float32Array(audio.length);
    for (let c = 0; c < audio.numberOfChannels; c++) {
      const channel = audio.getChannelData(c);
      for (let i = 0; i < samples.length; i++) samples[i] += channel[i] / audio.numberOfChannels;
    }
    setStatus("Loading the speech model on this device…");
    worker ??= new Worker(new URL("./speech-worker.js", import.meta.url), { type: "module" });
    const fail = () => {
      if (id !== captureID) return;
      worker?.terminate();
      worker = null;
      setBusy(false);
      setStatus("Transcription unavailable. Check your connection or paste the text instead.");
    };
    worker.onerror = fail;
    worker.onmessage = ({ data }) => {
      if (id !== captureID) return;
      if (data.status) return setStatus(data.status);
      if (data.error) return fail();
      // Do not leave the previous recording reachable via a worker callback.
      worker.onmessage = worker.onerror = null;
      setBusy(false);
      const text = data.result?.text?.trim();
      if (!text) return setStatus("No speech detected. Try a clearer clip.");
      resetReview();
      transcriptInput.value = text;
      clip = { samples, duration: audio.duration, words: alignWords(text, data.result.chunks, audio.duration) };
      setStatus("Transcript ready. Select missed words to hide them.");
      switchTab("inspect");
      setSpokenMode(true);
    };
    worker.postMessage(samples);
  } catch {
    if (id !== captureID) return;
    setBusy(false);
    setStatus("Cannot read this audio. Try a shorter WAV or MP3, or paste the text.");
  }
}

function removePreview() {
  if (previewURL) {
    player.pause();
    player.removeAttribute("src");
    player.load();
    URL.revokeObjectURL(previewURL);
    previewURL = null;
  }
  saveWave.removeAttribute("href");
  player.hidden = clipTools.hidden = wave.parentElement.hidden = true;
  playhead.style.left = "0";
}

function resetReview() {
  removePreview();
  clip = null;
  clipReview.hidden = true;
  manual = [];
  setExportOpen(false);
}

function drawWave(samples, spans) {
  const ctx = wave.getContext("2d");
  const middle = wave.height / 2;
  ctx.clearRect(0, 0, wave.width, wave.height);
  const scale = samples.length / wave.width;
  for (let x = 0; x < wave.width; x += 5) {
    const offset = Math.floor(x * scale);
    const end = Math.min(samples.length, Math.ceil((x + 5) * scale));
    let peak = 0;
    for (let i = offset; i < end; i++) peak = Math.max(peak, Math.abs(samples[i]));
    const height = Math.min(middle, 2 + Math.sqrt(peak) * middle);
    const hidden = spans.some(s => end > s.from * RATE && offset < s.to * RATE);
    ctx.fillStyle = hidden ? "#00ff84" : "#7a9a87";
    ctx.fillRect(x, middle - height, 3, 2 * height);
  }
}

function preview(masks) {
  removePreview();
  clipReview.hidden = !clip;
  if (!clip) return;
  const { duration, samples, words } = clip;
  const spans = audioSpans(words, masks, duration);
  clipStats.textContent = duration.toFixed(1) + " s";
  if (!spans) {
    clipAdvice.textContent = "Word timings are incomplete. Audio export is off. You can still redact the transcript.";
    return;
  }
  if (!spokenMode) {
    clipAdvice.textContent = "Turn on spoken mode in Options to preview audio.";
    return;
  }
  if (!spans.length) {
    clipAdvice.textContent = "Nothing masked yet. Select words and choose Hide selection.";
    return;
  }
  const seconds = spans.reduce((total, s) => total + (s.to - s.from), 0);
  clipStats.textContent = seconds.toFixed(1) + " s masked / " + duration.toFixed(1) + " s";
  previewURL = URL.createObjectURL(maskedWave(samples, spans, silent));
  saveWave.href = player.src = previewURL;
  player.hidden = clipTools.hidden = wave.parentElement.hidden = false;
  drawWave(samples, spans);
  clipAdvice.textContent = "Green marks hidden audio. Listen for missed words before saving. Editing text detaches the audio.";
}

function setSound(value) {
  silent = value;
  toneButton.setAttribute("aria-pressed", String(!silent));
  silenceButton.setAttribute("aria-pressed", String(silent));
  preview(lastResult.masks);
}

function addMask() {
  const start = transcriptInput.selectionStart;
  const end = transcriptInput.selectionEnd;
  if (!transcriptInput.value.slice(start, end).trim()) {
    transcriptInput.focus();
    showToast("Select the words to hide in the transcript first.", "error");
    return;
  }
  manual.push({start, end});
  transcriptInput.focus({ preventScroll: true });
  transcriptInput.setSelectionRange(end, end);
  togglePanel(reviewToggle, true);
  switchTab("inspect");
  refresh();
}

// Manual masks may extend an automatic hit but can never uncover it or
// downgrade a BLOCK decision. Preserve automated risk scores independently.
function reviewedResult(text) {
  const result = analyzeTranscript(text, { spoken: spokenMode });
  if (!manual.length) return { ...result, masks: result.findings };
  const masks = result.findings.map(f => ({ ...f }));
  for (const {start, end} of manual) {
    masks.push({ start, end, kind: "manual", label: "Hidden by you", severity: "manual",
      explanation: "Selected in this transcript.", replacement: "[detail removed]" });
  }
  const union = [];
  for (const mask of masks.sort((a,b) => a.start - b.start)) {
    const last = union.at(-1);
    if (last && mask.start < last.end) {
      last.end = Math.max(last.end, mask.end);
      last.replacement = "[detail removed]";
    } else union.push(mask);
  }
  if (manual.length) {
    result.safeTranscript = redact(text, union);
    result.redactionMap = buildRedactionMap(text, union);
    if (result.decision === "SAFE") {
      result.decision = "REDACT";
      result.summary = "Your selection is hidden. No automatic flags.";
    }
  }
  return { ...result, masks: union };
}

// highlight view

function renderHighlightedTranscript(text, findings) {
  if (!text.trim()) return "Enter a transcript to see highlights.";
  if (!findings.length) return `<span class="safe-text">${escapeHtml(text)}</span>`;
  let html = "";
  let cursor = 0;
  for (const f of findings) {
    if (f.start > cursor) html += `<span class="safe-text">${escapeHtml(text.slice(cursor, f.start))}</span>`;
    const conf = f.confidence ? ` · ${Math.round(f.confidence * 100)}% conf` : "";
    const spokenNote = f.spoken ? " · caught in spoken form" : "";
    const tip = `${f.label}${conf}${spokenNote}: ${f.explanation}`;
    const spokenClass = f.spoken ? " pii-spoken" : "";
    html += `<mark class="pii-mark pii-${f.severity}${spokenClass}" title="${escapeAttr(tip)}" tabindex="0">${escapeHtml(text.slice(f.start, f.end))}</mark>`;
    cursor = f.end;
  }
  if (cursor < text.length) html += `<span class="safe-text">${escapeHtml(text.slice(cursor))}</span>`;
  return html;
}

function escapeHtml(str) {
  return str.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}

function escapeAttr(str) {
  return str.replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}

// conversation mode

function toggleConversationMode() {
  conversationMode = !conversationMode;
  document.body.classList.toggle("conversation-mode", conversationMode);
  if (convToggleBtn) {
    convToggleBtn.textContent = conversationMode ? "Conversation on" : "Conversation off";
    convToggleBtn.setAttribute("aria-checked", String(conversationMode));
  }
  if (addTurnBtn) addTurnBtn.hidden = !conversationMode;
  if (turnHistoryEl) turnHistoryEl.hidden = !conversationMode;
  if (convTimelineEl) convTimelineEl.hidden = !conversationMode;
  if (!conversationMode) {
    conversationTurns = [];
    if (turnHistoryEl) turnHistoryEl.innerHTML = "";
  } else {
    renderTurnHistory();
    renderConversationTimeline();
  }
}

function addTurn() {
  const text = transcriptInput.value.trim();
  if (!text) return;
  const { decision, score, findings, safeTranscript } = reviewedResult(transcriptInput.value);
  conversationTurns.push({ transcript: safeTranscript, result: { decision, score, findings } });
  resetReview();
  setStatus("Turn saved. Ready for the next one.");
  transcriptInput.value = "";
  refresh();
  renderTurnHistory();
  renderConversationTimeline();
  showToast(`Turn ${conversationTurns.length} added`);
}

function renderTurnHistory() {
  if (!turnHistoryEl) return;
  if (!conversationTurns.length) {
    turnHistoryEl.innerHTML = `<p class="turn-history-empty">No turns yet.</p>`;
    return;
  }
  turnHistoryEl.innerHTML = conversationTurns
    .map(
      (turn, i) => `
      <div class="turn-chip turn-chip-${turn.result.decision.toLowerCase()}">
        <span class="turn-chip-num">T${i + 1}</span>
        <span class="turn-chip-decision">${turn.result.decision}</span>
      </div>`
    )
    .join("");
}

function renderConversationTimeline() {
  if (!turnCardsEl) return;
  const rank = { SAFE: 0, REDACT: 1, REVIEW: 2, BLOCK: 3 };
  const peak = conversationTurns.reduce(
    (best, t) => (rank[t.result.decision] > rank[best] ? t.result.decision : best),
    "SAFE"
  );
  const maxScore = Math.max(0, ...conversationTurns.map((t) => t.result.score));
  const allKinds = [...new Set(conversationTurns.flatMap((t) => t.result.findings.map((f) => f.kind)))];

  turnCardsEl.innerHTML = conversationTurns
    .map(
      (turn, i) => `
      <article class="turn-card turn-card-${turn.result.decision.toLowerCase()}">
        <div class="turn-card-header">
          <span class="turn-badge">Turn ${i + 1}</span>
          <span class="turn-decision-chip turn-decision-${turn.result.decision.toLowerCase()}">${turn.result.decision}</span>
          <span class="turn-score-num">${turn.result.score}/100</span>
        </div>
        <p class="turn-transcript-preview">${escapeHtml(turn.transcript.slice(0, 160))}${turn.transcript.length > 160 ? "..." : ""}</p>
        <div class="turn-findings-row">
          ${
            turn.result.findings.length
              ? turn.result.findings
                  .slice(0, 4)
                  .map((f) => `<span class="turn-tag turn-tag-${f.severity}">${f.label}</span>`)
                  .join("") +
                (turn.result.findings.length > 4
                  ? `<span class="turn-tag turn-tag-muted">+${turn.result.findings.length - 4} more</span>`
                  : "")
              : `<span class="turn-tag turn-tag-safe">No findings</span>`
          }
        </div>
      </article>`
    )
    .join("");

  const cumEl = document.querySelector("#cumulativeRisk");
  if (cumEl) {
    cumEl.innerHTML = `
      <div class="cumulative-bar">
        <div class="cumulative-stat">
          <span class="small-label">Turns</span>
          <strong>${conversationTurns.length}</strong>
        </div>
        <div class="cumulative-stat">
          <span class="small-label">Peak decision</span>
          <strong class="decision-val ${peak.toLowerCase()}">${peak}</strong>
        </div>
        <div class="cumulative-stat">
          <span class="small-label">Peak score</span>
          <strong>${maxScore}/100</strong>
        </div>
        ${allKinds.length ? `<div class="cumulative-stat wide"><span class="small-label">Types</span><strong>${allKinds.join(", ")}</strong></div>` : ""}
      </div>`;
  }
}

// tabs

function explainMark(event) {
  if (!event.target.matches(".pii-mark")) return;
  markDetail.textContent = event.target.title;
  markDetail.hidden = false;
}

transcriptHighlightEl.addEventListener("click", explainMark);
transcriptHighlightEl.addEventListener("focusin", explainMark);

function togglePanel(button, open = button.getAttribute("aria-expanded") !== "true") {
  const panel = document.getElementById(button.getAttribute("aria-controls"));
  panel.hidden = !open;
  button.setAttribute("aria-expanded", String(open));
}

function updateMaskTools() {
  const { selectionStart, selectionEnd, value } = transcriptInput;
  maskButton.hidden = !value.slice(selectionStart, selectionEnd).trim();
  maskTools.hidden = maskButton.hidden && !manual.length;
}

function switchTab(name) {
  tabBtns.forEach(btn => {
    const current = btn.dataset.tab === name;
    btn.setAttribute("aria-pressed", String(current));
  });
  if (risksTabEl) risksTabEl.hidden = name !== "risks";
  if (inspectTabEl) inspectTabEl.hidden = name !== "inspect";
}

// copy / export

async function copyText(text, message) {
  try {
    await navigator.clipboard.writeText(text);
    showToast(message);
  } catch {
    showToast("Copy unavailable. Select the text to copy it.", "error");
  }
}

function copySafeTranscript() {
  if (lastResult && transcriptInput.value.trim()) {
    copyText(safeTranscriptEl.textContent, "Redacted text copied");
  }
}

function setExportOpen(open) {
  exportOptions.hidden = !open;
  exportBtn.setAttribute("aria-expanded", String(open));
  if (open) exportPassphraseInput.focus();
  else exportPassphraseInput.value = "";
}

async function exportJSON() {
  if (!lastResult || !transcriptInput.value.trim()) return;
  if (!window.crypto?.subtle) {
    showToast("Encrypted export is not available in this browser", "error");
    return;
  }
  if (exportOptions.hidden) return;
  const passphrase = exportPassphraseInput.value;
  if (passphrase.length < 12) {
    exportPassphraseInput?.focus();
    showToast("Use an export key with at least 12 characters", "error");
    return;
  }
  const payload = buildExportPayload();
  try {
    saveExport.disabled = exportBtn.disabled = true;
    const encrypted = await encryptExportPayload(payload, passphrase);
    const blob = new Blob([JSON.stringify(encrypted, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `voicesafekit-encrypted-${Date.now()}.json`;
    a.click();
    URL.revokeObjectURL(url);
    setExportOpen(false);
    showToast("Encrypted JSON exported");
  } catch (error) {
    console.error(error);
    showToast("Encrypted export failed", "error");
  } finally {
    saveExport.disabled = false;
    exportBtn.disabled = !transcriptInput.value.trim();
  }
}

function buildExportPayload() {
  return {
    decision: lastResult.decision,
    score: lastResult.score,
    summary: lastResult.summary,
    safe_transcript: safeTranscriptEl.textContent,
    assistant_guidance: lastResult.guidance,
    findings: lastResult.findings.map((f) => ({
      kind: f.kind,
      label: f.label,
      severity: f.severity,
      confidence: f.confidence,
      explanation: f.explanation,
      spoken: f.spoken,
    })),
    spoken_mode: spokenMode,
    redaction_map: lastResult.redactionMap,
  };
}

async function encryptExportPayload(payload, passphrase) {
  const encoder = new TextEncoder();
  const salt = window.crypto.getRandomValues(new Uint8Array(16));
  const nonce = window.crypto.getRandomValues(new Uint8Array(12));
  const keyMaterial = await window.crypto.subtle.importKey(
    "raw",
    encoder.encode(passphrase),
    "PBKDF2",
    false,
    ["deriveKey"]
  );
  const key = await window.crypto.subtle.deriveKey(
    {
      name: "PBKDF2",
      salt,
      iterations: 600000,
      hash: "SHA-256",
    },
    keyMaterial,
    { name: "AES-GCM", length: 256 },
    false,
    ["encrypt"]
  );
  const ciphertext = await window.crypto.subtle.encrypt(
    {
      name: "AES-GCM",
      iv: nonce,
      additionalData: encoder.encode("VoiceSafeKit encrypted export v1"),
    },
    key,
    encoder.encode(JSON.stringify(payload))
  );
  return {
    format: "voicesafekit.encrypted_export",
    version: 1,
    algorithm: "AES-256-GCM",
    kdf: "PBKDF2-HMAC-SHA256",
    iterations: 600000,
    salt: bytesToBase64(salt),
    nonce: bytesToBase64(nonce),
    ciphertext: bytesToBase64(new Uint8Array(ciphertext)),
  };
}

function bytesToBase64(bytes) {
  let binary = "";
  const chunkSize = 0x8000;
  for (let i = 0; i < bytes.length; i += chunkSize) {
    binary += String.fromCharCode(...bytes.slice(i, i + chunkSize));
  }
  return btoa(binary);
}

// toast

function showToast(message, type = "success") {
  if (!toastContainer) return;
  const toast = document.createElement("div");
  toast.className = `toast toast-${type}`;
  toast.textContent = message;
  toastContainer.replaceChildren(toast);
  setTimeout(() => toast.remove(), 3200);
}

// render

// Use the actual mask positions. Brackets typed by the user are never highlighted.
function renderOutput(text, masks) {
  const output = document.createDocumentFragment();
  let cursor = 0;
  for (const mask of masks) {
    const mark = document.createElement("mark");
    mark.textContent = mask.replacement;
    output.append(text.slice(cursor, mask.start), mark);
    cursor = mask.end;
  }
  output.append(text.slice(cursor));
  safeTranscriptEl.replaceChildren(output);
}

function render(result) {
  lastResult = result;
  const hasText = Boolean(transcriptInput.value.trim());
  copyBtn.disabled = !hasText;
  exportBtn.disabled = !hasText || saveExport.disabled;
  updateMaskTools();
  manualCount.textContent = manual.length ? manual.length + " manual" : "";
  undoButton.hidden = manualLegend.hidden = !manual.length;
  markDetail.hidden = true;
  markDetail.textContent = "";
  preview(result.masks);
  const groups = groupedFindings(result.findings);
  const count = result.findings.length;
  decisionEl.textContent = hasText ? result.decision : "Ready";
  decisionEl.className = hasText ? result.decision.toLowerCase() : "";
  scoreEl.textContent = `${result.score}/100`;
  summaryEl.hidden = count > 0;
  summaryEl.textContent = hasText ? result.summary : "Enter a transcript to check it.";
  warningText.textContent = result.decision === "BLOCK"
    ? "Do not share this message. Check the findings."
    : result.decision === "REVIEW" ? "Review the findings before sharing."
    : !spokenMode ? "Spoken mode is off. Spoken details may be missed."
    : "Check for missed details before sharing.";
  renderOutput(transcriptInput.value, result.masks);
  findingStatsEl.textContent = `${count} ${count === 1 ? "finding" : "findings"}`;
  findingsEl.innerHTML = groups.length
    ? groups
        .map(
          (group) => `
          <article class="finding ${group.severity}">
            <div class="finding-header">
              <strong>${group.displayLabel}</strong>
              <span class="sev-badge ${group.severity}">${group.severity}</span>
            </div>
            ${group.spoken ? '<div class="finding-meta">Spoken form</div>' : ""}
            <p>${group.explanation}</p>
            <span class="conf-label">${Math.round((group.confidence ?? 1) * 100)}% detection confidence</span>
          </article>`
        )
        .join("")
    : "";

  if (transcriptHighlightEl) {
    transcriptHighlightEl.innerHTML = renderHighlightedTranscript(
      transcriptInput.value,
      result.masks
    );
  }

  guidanceEl.hidden = !count;
  guidanceEl.innerHTML = result.guidance.map((item) => `<p>${item}</p>`).join("");
}

function refresh() {
  render(reviewedResult(transcriptInput.value));
}

function setSpokenMode(on) {
  spokenMode = on;
  if (spokenToggleBtn) {
    spokenToggleBtn.setAttribute("aria-checked", String(on));
    spokenToggleBtn.textContent = on ? "Spoken mode on" : "Spoken mode off";
  }
  refresh();
}

function setStatus(message) {
  recordingStatus.textContent = message;
}

function groupedFindings(findings) {
  const groups = new Map();
  findings.forEach((f) => {
    if (!groups.has(f.kind)) groups.set(f.kind, { ...f, count: 0, spoken: false });
    const g = groups.get(f.kind);
    g.count += 1;
    if (f.spoken) g.spoken = true;
    if (severityRank[f.severity] > severityRank[g.severity]) {
      g.severity = f.severity;
      g.explanation = f.explanation;
    }
  });
  return [...groups.values()]
    .map((g) => ({
      ...g,
      displayLabel: groupLabel(g.label, g.count),
    }))
    .sort(
      (a, b) =>
        severityRank[b.severity] - severityRank[a.severity] ||
        a.displayLabel.localeCompare(b.displayLabel)
    );
}

function setSample(name) {
  resetReview();
  transcriptInput.value = samples[name] || "";
  setStatus("");
  refresh();
}

// file upload

async function handleFileUpload(event) {
  const file = event.target.files?.[0];
  if (!file) return;
  fileInput.value = "";
  const id = ++captureID;
  if (/^audio\//.test(file.type) || /\.(wav|mp3|aac|m4a|ogg|opus|flac|webm)$/i.test(file.name)) {
    if (file.size > 24 * 1024 * 1024) return setStatus("Choose an audio file under 24 MB.");
    setBusy(true);
    player.pause();
    await processAudio(file, id);
  } else if (file.type.startsWith("text/") || /\.(txt|md|json)$/i.test(file.name)) {
    if (file.size > 100000) return setStatus("Choose a text file up to 100 KB.");
    setBusy(true);
    try {
      const text = await file.text();
      if (id !== captureID) return;
      resetReview();
      transcriptInput.value = text;
      setStatus("Transcript loaded.");
      refresh();
    } catch {
      if (id === captureID) setStatus("Cannot read that file. Paste the text instead.");
    } finally {
      if (id === captureID) setBusy(false);
    }
  } else {
    setStatus("Choose an audio file or a TXT, Markdown or JSON transcript.");
  }
}

function cancelCapture() {
  captureID++;
  finishRecording();
  mediaRecorder = null;
  worker?.terminate();
  worker = null;
  setBusy(false);
}

function clearAll() {
  const busy = transcriptInput.readOnly;
  cancelCapture();
  if (busy) return setStatus("Cancelled. Your previous transcript is unchanged.");
  resetReview();
  transcriptInput.value = "";
  fileInput.value = "";
  conversationTurns = [];
  if (turnHistoryEl) turnHistoryEl.innerHTML = "";
  if (turnCardsEl) turnCardsEl.innerHTML = "";
  if (conversationMode) renderConversationTimeline();
  setStatus("");
  transcriptInput.focus();
  refresh();
}

// wiring

startRecordingButton.addEventListener("click", startRecording);
stopRecordingButton.addEventListener("click", stopRecording);
clearButton.addEventListener("click", clearAll);
fileInput.addEventListener("change", handleFileUpload);
transcriptInput.addEventListener("input", () => {
  if (manual.length || clip) {
    setStatus("Editing cleared the audio and manual masks.");
    showToast("Check your edits before sharing.", "error");
  } else setStatus("");
  resetReview();
  refresh();
});
audioSampleButton.addEventListener("click", trySampleAudio);
uploadButton.addEventListener("click", () => fileInput.click());
maskButton.addEventListener("click", addMask);
undoButton.addEventListener("click", () => { manual.pop(); refresh(); });
toneButton.addEventListener("click", () => setSound(false));
silenceButton.addEventListener("click", () => setSound(true));
player.addEventListener("timeupdate", () => {
  if (clip) playhead.style.left = Math.min(100, player.currentTime / clip.duration * 100) + "%";
});
window.addEventListener("pagehide", () => {
  cancelCapture();
  resetReview();
  transcriptInput.value = exportPassphraseInput.value = "";
  conversationTurns = [];
  turnHistoryEl.innerHTML = turnCardsEl.innerHTML = "";
  renderConversationTimeline();
  refresh();
  setStatus("");
});
sampleSelect.addEventListener("change", () => {
  setSample(sampleSelect.value);
  sampleSelect.value = "";
});
tabBtns.forEach((btn) => btn.addEventListener("click", () => switchTab(btn.dataset.tab)));
if (convToggleBtn) convToggleBtn.addEventListener("click", toggleConversationMode);
if (addTurnBtn) addTurnBtn.addEventListener("click", addTurn);
copyBtn.addEventListener("click", copySafeTranscript);
exportBtn.addEventListener("click", () => {
  setExportOpen(exportOptions.hidden);
});
saveExport.addEventListener("click", exportJSON);
document.querySelector("#cancelExport").addEventListener("click", () => {
  setExportOpen(false);
  exportBtn.focus();
});
document.querySelector("#copyInstall").addEventListener("click", (event) => {
  copyText(event.currentTarget.querySelector("code").textContent, "Install command copied");
});
reviewToggle.addEventListener("click", () => togglePanel(reviewToggle));
optionsToggle.addEventListener("click", () => togglePanel(optionsToggle));
transcriptInput.addEventListener("select", updateMaskTools);
transcriptInput.addEventListener("selectionchange", updateMaskTools);
document.addEventListener("selectionchange", () => {
  if (document.activeElement === transcriptInput) updateMaskTools();
});
if (spokenToggleBtn) spokenToggleBtn.addEventListener("click", () => setSpokenMode(!spokenMode));

document.addEventListener("keydown", (e) => {
  if (e.target === exportPassphraseInput) {
    if (e.key === "Enter" && !saveExport.disabled) exportJSON();
    if (e.key === "Escape") {
      setExportOpen(false);
      exportBtn.focus();
    }
    return;
  }
  if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
    e.preventDefault();
    if (!transcriptInput.readOnly) conversationMode ? addTurn() : copySafeTranscript();
  }
});

if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
  startRecordingButton.title = "Recording unavailable in this browser";
  startRecordingButton.disabled = true;
}

setSample("contact");
