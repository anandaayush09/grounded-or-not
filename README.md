# Grounded or not

A support assistant is supposed to answer from the policy. Sometimes it adds things the policy never says, and it sounds just as sure when it does.

This is a small checker for that. Give it the policy and the assistant's answer, and it goes through the answer one claim at a time: is this in the document or not, and which line says so?

## Try it

You only need Python (I used 3.12). There is nothing to install.

```
python grounded.py --demo
```

Or give it your own text. Each argument can be a file or the text itself:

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

Tests run with `python -m unittest`. There is also `--json`, or you can call `check(reference, answer, required_facts)` from Python.

## How it decides

I kept it simple on purpose: no model and no API, so every verdict can be traced back to a rule.

Each sentence of the answer is treated as one claim. The checker finds the part of the policy that shares the most words with it, and scores how much of the claim that covers.

Word overlap alone has an obvious hole: "60 days" and "30 days" look almost identical. So two extra checks run on top of the score, one for a **changed number** and one for a **flipped "not"**.

| Verdict | What it means |
|---|---|
| `SUPPORTED` | at least 80% of the claim is there, and neither check objects |
| `PARTIAL` | between 50% and 80%: part of it isn't in the policy |
| `UNSUPPORTED` | less than 50%, or a number the policy doesn't give |
| `CONTRADICTED` | a number or a "not" disagrees with the policy |
| `OFF_TOPIC` | not a single word in common with the policy |

With `--require` you can also list facts a good answer must mention. Anything left out shows up as `MISSING`.

## Examples

The policy is a made-up one about returns: [cases/policy.txt](cases/policy.txt).

| Case | The answer | Result |
|---|---|---|
| [supported](cases/1_supported.json) | restates the policy | all 3 supported |
| [unsupported](cases/2_unsupported.json) | invents perks | both unsupported |
| [in between](cases/3_in_between.json) | one true, one half true, one invented | supported, partial, unsupported |
| [contradicts](cases/4_contradicts.json) | changes a number, flips a rule | both contradicted |
| [off topic](cases/5_off_topic.json) | talks about coffee and Wi-Fi | both off topic |
| [missing fact](cases/6_missing_fact.json) | true, but leaves out the receipt | supported, 1 missing |

## How often is it wrong?

All six examples pass, but that mostly shows the code does what it was written to do. For a better picture there are 60 more labelled answers in [eval/](eval/):

```
python evaluate.py
```

| | Wrong verdicts | Wrong answers it let through as supported |
|---|---|---|
| 40 answers used to improve it | 14 (35%) | 3 |
| 20 answers held back | 12 (60%) | 0 |

The second row is the more honest one, and it isn't flattering. The checker is strict: it passed only 2 of the 9 true answers in that set, mostly because they were worded differently from the policy. So I'd trust it to point a person at doubtful answers, not to approve answers on its own.

These are invented answers, written and labelled alongside the rules, not real support logs.

One trade-off worth mentioning: lowering the pass mark would have fixed a few of the wrong rejections, but it also makes it easier for a wrong answer to slip through. For a support team that is the worse mistake, so the mark stays at 80%.

## Where it trips up

It matches words, not meaning. These are all real outputs:

| Answer | Verdict | The problem |
|---|---|---|
| "You have a month to send things back." | off topic | fair paraphrase, but no words in common |
| "Shipping fees are refunded when the item arrives defective." | contradicted | true, it's the "unless" exception |
| "Items cannot be returned after 30 days." | contradicted | true, just said with a "not" |
| "Return items within 30 days of purchase with the original receipt." | supported | the policy counts from delivery, not purchase |
| "Refunds take 6 business days." | contradicted | 6 is within "5-7", and it doesn't understand ranges |
| "No receipt is needed." | partial | this goes against the policy |
| "Every purchase comes with a two-year warranty." | off topic | invented, so it should say unsupported |

It also treats greetings as claims, gives a two-part sentence a single verdict, and `--require` only looks for the words, so "no receipt is needed" counts as mentioning the receipt.

## What I'd change next

I'd swap the word matching for a model that reads the claim next to the closest policy lines and says whether they support it, contradict it or neither. That is what the paraphrase, "unless" and "purchase or delivery" mistakes need, and no amount of tuning the current score will get there. I'd keep the number check as a hard rule, and test the whole thing on real answers from support logs.
