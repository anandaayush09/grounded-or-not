import subprocess
import sys
import unittest
from pathlib import Path

from evaluate import evaluate
from grounded import CASES_DIR, check, load_cases, sentences

POLICY = (CASES_DIR / "policy.txt").read_text(encoding="utf-8")


def verdicts(answer):
    return [c.verdict for c in check(POLICY, answer).claims]


class ExampleCases(unittest.TestCase):
    def test_every_case_gets_its_expected_verdicts(self):
        cases = list(load_cases())
        self.assertGreaterEqual(len(cases), 3)
        for case, report in cases:
            with self.subTest(case["name"]):
                self.assertEqual([c.verdict for c in report.claims], case["expected"])
                self.assertEqual(report.missing_facts, case.get("expected_missing", []))


class Behaviour(unittest.TestCase):
    def test_changed_number_is_a_contradiction(self):
        self.assertEqual(verdicts("You can return items within 45 days."), ["CONTRADICTED"])

    def test_number_words_match_digits(self):
        self.assertEqual(
            verdicts("Items can be returned within thirty days of delivery with the original receipt."),
            ["SUPPORTED"],
        )

    def test_flipped_negation_is_a_contradiction(self):
        self.assertEqual(verdicts("Gift cards are refundable."), ["CONTRADICTED"])

    def test_polite_no_problem_is_not_a_negation(self):
        self.assertEqual(verdicts("No problem, you can return items within 30 days."), ["SUPPORTED"])

    def test_number_the_reference_never_gives_is_not_supported(self):
        self.assertEqual(verdicts("You can return up to 3 items within 30 days."), ["UNSUPPORTED"])

    def test_swapped_hours_are_a_contradiction(self):
        self.assertEqual(
            verdicts("Support is available by chat Monday to Friday, 5am to 9pm."), ["CONTRADICTED"]
        )

    def test_one_shared_word_is_unsupported_not_off_topic(self):
        self.assertEqual(verdicts("Exchanges can be made at any of our physical stores."), ["UNSUPPORTED"])

    def test_error_rate_on_the_dev_set_does_not_get_worse(self):
        _, mistakes = evaluate("dev")
        self.assertLessEqual(len(mistakes), 14)
        self.assertLessEqual(sum(got.verdict == "SUPPORTED" for _, got, _ in mistakes), 3)

    def test_splits_sentences_bullets_and_semicolons(self):
        self.assertEqual(
            sentences("- One. Two; three\n2. Four? v1.5 stays"),
            ["One.", "Two;", "three", "Four?", "v1.5 stays"],
        )

    def test_empty_inputs_do_not_crash(self):
        self.assertEqual(check(POLICY, "").claims, [])
        self.assertEqual(check("", "Gift cards are refundable.").claims[0].verdict, "OFF_TOPIC")

    def test_demo_command_runs(self):
        root = Path(__file__).parent.parent
        run = subprocess.run([sys.executable, "grounded.py", "--demo"], cwd=root, capture_output=True)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)


class KnownFailures(unittest.TestCase):
    """What the checker gets wrong today. Each test asserts the CORRECT behaviour."""

    @unittest.expectedFailure
    def test_paraphrase_is_missed(self):
        self.assertEqual(verdicts("You have a month to send things back."), ["SUPPORTED"])

    @unittest.expectedFailure
    def test_true_claim_about_an_exception_looks_contradicted(self):
        self.assertEqual(
            verdicts("Shipping fees are refunded when the item arrives defective."), ["SUPPORTED"]
        )


if __name__ == "__main__":
    unittest.main()
