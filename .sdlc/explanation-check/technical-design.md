# Explanation check — technical design

Status: Ready for approval · Spec: [feature-spec.md](feature-spec.md) · Date: 2026-12-07

## TL;DR

When the model submits an answer, the harness already checks that the headline number came from a cited query. This design adds the same check for every figure written in the answer's text and caveats. A new module, `harness/answer_figures.py`, reads figures out of text and says which ones no cited query backs. The loop reports headline and text problems in one rejection. The system prompt and the `submit_answer` tool description state the rule. Scorecards record that the text was checked. No new dependency; about 180 lines of code and 45 tests.

## MVP scope

In: R-001 to R-010. Out: claims that are not figures, an LLM judge, exempting numbers restated from the question, any change to golden questions or to what a pass means, timeouts or retry.

## Decision log

Arbiter (sonnet), 2026-12-07: D2 to D8 inside; D1 edge (a new module in no goal's module list, to be approved with this design). The user answered Q-A to Q-E in the spec.

| # | Decision | Why |
|---|---|---|
| D1 | **New module `harness/answer_figures.py`** owns the figure rules: `figures_in(text)` returns the figures a text states (R-001) with the skipped ones left out (R-002); `unbacked_figures(texts, results)` returns, as written, the figures no cited result matches (R-003, R-004). `harness/checks.py` is not restructured; the new module imports `numbers_in` and `EVIDENCE_TOLERANCE` from it. | One concept per module. The rules are about 120 lines and would more than double `checks.py`, mixing text parsing with SQL lints. Named here so it is approved with the design, not found afterwards. |
| D2 | **Order in `_submit`** (`harness/loop.py`): argument names; headline is a number; `answer` is text and `caveats` is a list of text, else a rejection; cited ids are valid. Then the headline evidence check and the text check are both run, and **one** rejection reports whichever failed. The headline sentence keeps today's wording. | R-006: a wrong headline and an unbacked figure should cost one attempt, not two. The type check keeps the text check from ever raising (contract I-7). |
| D3 | `RunResult` gains `text_rejections`: the number of rejections that named a figure. A rejection naming both a headline problem and figures counts once in `rejected_answers` and once in `text_rejections`. | R-008. |
| D4 | `SYSTEM_PROMPT` gains rule 6 and the `submit_answer` descriptions change exactly as [prompt.md](prompt.md) gives them. Schemas and every other prompt line are unchanged. | R-007, Q-E. The contract makes any other prompt change a hard stop. |
| D5 | `setup_record` gains `answer_checks: ["headline_value", "answer_text"]`. `RunRow` gains `text_rejections`. `schema_version` stays 1 and `graded_on` stays `headline_value`. | R-008, Q-C: a pass still means the headline number matched. |
| D6 | `compare` reads a scorecard with no `answer_checks` as `["headline_value"]`. A difference between the two sides is a notice, never a refusal. `text_rejections` is not added to the comparison table in this feature. `harness/compare_read.py` does not require the new fields, so every existing scorecard still loads. | R-009. |
| D7 | The 24 example answers in `golden-data.json` drive one parametrised test against the real functions, with query results built from the test warehouse. The test reads the file from `.sdlc/explanation-check/`, so there is one copy of the data. | R-005: the main risk is a false rejection, and these cases are the guard. |
| D8 | README gains a paragraph on the rule and names the module in the layer table. Only `re` and `decimal` from the standard library are used. | R-010. |

## How it works

```mermaid
flowchart TD
    A[submit_answer] --> B{argument names, headline is a number,<br/>answer and caveats are text, cited ids valid}
    B -- no --> R1[rejected: that one problem, as today]
    B -- yes --> C[headline in a cited result?]
    B -- yes --> D[unbacked_figures answer + caveats, cited results]
    C --> E{either failed?}
    D --> E
    E -- no --> OK[answer accepted]
    E -- yes --> R2[one rejection: headline sentence and/or the figures,<br/>counts toward the submit budget]
```

*Caption: the two evidence checks run together and are reported together.*

### Reading a figure (`figures_in`)

One regular expression finds each run of digits with its separators and decimals and what is attached: a leading currency sign or minus, a trailing `%` or `percent`, a magnitude (`k`, `m`, `bn`, `thousand`, `million`, `billion`). For each match the function decides, in this order:

1. **Skip** if it is inside backticks, touches a letter, `_` or `#` (other than a unit above), or is part of a digit date.
2. **Skip** if it is a plain whole number from 0 to 100, or a plain year from 1900 to 2100. "Plain" means no `%`, currency sign, decimal point or magnitude.
3. Otherwise **keep** it as a figure: its value, the text as written, whether it is a percentage, and the place value of its last significant digit (so `623,000` is known to be rounded to thousands and `36%` to units).

### Matching a figure (`unbacked_figures`)

A figure is backed when some numeric cell of some cited result matches, comparing sizes without sign:

- the two are within 0.5% of each other (the existing `EVIDENCE_TOLERANCE`), or
- the cell, rounded to the figure's last significant digit, equals the figure.

A percentage is tried as written and divided by 100. Anything unmatched is returned as written, in the order it appears, without repeats.

### The rejection message

`Answer rejected: ` followed by the headline sentence if the headline failed, then, if figures failed: the figures (up to 5, each cut to 24 characters, then `and N more`), the cited ids, and how to fix it. Wording as in prompt.md.

## Changes by layer

| File | Change |
|---|---|
| `harness/answer_figures.py` (new, about 120 lines) | `figures_in`, `unbacked_figures` and small helpers: the pattern, the skip rules, the rounding match. |
| `harness/loop.py` (172 → about 200 lines) | `_submit` order per D2; a helper that builds the combined reason; `RunResult.text_rejections`; `SYSTEM_PROMPT` rule 6. |
| `harness/tools.py` | `submit_answer` descriptions per prompt.md. Schemas unchanged. |
| `harness/scorecard.py` | `answer_checks` in `setup_record`; `text_rejections` on `RunRow`. |
| `harness/evals.py` | `grade_one` copies `text_rejections` into the row. |
| `harness/compare.py` | The notices compare `answer_checks`, reading a missing one as headline only. |
| `README.md` | The rule in one paragraph; the layer table's Verification row names the new module. |
| `tests/test_answer_figures.py` (new), `tests/test_loop.py`, `tests/test_eval_scorecard.py`, `tests/test_compare.py` | See Testing. |

`harness/checks.py`, `harness/compare_read.py` and `harness/compare_text.py` are not changed. Every file stays under 300 lines; if `loop.py` would pass about 280, the build stops and reports instead of moving code.

## Security, reliability, performance

- **Never raises**: text that is not a string is a rejection with a reason; the pattern has no nested repetition, so a long answer cannot make it slow.
- **False rejections** are the main risk: a correct answer sent back costs steps and can fail a run. Guards: the 15 accept cases, the skip rules, rounding, and the user's real-model run with a target of zero false text rejections.
- **Blind spots, by decision**: plain whole numbers up to 100 and years are not checked, so "12 orders" passes unverified. Numbers written as words are not read.
- **Budget**: a text rejection counts toward `max_submit_attempts` like any other. A model that keeps doing arithmetic in its head now fails where it passed before; that is the intended change in behaviour and shows as `text_rejections` in the scorecard.
- **No secrets involved**.

## Testing

| Test | Covers |
|---|---|
| Each of the 24 golden cases through the real functions: 15 accepted with no rejection, 9 rejected naming the expected figures | R-001 to R-005 |
| `figures_in` unit cases: each form read (separators, decimals, `%`, currency, magnitudes, minus, ranges) and each skip rule | R-001, R-002 |
| Matching unit cases: tolerance, rounding to the written digit, sign, percentage as written and divided by 100 | R-003 |
| Loop, scripted model: a text-only rejection; a combined headline and text rejection in one message; the budget ending a run on text rejections; counters | R-006, D2, D3 |
| Loop: `answer` or a caveat that is not text is rejected, the run does not crash | I-7 |
| The prompt and tool descriptions hold the exact text of prompt.md; schemas unchanged | R-007 |
| Scorecard from a scripted eval: `answer_checks`, `text_rejections`, `graded_on` and `schema_version` unchanged | R-008 |
| Compare: old scorecard without `answer_checks` against a new one gives a notice and a comparison; two new ones give no notice | R-009 |
| Every existing test passes with no assertion changed | R-005 |

All offline. The real-model check is the user's: the eval with three repeats before and after the change, then `harness compare`.

## Rollout

Local tool. Existing scorecards stay readable and comparable, with a notice. The prompt changes for every profile from the first run after the merge.

## Source control

| Repo | Branch | Base | Created at |
|---|---|---|---|
| data-agent-harness | feature/explanation-check | main | 2026-12-07 |

## Stacks in scope

backend (Python, pytest).

## Amendment approved at the plan gate (2026-12-07, user: "Yes, start T-001")

- **A1, amends D7**: the 24 golden cases get their cited query results built by hand from the result rows stored in `golden-data.json`, not from the test warehouse; one guard test checks that the key figures in those rows still match the test warehouse. Why: the golden SQL holds placeholders in 20 of 24 cases and cannot be run.

## Amendment approved at the T-001 checkpoint (2026-12-07, user: "Yes, add and start")

- **A2, amends R-003(b) and "Matching a figure"**: the rounding rule applies only when the cell is also within 5% of the figure, measured the same way as the 0.5% rule (the difference over the larger of the two sizes). Why: as first approved, rounding at the figure's top digit accepted `100%` for a cited 86.66, `about 400k` for 352,000 and `1,000` for 1,499. The 15 accept cases must still pass; if one breaks, the build stops and reports.

## Amendment approved at the T-002 checkpoint (2026-12-07, user: "Yes, start T-003")

- **A3, extends T-003 and D2**: `evidence_query_ids` that is not a list of text is a rejected answer with today's "Cite query ids" sentence, not an exception. T-003 may touch `harness/loop.py` and `tests/test_loop.py` for this one form check. Why: the loop raised on such input before this feature, and I-7 says the check never raises.

## Review fix round (2026-12-07, user: "Yes, start fixes")

Findings are in review.md. Approved by the user as recommended:

- **A4, amends R-003 and A2 (finding M-1)**: a figure also passes when it equals a cited cell as the harness showed it to the model, which is the cell rounded to 2 decimals (`harness/tools.py`, the run_sql preview), compared exactly; a percentage is tried as written and divided by 100, as elsewhere. Why: the 5% condition rejected `0.01` and `1%` for a cell of 0.012 that the model was shown as 0.01. New golden accept cases cover it.
- **A5, amends R-002 (finding m-1)**: a number from 1900 to 2100 is skipped as a year only when written without a thousands separator; `2,050` is checked.
- **A6, amends R-001 (findings m-2, m-5)**: magnitudes `B` and `mn` are read like `bn` and `m`; a `US$` or `EUR` prefix does not hide the figure after it; `.5 million` is read as 0.5 million; a no-break space or thin space between digit groups is a thousands separator. Not supported, and said so in the README: a spaced magnitude letter (`1.2 M`), European (`1.234,5`) and Indian (`1,23,456`) formats, a plain space as a separator.
- **A7, amends prompt.md (finding m-4)**: rule 6 says "You may round it to within 5%" and the rejection says "(rounding to within 5% is fine)". No other prompt or tool text changes; the `submit_answer` description keeps "rounding is fine".
- **Finding m-3**: duplicates are found through a set and the cited cells are collected once per check.
- **Notes**: R-006's "checked in its text form" is superseded by D2 (a non-text answer is rejected); the `loop.py` module docstring names the text check; the cited results are looked up once per submit. Left, as already on main: a headline beyond float range, and unknown ids echoed in full.
