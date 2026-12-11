"""Measure the checker against hand-labelled answers and sort its mistakes by cause.

    python evaluate.py         # totals for both sets, each mistake for dev
    python evaluate.py --all   # also list the holdout mistakes

Labelling rules, applied to each claim in eval/ before the checker saw it:
  SUPPORTED     everything stated is in the policy or follows directly from it
  PARTIAL       part is in the policy, the rest is not, and nothing conflicts
  UNSUPPORTED   about the policy's subject, but the policy does not say it
  CONTRADICTED  conflicts with the policy
  OFF_TOPIC     nothing to check against this policy, greetings included
"evidence" lists the policy lines (counted from 1) that settle the claim.

Fixes are chosen from the dev mistakes only. The holdout just measures.
"""

import json
import sys
from collections import Counter
from pathlib import Path

from grounded import CASES_DIR, check, sentences

EVAL_DIR = Path(__file__).parent / "eval"
CAUSES = {
    "evidence": "looked at the wrong policy line",
    "off_topic": "off-topic cutoff",
    "number": "number rule",
    "negation": "negation rule",
    "overlap": "word-overlap score",
}


def evaluate(name):
    """Return (rows, mistakes); each mistake is (row, the checker's claim, cause)."""
    policy = (CASES_DIR / "policy.txt").read_text(encoding="utf-8")
    lines = sentences(policy)
    text = (EVAL_DIR / f"{name}.jsonl").read_text(encoding="utf-8")
    rows = [json.loads(line) for line in text.splitlines() if line.strip()]
    mistakes = []
    for row in rows:
        (got,) = check(policy, row["claim"]).claims  # each row is exactly one claim
        if got.verdict == row["gold"]:
            continue
        wanted = [lines[n - 1] for n in row["evidence"]]
        cause = got.rule
        if cause != "off_topic" and wanted and not any(line in got.evidence for line in wanted):
            cause = "evidence"
        mistakes.append((row, got, cause))
    return rows, mistakes


def main():
    sys.stdout.reconfigure(errors="replace")
    for name in ("dev", "holdout"):
        rows, mistakes = evaluate(name)
        passed = sum(got.verdict == "SUPPORTED" for _, got, _ in mistakes)
        print(f"\n=== {name}: {len(mistakes)} of {len(rows)} wrong ({len(mistakes) / len(rows):.0%}), "
              f"{passed} of them wrongly marked SUPPORTED ===")
        if name == "holdout" and "--all" not in sys.argv:
            continue
        for cause, count in Counter(cause for _, _, cause in mistakes).most_common():
            print(f"{count:3}  {CAUSES[cause]}")
        for row, got, cause in sorted(mistakes, key=lambda m: m[2]):
            print(f"  [{cause}] want {row['gold']}, got {got.verdict}: {row['claim']}")


if __name__ == "__main__":
    main()
