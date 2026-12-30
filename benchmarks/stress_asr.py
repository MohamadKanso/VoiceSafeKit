"""Pressure-test common transcription errors using deterministic fictional speech.

    python benchmarks/stress_asr.py --details
    python benchmarks/stress_asr.py --source /path/to/checkout

The primary cases have a direct cue followed by a 4–12 digit card fragment
or an email with a missing @ and a recognizable provider. Harder probes
also lose digits or word boundaries, or break the provider's spelling.
Lost-cue cases drop or mishear "card" and vary the split inside a personal number.
These are synthetic text mutations, not recordings or independent callers.

Full coverage requires every character of the target, including internal
punctuation and spaces, to be replaced. The cue may be retained or masked.
Overshoot counts any replacement extending into the surrounding conversation,
even on a partial match. Controls should produce no replacements at all.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIGITS = "zero one two three four five six seven eight nine".split()
FRAGMENTS = (
    "6038", "24971", "860513", "7520446", "39107852", "480625938",
    "5079270306", "27394062581", "861042939705",
)
PROVIDERS = ("gmail", "outlook", "yahoo", "icloud", "hotmail")
LOCALS = ("fernquill", "sprout82", "lark.zen47", "opal_ridge")
CONTEXTS = (
    ("Sure, ", ". Thanks for checking."),
    ("I can repeat that, ", " and I can wait until 6."),
)


@dataclass(frozen=True)
class Case:
    group: str
    variant: str
    text: str
    cue_start: int
    start: int
    end: int


def positive_cases() -> Iterator[tuple[str, str, str, str]]:
    card_cues = (
        "my card number is ", "credit card number: ", "the debit card number is ",
        "card number  ", "my card number, ", "MY CARD NUMBER IS ",
    )
    for cue, number in product(card_cues, FRAGMENTS):
        groups = [number[i:i + 3] for i in range(0, len(number), 3)]
        words = [DIGITS[int(d)] for d in number]
        for variant, value in (
            ("compact", number),
            ("groups", "  ".join(groups)),
            ("hyphens", "-".join(groups)),
            ("commas", ", ".join(groups)),
            ("spoken", " ".join(words)),
            ("mixed", number[:2] + " " + " ".join(words[2:])),
        ):
            yield "card", variant, cue, value

    # Deliberately include splits that do not resemble local phone numbers.
    # Test every internal boundary, not just groups of three or four.
    for width in range(6, 20):
        number = "6839572140863572914"[:width]
        for cue, split, sep in product(
            ("my number is ", "my car number is ", "my phone number is "),
            range(1, width), (" ", "  ", "-", ", ", ". ", " uh ", " — "),
        ):
            yield "lost-cue", cue.strip(), cue, number[:split] + sep + number[split:]

    email_cues = (
        "my email is ", "email address: ", "my e-mail address is ",
        "my email, ", "EMAIL IS  ",
    )
    for cue, local, provider in product(email_cues, LOCALS, PROVIDERS):
        for variant, value in (
            ("fused", f"{local}{provider}.com"),
            ("space", f"{local} {provider}.com"),
            ("spoken-dot", f"{local} {provider} dot com"),
            ("fused-dot", f"{local}{provider} dot com"),
            ("no-separators", f"{local}{provider}com"),
        ):
            yield "email", variant, cue, value

    for cue, number in product(card_cues, FRAGMENTS):
        yield "hard-card", "truncated", cue, number[:3]
        yield "hard-card", "hesitation", cue, number[:2] + ", um, " + number[2:]
        yield "hard-card", "homophone", cue, number[:2] + " too " + number[2:]
    for cue, local in product(email_cues, LOCALS):
        yield "hard-email", "custom-domain", cue, f"{local}example.org"
        yield "hard-email", "split-provider", cue, f"{local} g mail dot com"
        yield "hard-email", "typo", cue, f"{local}gmal.com"
        yield "hard-email", "spelled", cue, f"{' '.join(local)} outlook dot com"
        yield "hard-email", "split-local", cue, f"{local[:2]} {local[2:]} yahoo.com"
        yield "hard-email", "dropped-dot", cue, f"{local} hotmail com"


def controls() -> Iterator[tuple[str, str]]:
    for n in FRAGMENTS[2:5]:
        for label in ("order", "ticket", "reference", "invoice", "model"):
            yield "reference", f"My {label} number is {n[:4]} {n[4:]}."
        for unit in ("points", "steps", "dollars", "items"):
            yield "quantity", f"My number is {n[:4]} {n[4:]} {unit}."
    for kind, length in product(("card", "credit card", "debit card"), (4, 8, 12, 16)):
        yield "card", f"The {kind} number is {length} digits long."
        yield "card", f"My {kind} number is printed in {length} point type."
        yield "card", f"Please check the {length} digit {kind} number format."
    for number in FRAGMENTS[:5]:
        yield "card", f"The gift card balance is {number} points."
        yield "card", f"We shipped {number} cards."
        yield "card", f"The card reader costs {number} dollars."
        yield "card", f"The card number is missing from all {number} rows."
    for provider in PROVIDERS:
        yield "email", f"The email provider is {provider}.com."
        yield "email", f"My email is down. Is {provider}.com offline?"
        yield "email", f"Email is available through {provider} dot com."
        yield "email", f"The email address is listed on {provider}.com."
        yield "email", f"Check the email settings for {provider}.com."
        yield "email", f"Visit {provider}.com to sign in."
        yield "email", f"My email is hosted by {provider}.com."
    for subject in ("My email", "The email address", "My card number", "The card"):
        for ending in ("not available", "incorrect", "still missing", "on file", "unchanged"):
            yield "ordinary", f"{subject} is {ending}."
    for item, count in product(("boxes", "receipts", "messages", "tickets"), FRAGMENTS[:5]):
        yield "ordinary", f"We processed {count} {item} before lunch."


def cases() -> Iterator[Case]:
    for group, variant, cue, value in positive_cases():
        for prefix, suffix in CONTEXTS:
            start = len(prefix) + len(cue)
            text = prefix + cue + value + suffix
            yield Case(group, variant, text, len(prefix), start, start + len(value))
    for variant, text in controls():
        yield Case("control", variant, text, 0, 0, 0)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT, help="checkout or site-packages")
    parser.add_argument("--details", action="store_true", help="report each mutation separately")
    args = parser.parse_args()
    source = args.source.resolve()
    if not (source / "voicesafekit/__init__.py").is_file():
        parser.error("--source must contain voicesafekit/__init__.py")
    sys.path.insert(0, str(source))
    from voicesafekit import __version__, analyze_transcript

    scores: dict[str, Counter[str]] = {}
    seen = set()
    for case in cases():
        if case.text in seen:
            raise ValueError(f"Repeated case in {case.group}/{case.variant}")
        seen.add(case.text)
        result = analyze_transcript(case.text)
        covered = set()
        for finding in result.findings:
            covered.update(range(finding.start, finding.end))
        target = range(case.start, case.end)
        full = covered.issuperset(target)
        overshoot = any(i < case.cue_start or i >= case.end for i in covered)
        labels = [case.group]
        if args.details:
            labels.append(f"{case.group}/{case.variant}")
        for label in labels:
            score = scores.setdefault(label, Counter())
            score["n"] += 1
            if case.group == "control":
                score["alarm"] += bool(covered)
                continue
            score["full"] += full
            score["partial"] += not full and not covered.isdisjoint(target)
            score["overshoot"] += overshoot
            score["clean"] += full and not overshoot

    print(f"VoiceSafeKit {__version__} | {len(seen)} unique synthetic transcripts")
    for label, score in scores.items():
        n = score["n"]
        if label.startswith("control"):
            print(f"{label}: {score['alarm']}/{n} false alarms")
        else:
            print(f"{label}: {score['full']}/{n} fully masked ({score['full'] / n:.1%}), "
                  f"{score['partial']} partial, {score['overshoot']} overshoot, "
                  f"{score['clean']}/{n} full without overshoot")


if __name__ == "__main__":
    main()
