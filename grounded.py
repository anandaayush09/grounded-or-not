"""Grounded or not: which claims in an AI answer does a reference document support?

Deterministic, standard library only. Each sentence of the answer is a claim. It is
matched to the reference text that covers most of its words, then two guards look
for the dangerous near-misses: a changed number and a flipped negation.
"""

import argparse
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

CASES_DIR = Path(__file__).parent / "cases"

# Share of a claim's content words that the matched reference text must contain.
SUPPORTED_AT = 0.8
PARTIAL_AT = 0.5

# "only", "always", "any", "every", "unless", "before" and "after" are deliberately
# missing: adding or dropping them changes what a policy means.
STOPWORDS = set(
    "a an the is are was were be been being to of in on at for with within by from "
    "and or but if when that this these those it its you your we our us they their "
    "i can may will would should could do does did has have had as so than then "
    "there here get gets yes also please s ll re ve d m".split()
)
NEGATIONS = {"not", "no", "never", "non", "without", "neither", "nor"}
UNITS = {"day", "week", "month", "year", "hour", "minute", "percent", "dollar", "am", "pm"}
# Words that may sit between a number and its unit: "5 to 7 business days".
BEFORE_UNIT = {"to", "and", "or", "business", "calendar", "working"}
# "one" is left out because it is usually a pronoun ("this one").
NUMBER_WORDS = {
    word: str(value)
    for value, word in enumerate(
        "two three four five six seven eight nine ten eleven twelve "
        "thirteen fourteen fifteen".split(),
        start=2,
    )
}
NUMBER_WORDS.update(
    twenty="20", thirty="30", forty="40", fifty="50",
    sixty="60", seventy="70", eighty="80", ninety="90",
)


@dataclass
class Claim:
    claim: str
    verdict: str  # SUPPORTED, PARTIAL, UNSUPPORTED, CONTRADICTED or OFF_TOPIC
    score: float  # share of the claim's words found in the evidence
    evidence: str
    reason: str
    rule: str  # what decided it: off_topic, number, negation or overlap


@dataclass
class Report:
    claims: list
    missing_facts: list


def sentences(text):
    found = []
    for line in text.splitlines():
        line = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s+", "", line)  # drop bullet markers
        found += [part.strip() for part in re.split(r"(?<=[.!?;])\s+", line) if part.strip()]
    return found


def words(text):
    text = text.lower().replace("’", "'")
    text = re.sub(r"\bno (?:problem|worries)\b", "", text)  # politeness, not a negation
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)  # 1,000 -> 1000
    text = re.sub(r"\$\s?(\d+(?:\.\d+)?)", r"\1 dollar ", text)
    text = text.replace("%", " percent ")
    text = text.replace("can't", "can not").replace("won't", "will not").replace("cannot", "can not")
    text = re.sub(r"n't\b", " not", text)
    return [NUMBER_WORDS.get(w, w) for w in re.findall(r"\d+(?:\.\d+)?|[^\W\d_]+", text)]


def stem(word):
    """Crude suffix stripping, so "returned", "returns" and "returnable" all match."""
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    for suffix in ("able", "ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            word = word[: -len(suffix)]
            if suffix in ("ing", "ed") and word[-1] == word[-2] and word[-1] not in "aeiouls":
                word = word[:-1]  # shipp -> ship
            break
    return word[:-1] if word.endswith("e") and len(word) > 3 else word


def is_content(word):
    return word not in STOPWORDS and word not in NEGATIONS


def content(text):
    return {stem(w) for w in words(text) if is_content(w)}


def negated(text):
    return any(w in NEGATIONS for w in words(text))


def quantities(text):
    """Every number in the text with its unit, or "" if it has none."""
    tokens = words(text)
    found = []
    for i, token in enumerate(tokens):
        if not token[0].isdigit():
            continue
        after = (w for w in tokens[i + 1:] if not w[0].isdigit() and w not in BEFORE_UNIT)
        unit = next(after, "")
        found.append((token, unit if stem(unit) in UNITS else ""))
    return found


def check_claim(claim, reference):
    """Judge one claim against a list of reference sentences."""
    claim_words = content(claim)

    def coverage(text):
        return len(claim_words & content(text)) / len(claim_words)

    def result(verdict, evidence, reason, rule="overlap"):
        return Claim(claim, verdict, round(coverage(evidence), 2), evidence, reason, rule)

    # Off topic only if not one word is shared; one shared word means "check it".
    if coverage(" ".join(reference)) == 0:
        return result("OFF_TOPIC", "", "shares no words with the reference", "off_topic")

    # Best single sentence (shortest wins a tie); a neighbouring pair only if it covers more.
    best = max(reference, key=lambda s: (coverage(s), -len(content(s))))
    pairs = (f"{a} {b}" for a, b in zip(reference, reference[1:]))
    pair = max(pairs, key=coverage, default=best)
    evidence = pair if coverage(pair) > coverage(best) else best
    score = coverage(evidence)

    # Guard 1: a number the evidence does not have with that unit (so 5am is not 5pm).
    theirs = quantities(evidence)
    unmatched = [
        (n, unit) for n, unit in quantities(claim)
        if not any(m == n and (not unit or not other or stem(other) == stem(unit)) for m, other in theirs)
    ]
    if score >= PARTIAL_AT:
        for number, unit in unmatched:
            rivals = [m for m, other in theirs if unit and stem(other) == stem(unit)]
            if rivals:
                return result(
                    "CONTRADICTED", evidence,
                    f"claim says {number} {unit}, reference says {' to '.join(rivals)} {unit}",
                    "number",
                )
    # Guard 2: negated on one side only. Checked on one sentence, so that a "not"
    # from a neighbouring sentence cannot leak in.
    if coverage(best) >= PARTIAL_AT and negated(claim) != negated(best):
        return result("CONTRADICTED", best, "one side is negated and the other is not", "negation")
    if unmatched:
        numbers = ", ".join(n for n, _ in unmatched)
        return result("UNSUPPORTED", evidence, f"number not in the matching text: {numbers}", "number")

    if score >= SUPPORTED_AT:
        verdict = "SUPPORTED"
    elif score >= PARTIAL_AT:
        verdict = "PARTIAL"
    else:
        verdict = "UNSUPPORTED"
    known = content(evidence)
    extra = [w for w in dict.fromkeys(words(claim)) if is_content(w) and stem(w) not in known]
    return result(verdict, evidence, f"not in the evidence: {', '.join(extra)}" if extra else "")


def check(reference, answer, required_facts=()):
    """Verdict for each claim in `answer`, plus the required facts it never mentions."""
    source = sentences(reference)
    claims = [check_claim(s, source) for s in sentences(answer) if content(s)]
    said = content(answer)
    return Report(claims, [fact for fact in required_facts if not content(fact) <= said])


def load_cases():
    """Yield (case, report) for every example in cases/."""
    for path in sorted(CASES_DIR.glob("*.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        reference = (CASES_DIR / case["reference"]).read_text(encoding="utf-8")
        yield case, check(reference, case["answer"], case.get("required_facts", []))


def render(report):
    lines = []
    for c in report.claims:
        lines.append(f"[{c.verdict} {c.score:.2f}] {c.claim}")
        if c.evidence:
            label = "closest" if c.verdict == "UNSUPPORTED" else "evidence"
            lines.append(f"    {label}: {c.evidence}")
        if c.reason:
            lines.append(f"    why: {c.reason}")
    lines += [f"[MISSING] required fact not in the answer: {f}" for f in report.missing_facts]
    supported = sum(c.verdict == "SUPPORTED" for c in report.claims)
    lines.append(f"{supported} of {len(report.claims)} claims supported")
    return "\n".join(lines)


def demo():
    mismatches = 0
    for case, report in load_cases():
        ok = (
            [c.verdict for c in report.claims] == case["expected"]
            and report.missing_facts == case.get("expected_missing", [])
        )
        mismatches += not ok
        print(f"\n=== {case['name']}: {'as expected' if ok else 'MISMATCH'} ===")
        print(render(report))
    return 1 if mismatches else 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Check which claims in an answer a reference document supports."
    )
    parser.add_argument("reference", nargs="?", help="reference file, or the text itself")
    parser.add_argument("answer", nargs="?", help="answer file, or the text itself")
    parser.add_argument("--require", action="append", default=[], metavar="FACT",
                        help="a fact the answer must mention (repeatable)")
    parser.add_argument("--json", action="store_true", help="print JSON")
    parser.add_argument("--demo", action="store_true", help="run the example cases")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(errors="replace")  # a Windows pipe cannot encode every character

    if args.demo:
        return demo()
    if args.reference is None or args.answer is None:
        parser.error("give a reference and an answer, or use --demo")

    def read(value):
        if os.path.isfile(value):
            return Path(value).read_text(encoding="utf-8-sig")
        if value.endswith((".txt", ".md")):  # a mistyped path, not a document
            parser.error(f"file not found: {value}")
        return value

    report = check(read(args.reference), read(args.answer), args.require)
    print(json.dumps(asdict(report), indent=2) if args.json else render(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
