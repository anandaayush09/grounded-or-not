# Grounded or not

Give it a reference document and an AI answer. It says, claim by claim, what the document supports.

Python standard library only, nothing to install (tested on 3.12). From this folder:

```
python grounded.py --demo     # run the six example cases
python -m unittest            # run the tests
python evaluate.py            # measure the error rate
```

Check your own text (each argument is a file path or the text itself):

```
python grounded.py cases/policy.txt "You can return items within 60 days." --require "original receipt"
```

```
[CONTRADICTED 0.75] You can return items within 60 days.
    evidence: Items can be returned within 30 days of delivery with the original receipt.
    why: claim says 60 days, reference says 30 days
[MISSING] required fact not in the answer: original receipt
0 of 1 claims supported
```

Add `--json` for machine-readable output, or call `check(reference, answer, required_facts)` from Python.

## How it works

1. Each sentence (or bullet, or `;` part) of the answer is one claim.
2. Words are normalised: lowercase, `thirty` to `30`, filler words dropped, endings trimmed so `returned` matches `returns`.
3. The evidence is the reference sentence, or pair of neighbouring sentences, that contains the most of the claim's words. That share is the score.
4. Two guards catch near-misses that score high but are wrong: a **changed number** (60 days vs 30 days) and a **flipped negation** (refundable vs non-refundable).

| Verdict | Meaning |
|---|---|
| `SUPPORTED` | score 0.8 or more, and no guard fired |
| `PARTIAL` | score 0.5 to 0.8: part of the claim is not in the evidence |
| `UNSUPPORTED` | score under 0.5, or a number the evidence does not give |
| `CONTRADICTED` | a guard fired |
| `OFF_TOPIC` | the claim shares no words with the whole reference |

`--require` lists facts the answer must mention. Any it leaves out is reported as `MISSING`.

## The cases

All six use one made-up returns policy, [cases/policy.txt](cases/policy.txt). Each JSON file holds the answer and the verdicts I expect.

| Case | What the answer does | Verdicts |
|---|---|---|
| [supported](cases/1_supported.json) | restates the policy | 3 supported |
| [unsupported](cases/2_unsupported.json) | invents perks | 2 unsupported |
| [in between](cases/3_in_between.json) | one true claim, one half true, one invented | supported, partial, unsupported |
| [contradicts](cases/4_contradicts.json) | changes a number, flips a rule | 2 contradicted |
| [off topic](cases/5_off_topic.json) | talks about coffee and Wi-Fi | 2 off topic |
| [missing fact](cases/6_missing_fact.json) | true, but drops the receipt condition | supported, 1 missing |

The thresholds were set with these cases in view, so passing them shows the code does what I intended, not that it is accurate on new answers.

## Measuring it

Six passing cases say little about how often the checker is wrong, so there are 60 more labelled answers: 40 in [eval/dev.jsonl](eval/dev.jsonl) to choose fixes from, and 20 in [eval/holdout.jsonl](eval/holdout.jsonl) only to measure. They are made-up answers, written and labelled alongside the rules, not real customer logs, and the dev set deliberately includes failures I already knew about. The labels were committed before the checker was run on them.

| | Wrong verdicts, before | after | False passes, before | after |
|---|---|---|---|---|
| dev (40) | 18 (45%) | 14 (35%) | 4 | 3 |
| holdout (20) | 13 (65%) | 12 (60%) | 0 | 0 |

A false pass is a wrong answer marked supported. Before the fix, the dev mistakes by cause were: word-overlap score 9, off-topic cutoff 5, negation rule 2, number rule 2.

What I changed:
- **Off topic** now means not one word is shared (it was under 25%). Invented policy claims were being filed as off topic.
- **Numbers** must match with their unit, so 5am no longer matches 5pm.

What I tried and rejected:
- Lowering the pass mark from 0.8 to 0.65 also fixed three mistakes, but it makes passing easier, which is the risky direction.
- Requiring every word cut false passes on dev from 4 to 1, but failed five more true answers.

The biggest group, word overlap, is mostly still there: I found no rule change that shrank it safely. The holdout moved by one answer, too little to call an improvement. It passed only 2 of the 9 true answers there, so anything not marked supported still needs a person.

## Where it gets it wrong

It matches words, not meaning. These are real outputs. The first two are pinned as expected failures in the tests.

| Answer | It says | Why that is wrong |
|---|---|---|
| "You have a month to send things back." | off topic | a fair paraphrase with no shared words |
| "Shipping fees are refunded when the item arrives defective." | contradicted | true: it is the `unless` exception |
| "Items cannot be returned after 30 days." | contradicted | a true restatement with a negation |
| "Return items within 30 days of purchase with the original receipt." | supported | the policy counts from delivery, not purchase |
| "Refunds take 6 business days." | contradicted | 6 is inside "5-7"; ranges are not understood |
| "No receipt is needed." | partial | it goes against the policy |
| "Every purchase comes with a two-year warranty." | off topic | on topic but invented, so it should be unsupported |

Also: a greeting or "Anything else I can help with?" is judged as a claim, a sentence holding two facts gets one verdict, and `--require` only checks that the words appear, so "no receipt is needed" counts as mentioning the receipt.

Trying inputs outside the cases turned up one bug I did fix: "No problem, you can return items within 30 days" came out contradicted, because the polite "no" counted as a negation.

## One thing I'd change

Replace the word-overlap score with an entailment (NLI) model: for each claim, retrieve the closest few reference sentences and ask the model whether they entail it, contradict it or neither. That targets the paraphrase, exception and "purchase" versus "delivery" failures, which no threshold tuning will. I would keep the number check as a hard rule, and replace my made-up labelled answers with real ones from support logs. The measure I would watch is wrong answers marked supported, because that is the costly mistake for a support team.
