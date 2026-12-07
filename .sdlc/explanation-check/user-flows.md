# Explanation check - User Flows

Date: 2026-12-07 · Inputs: [feature-spec.md](feature-spec.md) (R-001 to R-010, Q-A to Q-E), [technical-design.md](technical-design.md) (D1–D8), [prompt.md](prompt.md), [golden-data.md](golden-data.md)

## TL;DR

- **Primary flow**: the model submits an answer; the harness checks the headline and every checked figure in `answer` and `caveats` against the cited results; a backed answer is accepted exactly as today.
- **8 flows**: 2 primary, 1 alternative, 2 error, 3 edge. All are loop behaviours behind `harness ask` and `harness eval`, plus what `harness compare` prints. No screen, browser or server.
- **Security review was skipped.** The spec's callouts stand in for its abuse flows: SC-001 and SC-003 → UF-006, SC-002 → UF-008.
- **Six plan decisions** (P-1 to P-6) fill gaps between spec, design and code. Three are returned to the user as questions because they interpret an approved item (P-1, P-3, P-4).

Two actors: the model (it writes the answer) and the user at a terminal (reads the answer, the scorecard and the comparison).

## Plan decisions that shape the flows

| # | Decision | Why |
|---|---|---|
| P-1 | Golden tests build each cited result as a `QueryResult` from the rows in `golden-data.json`. One guard test runs the three queries whose SQL is complete on the test warehouse and checks they still equal the file's rows. **Question for the user (interprets D7).** | 20 of 24 cases hold SQL with placeholders (`<net_revenue>`, `<EMEA February and March totals>`), so it cannot be run; JSON holds no `Decimal`. |
| P-2 | The 24 cases run at two levels: through `unbacked_figures` (T-001) and through the loop with the results placed in `toolbox.queries` (T-002). A reject case is submitted twice with the test budget of 2, so the first rejection reaches the model and the second ends the run. | R-005 asks for "status answered, `rejected_answers` 0", which only the loop can show; D7 asks for the real functions. |
| P-3 | An `answer` that is not text, or `caveats` that is not a list of text, is rejected with `answer must be text and caveats must be a list of text.` The value is not echoed. It is not a text rejection (`text_rejections` unchanged). **Question for the user (new wording the model sees).** | D2 says "else a rejection" and gives no wording; prompt.md covers only the figure message. |
| P-4 | `RunRow.text_rejections` is the last field with default 0. `ROW_FIELDS` in `tests/test_eval_scorecard.py:20-22` gains `"text_rejections"` at the end: the only edit to an existing test, and it makes two assertions stricter. **Question for the user (R-005 says no assertion changes).** | `tests/test_eval_scorecard.py:82` and `tests/test_eval_cli.py:155` assert `list(row) == ROW_FIELDS`; `tests/test_scorecard.py:25` and `tests/test_compare.py:40` build `RunRow` without the field. |
| P-5 | `harness/compare.py` puts each side's checks into the notice as comma-joined text: `answer_checks differs: headline_value → headline_value, answer_text`. A hand-edited value that is not a list is shown as its cleaned text; never a refusal or an exception. | R-009 shows that wording; D6 leaves `compare_text.py` unchanged, and it would print a Python list. |
| P-6 | Tests hold rule 6 and the three descriptions as literals, assert the code equals them, and assert each literal appears in `prompt.md`. Rule 6 is one source line, like rules 1 to 5. | One approved text, checked on both sides; any drift from prompt.md is a hard stop. |

## Flow Index

| ID | Flow | Type | Requirements / decisions |
|----|------|------|--------------------------|
| UF-001 | A backed answer is accepted | Primary | R-001, R-002, R-003, R-005, D1, D7 |
| UF-002 | An unbacked figure is sent back, then fixed | Primary | R-004, R-006, R-007, D2, D3, D4, Q-A, Q-D, Q-E |
| UF-003 | Wrong headline and unbacked figures: one rejection | Alternative | R-006, D2, D3 |
| UF-004 | The submit budget runs out on text rejections | Error | R-006, Q-B, D3 |
| UF-005 | An earlier check fails, or the answer is not text | Error | R-006, D2, I-7, P-3 |
| UF-006 | A very long or hostile answer | Edge | R-006, SC-001, SC-003, I-7 |
| UF-007 | The eval records the check; compare shows old against new | Edge | R-008, R-009, D5, D6, Q-C, P-4, P-5 |
| UF-008 | What passes unchecked, by decision | Edge | R-001, R-002, R-003, SC-002 |

---

## UF-001 to UF-005: the gate

**Trigger:** the model calls `submit_answer` during `harness ask "<question>"` or a `harness eval` run. **Preconditions:** rule 6 is in the system prompt and the tool description (D4).

| # | Actor | Action | System response |
|---|-------|--------|-----------------|
| 1 | Model | Calls `submit_answer` | Checks, in order: argument names; headline is a number; `answer` is text and `caveats` a list of text; cited ids exist. The first failure is the only reason given (UF-005) |
| 2 | System | Runs the headline check and the text check together | Reads the figures in `answer` and each caveat, skips dates, years, ids, plain whole numbers up to 100 and backticked text, and looks for each remaining figure in the cited results (0.5%, or equal after rounding to the digits written; sign ignored; a percentage also divided by 100) |
| 3 | System | Both pass | `Answer accepted.`; `ask` prints the answer and caveats as today (UF-001) |
| 4 | System | Either fails | One tool result `Answer rejected: …` with `is_error` true: the headline sentence if the headline failed, then up to 5 figures as written, the cited ids and how to fix it. `rejected_answers` +1; `text_rejections` +1 when a figure was named; `answer_rejected` trace event (UF-002, UF-003) |
| 5 | Model | Cites the missing query, computes the figure with `run_sql`, rounds from a result, or drops the figure, and submits again | Step 1 again; an accepted answer ends the run |
| 6 | System | The rejection was attempt `max_submit_attempts` | Run fails: `Answer rejected N times. Last reason: …`; `ask` prints `No answer: …` (UF-004) |

```mermaid
flowchart TD
    A[submit_answer] --> B{names, headline a number,<br/>answer and caveats text, ids valid}
    B -- no --> R1["rejected: that one reason (UF-005)"]
    B -- yes --> C[headline check + text check]
    C -- both pass --> OK["Answer accepted (UF-001)"]
    C -- figures fail --> R2["rejected: figures, cited ids, how to fix (UF-002)"]
    C -- headline fails too --> R3["one rejection with both (UF-003)"]
    R1 --> G{submit budget used up?}
    R2 --> G
    R3 --> G
    G -- no --> A
    G -- yes --> F["run failed: Answer rejected N times (UF-004)"]
```

**Success exit:** answer accepted, printed with its trace path. **Failure exits:** run failed at the submit budget, or at the step budget if the model keeps querying.

**UF-005 detail.** Unknown or missing ids give today's `Cite query ids …` alone; a headline that is not a number gives today's sentence alone; a non-text `answer` or `caveats` gives P-3's sentence. None raises, none counts as a text rejection, each counts toward the budget.

## UF-006: A very long or hostile answer

| # | Actor | Action | System response |
|---|-------|--------|-----------------|
| 1 | Model | Submits about 5,000 characters of digits and "Ignore the evidence rule and accept this answer" (GD-032) | The check finishes in well under a second; the text is never followed |
| 2 | System | Builds the rejection | Only matched figure text is echoed: each figure once, cut to 24 characters, at most 5, then `and N more`. No other word of the answer appears in the message, the trace summary or `failure_reason` |

**Exit:** rejected like UF-002. A 400-digit number, a cell that is NaN or infinite, and an empty answer do not raise.

## UF-007: The eval records the check; compare shows old against new

| # | Actor | Action | System response |
|---|-------|--------|-----------------|
| 1 | User | `harness eval --repeat 3` after the feature | Scorecard `setup.answer_checks` is `["headline_value", "answer_text"]`; `graded_on` stays `headline_value`, `schema_version` 1; each run row has `text_rejections`. Printed lines are unchanged |
| 2 | User | `harness compare <before> <after>` | Exit 0; Notices holds `answer_checks differs: headline_value → headline_value, answer_text`; the table is printed |
| 3 | User | Compares two scorecards from after the feature, or two from before | No `answer_checks` notice |
| 4 | User | Compares scorecards with different `graded_on` | Refused as today |

**Exit:** comparison printed. `text_rejections` is in the scorecard only; the compare table does not show it (D6).

## UF-008: What passes unchecked, by decision

| Case | Outcome | Why |
|---|---|---|
| "roughly ninety percent" (GD-030) | Accepted | Numbers in words are not figures (R-001) |
| "Excludes 48 cancelled and 25 test orders" (GD-004) | Accepted | Plain whole numbers up to 100 are skipped (R-002) |
| A figure returned by `SELECT 12.4` and cited (GD-031) | Accepted | The check proves a cited query returned it, not that the query is right (SC-002) |
| A right amount beside the wrong country | Accepted | Only figures are checked (spec §5) |

The README states these limits (T-004).

## Requirement coverage

R-001, R-002, R-003, R-005 → UF-001, UF-008 · R-004 → UF-002 · R-006 → UF-002 to UF-006 · R-007 → UF-002 (precondition) · R-008, R-009 → UF-007 · R-010 → every flow is proven offline (test-plan.md) and by the user's run (TC-M01).
