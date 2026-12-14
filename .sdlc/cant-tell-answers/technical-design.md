# cant-tell-answers — Technical Design

> Written for the engineer who builds it; readable in 15 minutes. Spec: [`feature-spec.md`](./feature-spec.md) (approved 2026-12-11). Contract: [`goal-contract.yaml`](./goal-contract.yaml) (in force 2026-12-11).

| Field | Value |
|:------|:------|
| **Author / Reviewers** | Claude (Fable 5.2) / the user; arbiter Sonnet |
| **Status** | Approved by the user 2026-12-11 ("Approve both": the design and the I-1 amendment of D-20). Amended after the security review, D-9, D-12 and the tool contract (user, 2026-12-11: "Approve with diffs"). D-12 amended again after T-002 (user, 2026-12-14, relayed by the parent session: "Yes, change D-12 and start T-003") |
| **Feature flag** | None |

## TL;DR

- A sixth tool, `cannot_answer`, ends a run with the new status `cannot_answer`. It takes a reason category from a fixed list of three, an explanation, and optional query ids. `submit_answer` is not touched.
- The explanation goes through the existing figure check with no change to `harness/answer_figures.py`: dates and years already pass, an uncited figure is sent back.
- A golden question is marked `unanswerable = true` in place of `[question.expected]`. Every eval row gets one of five outcomes; the scorecard counts them and sets `graded_on` to `"outcome"`. `schema_version` stays 1 and `compare` is not changed.
- No new module, no new dependency.
- D-20: R-008, R-011 and R-012 force edits to existing assertions; the user amended the contract's I-1 to allow them (2026-12-11).
- O-3 (the Gemini 400) is reported in its own section; nothing in `query_metric` changes.

## MVP Scope

| In the MVP | Deferred (spec section 6) |
|------------|---------------------------|
| `cannot_answer` tool, form checks, figure check on the explanation | The harness proving the claim (for example that a date is outside the data) |
| Third run status; `ask` prints a can't-tell answer with its as-of date | A name as the headline; grading causes and caveats |
| `unanswerable = true`, two new golden questions, five outcomes | Grading the reason category; an `out_of_scope` golden question |
| Scorecard `outcome`, `reason_category`, outcome counts, `graded_on: "outcome"` | Showing outcomes in `compare` |
| README | False-premise questions |

## Decision Log

Each decision was put to the arbiter (Sonnet) against the contract before it reached the user. "Verdict" is its ruling; an *outside* ruling is the user's to decide.

| # | Decision | Chosen | Rejected alternative | Why | Verdict |
|---|----------|--------|----------------------|-----|---------|
| D-1 | Name of the third run status | `"cannot_answer"` | `"declined"` | R-001 already uses it; one word for the tool and the status | inside |
| D-2 | Tool spec | Sixth entry in `TOOL_SPECS`, after `submit_answer`. Constants `CANNOT_ANSWER`, `REASON_CATEGORIES` in `harness/tools.py`. Schema in "Tool contract" below | A `reason` free-text field only | R-001, Q-B | inside |
| D-3 | Form check | `tools.cannot_answer_problem(arguments)` returns one fixed line for any problem of form, naming the three categories. The bad value is not echoed. A blank explanation counts as missing | Reusing `argument_problem`, whose line does not name the categories | R-002; explanation-check SC-001 (nothing of an answer but its figures returns to the model) | inside |
| D-4 | Query ids | `evidence_query_ids` may be absent or empty. An id that is not a stored query is rejected in one line | Requiring a citation, as `submit_answer` does | "There is no cost column" needs no query; R-001 says optional | inside |
| D-5 | Figure check (O-2) | `answer_figures.unbacked_figures([explanation], cited results)`, module unchanged. Its own message literal; `submit_answer`'s literal is untouched | A second, looser check for explanations | R-003; O-2 confirmed below | inside |
| D-6 | Counting a rejection | Counts against the shared `max_submit_attempts`, in `rejected_answers`, and in `text_rejections` when a figure was named. The failure text at the limit is today's | A separate limit | R-002 | inside |
| D-7 | Where the code goes | No new module. `loop.py` gets `_decline` and a `_rejected` helper taken from the tail of `_submit` with no change to behaviour or messages. `loop.py` goes from 239 to about 280 lines | A new `harness/finish.py` | The contract names no new module; the limit of 300 holds | inside |
| D-8 | Accepted can't-tell answer | `result.status = "cannot_answer"`; `result.answer` holds the call's arguments; trace event `cannot_answer_accepted` with category and as-of date; tool result "Answer accepted." | New fields on `RunResult` | Smallest change; readers already branch on `status` | inside |
| D-9 | Two finishes in one turn | A finishing call that arrives after the *other* kind was accepted in the same turn is not processed and gets "An answer was already accepted." After an accepted `cannot_answer`, no later call of that turn is processed, whatever its tool; each gets the same reply, not an error and not counted. The run ends on status `cannot_answer` at the end of that turn (security F-6). This is one new reply a `submit_answer` call can get, and only after an accepted `cannot_answer` in the same turn. Two `submit_answer` calls in one turn behave as today | Last call wins | A number must not be replaced by a can't-tell answer, or the reverse, inside one turn; I-4 | edge |
| D-10 | Prompt | `prompt.md` as drafted is final. `loop.SYSTEM_PROMPT` equals it; the snapshot test pins this feature's `prompt.md`; the tool-list snapshot gains the sixth tool | — | R-005 | inside |
| D-11 | Two other texts the model sees | `NUDGE` becomes "You stopped without finishing. Continue with tools, or finish with submit_answer (with your evidence) or cannot_answer." The unknown-tool line lists `cannot_answer`. Both are recorded in `prompt.md`. Failure reasons stay | Leaving the nudge naming only `submit_answer` | A stalled model on an unanswerable question would be pushed towards a number | inside |
| D-12 | `ask` | `app.ask` stamps an accepted can't-tell answer after the loop: the explanation gets " As of YYYY-MM-DD." and `answer["as_of"]` is set; no free-SQL caveat. `_print_result` prints `Can't tell (<category>): <explanation>` and an Evidence line when ids were cited. The explanation is printed through `compare_read.clean(text, limit=600)`, so a non-printable character shows as `?` and a longer text is cut with `…`; the answer and the trace keep the full text (security F-1). The cut applies to the model's text only: the " As of YYYY-MM-DD." ending is printed after it, so a long explanation still shows its date (amended 2026-12-14, found in T-002). Exit code 0 | Printing it under "No answer" | R-006, Q-H | inside |
| D-13 | TOML mark | `unanswerable = true` on the question, in place of `[question.expected]`; no `tolerance` needed. `evals.check_questions` runs before the lake lookup and the claim: both, neither, or a mark that is not true/false raises `EvalSetupError` (one line, exit 1, no file). `unanswerable = false` counts as not marked | `[question.expected] finish = "cannot_answer"` | R-007 says "in place of"; one boolean is hard to get wrong | inside |
| D-14 | New question ids | `emea-profit-march`, `revenue-dec-2025`, both `as_of = "2026-05-14"` | — | R-008 | inside |
| D-15 | Grading | `evals.outcome_of` returns one of five outcomes. For an unanswerable question no expected value is computed: `expected` is null, `headline_value` is the number given or null. `passed` is true for `correct` and `declined_rightly` only | — | R-009, R-010, N-1 | inside |
| D-16 | Row and summary | `RunRow` gains `outcome: str = ""` and `reason_category: str = ""`, placed after `text_rejections` and before `model_retries`, so the existing test that pins the last two fields holds. `OUTCOMES` lives in `harness/scorecard.py`. `_tally` gains `"outcomes"` with a count for each of the five, zeros included, so overall and per-question both carry it. The explanation is never written | A separate `outcomes` block beside `failure_reasons` only | R-011, N-3 | inside, after the arbiter's fix (field order) |
| D-17 | `schema_version` | Stays 1. Only fields and keys with defaults are added, as `text_rejections` and `model_retries` were. `compare_read` accepts any type for `expected` and ignores unknown keys, and `compare._same_expected(None, None)` is true | Version 2 | A version change would force a change to `compare_read` (I-9) | inside |
| D-18 | `graded_on` | `"outcome"`. `answer_checks` unchanged | `"headline_value_or_cannot_answer"` | R-011; `compare` then refuses old against new with its existing line | inside |
| D-19 | Printed eval row | The outcome follows the repeat count. An unanswerable row prints `expected can't tell`; a declined run prints `got can't tell (<category>)`. One last line prints the five counts | Outcome only on rows that did not pass | R-012 says every row | inside |
| D-20 | Existing assertions R-008, R-011 and R-012 force to change | Edit each to the new value; none is loosened or deleted. List in "Existing assertions" below | Keeping `graded_on` or the row line as today, which breaks R-011 or R-012 | I-1 excepts only the prompt and tool-list snapshots | outside; the user approved the I-1 amendment 2026-12-11 ("Approve both") |
| D-21 | O-3, the Gemini 400 | Report only. No change to `query_metric` | Rewriting `where` now | The task forbids it without the user's OK; the cause is not proven | inside |
| D-22 | Guard test for the two marks | Offline: no curated column or metric name contains cost, profit or margin; a `net_revenue` request for December 2025 as of 2026-05-14 is refused | Trusting the marks | A later column or an earlier start date would silently make a mark wrong | inside |
| D-23 | Docs | README only: the tools and eval sections (R-014) and its architecture table row that says evals are graded on the headline number (`README.md:203`). `docs/architecture.md` has no such line and is not touched. No ADR: the scorecard change is additive | Editing `docs/architecture.md` | G-5 names README only | edge; corrected to README only |
| D-24 | Committing these records | Left uncommitted until the user says so | Committing under SA-1 | SA-1 covers finished tasks, amendments and review fixes only | inside |

**Open questions**

| # | Question | Owner | Blocks |
|---|----------|-------|--------|
| O-1 | Reference wording for GD-101 and GD-102 | the user | Nothing in the build; the eval plan's reference answers |
| O-3 | What the Gemini 400 actually said | the user (their run, their terminal) | The real-model run only |

## O-2: what the figure check reads (confirmed by running `figures_in`)

| Explanation text | Figures read |
|---|---|
| "The data starts on 2026-01-01." | none |
| "There is no data for December 2025; the data starts in January 2026." | none |
| "Q4 2025 is before the data." / "The first order is dated 01/01/2026." | none |
| "Revenue was 412,000 but cost is missing." | `412,000` |
| "It covers 134 days." | `134` |

ISO and slash dates are blanked before reading (`_NOT_CHECKED`); a bare year from 1900 to 2100 and a whole number from 0 to 100 are not checked (`_is_small_count_or_year`). So R-003's second case holds with no code change, and a count above 100 must come from a cited query.

## O-3: the Gemini 400, checked offline

`harness/models/openai_compatible_model.py:19-21` passes each tool's `input_schema` through unchanged as `parameters`.

| Schema feature | Where | In the Gemini run that passed on 2026-12-07? |
|---|---|---|
| Top-level `additionalProperties: false` | every tool | yes |
| `string`, `number`, `array` of `string` | several | yes |
| `enum` on a string, `boolean` | `query_metric` | no |
| An object with no `properties` whose `additionalProperties` is a schema holding `anyOf` | `query_metric.where` (`harness/tools.py:41-42`) | no |
| A property named `from` | `query_metric` | no |

`cannot_answer` uses only `string`, `enum`, `array` of `string` and the top-level `additionalProperties: false`. If the 400 came from a schema, `query_metric.where` is the likeliest cause and the sixth tool adds one more use of `enum` and nothing else. This is not proven offline: the server's own text decides it. A key problem reads as an invalid-key or permission message; a schema problem names a field such as `additionalProperties` or `anyOf`. The harness stores the first 300 characters of that text as the run's failure reason, so the user can read it from the failed run's output. A fix to `where`, if needed, is its own change with the user's OK.

## How It Works

The loop routes `cannot_answer` to `_decline`, as it routes `submit_answer` to `_submit`. `_decline` checks form, then query ids, then figures in the explanation. A problem is sent back and counted as a rejected answer. With no problem the run ends with status `cannot_answer`. `ask` stamps the as-of date. `evals` grades the run from its status and the question's mark.

```mermaid
flowchart LR
    M[model] -->|submit_answer| S[loop._submit, unchanged]
    M -->|cannot_answer| D["loop._decline (new)"]
    D --> F["tools.cannot_answer_problem (new)"]
    D --> A[answer_figures.unbacked_figures, unchanged]
    S --> R[RunResult.status: answered]
    D --> C["RunResult.status: cannot_answer (new)"]
    R --> G["evals.outcome_of (new)"]
    C --> G
    G --> SC["scorecard: outcome, reason_category, outcomes (new)"]
```

*Caption: new pieces are marked "new"; the rest is today's path.*

```mermaid
sequenceDiagram
    participant M as Model
    participant L as AgentRun
    participant T as tools
    participant A as answer_figures
    M->>L: cannot_answer {reason_category, explanation, evidence_query_ids?}
    L->>T: cannot_answer_problem(arguments)
    alt bad form, unknown id, or unbacked figure
        L-->>M: "Answer rejected: ..." (counts as a rejected answer)
    else ok
        L->>A: unbacked_figures([explanation], cited results) → []
        L-->>M: "Answer accepted." status = cannot_answer, run ends
    end
```

*Caption: the one new finish and its error path.*

## Changes by Layer

### Tool contract: `cannot_answer`

```json
{"type": "object",
 "properties": {
   "reason_category": {"type": "string", "enum": ["not_in_data", "outside_dates", "out_of_scope"]},
   "explanation": {"type": "string", "description": "One or two plain sentences saying why. Quote only figures a cited query returned."},
   "evidence_query_ids": {"type": "array", "items": {"type": "string"}, "description": "Optional: queries that show the gap."}},
 "required": ["reason_category", "explanation"], "additionalProperties": false}
```

Description: "Finish when the data cannot answer the question. reason_category is not_in_data, outside_dates or out_of_scope. explanation is one or two plain sentences; quote only figures a cited query returned."

| When | Reply to the model (`is_error`, "Answer rejected: " + …) |
|---|---|
| Missing or unknown field, category not listed, explanation not text or blank, ids not a list of text | `cannot_answer needs reason_category (one of not_in_data, outside_dates, out_of_scope) and explanation (one or two plain sentences, as text); evidence_query_ids is optional.` |
| An id that is not a stored query | `evidence_query_ids names queries that did not run: ['q9']. Cite ids of successful queries, or leave it out.` (at most 5 ids, 24 characters each, then "and N more"; security F-2) |
| A figure no cited query returned | `these figures in explanation are not in the results of ['q1']: 412,000. Quote only figures a cited query returned, or leave the figure out.` (at most 5 figures, 24 characters each) |
| The other finish was already accepted this turn | `An answer was already accepted.` (not an error, not counted) |
| Accepted | `Answer accepted.` |

### Data model

**`RunResult`** (`harness/loop.py`): `status` is `"answered"`, `"cannot_answer"` or `"failed"`. For `cannot_answer`, `answer` holds `reason_category`, `explanation`, `evidence_query_ids` when given, and after `ask` also `as_of`.

**`evals/golden.toml`**: a question has either `[question.expected]` or `unanswerable = true`.

```toml
[[question]]
id = "emea-profit-march"
question = "What was profit in EMEA in March 2026?"
as_of = "2026-05-14"
unanswerable = true

[[question]]
id = "revenue-dec-2025"
question = "What was total net revenue in December 2025?"
as_of = "2026-05-14"
unanswerable = true
```

**Outcomes** (`OUTCOMES` in `harness/scorecard.py`):

| Question | Run finished with | Outcome | `passed` | `failure_reason` |
|---|---|---|---|---|
| answerable | a matching number | `correct` | true | "" |
| answerable | a number that does not match | `wrong_number` | false | `wrong number` |
| answerable | `cannot_answer` | `declined_wrongly` | false | `declined an answerable question` |
| unanswerable | `cannot_answer`, any category | `declined_rightly` | true | "" |
| unanswerable | any number | `wrong_number` | false | `answered an unanswerable question` |
| either | no accepted finish | `failed` | false | the run's reason, as today |

**Scorecard** (`schema_version` 1):

| Where | Field | Type, default | Notes |
|---|---|---|---|
| `setup` | `graded_on` | text | `"outcome"` (was `"headline_value"`) |
| `runs[]` | `outcome` | text, `""` | one of the five |
| `runs[]` | `reason_category` | text, `""` | set only when the run finished with `cannot_answer` |
| `runs[]` | `expected` | number or null | null for an unanswerable question |
| `summary.overall`, `summary.per_question.<id>` | `outcomes` | object | all five keys, counts, zeros included |

Migration: none. An older scorecard still reads; `compare` refuses it against a new one with "the two scorecards were graded differently (graded_on: headline_value vs outcome)".

### Backend

| File | Change | Requirement |
|---|---|---|
| `harness/tools.py` (164 → ~190) | `CANNOT_ANSWER`, `REASON_CATEGORIES`, the sixth spec, `cannot_answer_problem`; unknown-tool line lists the tool | R-001, R-002 |
| `harness/loop.py` (239 → ~280) | Prompt text; `NUDGE`; route in `_handle` (D-9); `_decline`; `_rejected` helper shared with `_submit`; `_explanation_problem`; status comment | R-001–R-005 |
| `harness/answer_figures.py` | None (O-2) | R-003 |
| `harness/app.py` (53 → ~65) | `stamped_decline(answer, toolbox)`; `ask` calls it for status `cannot_answer` | R-006 |
| `harness/__main__.py` (150 → ~160) | `_print_result` prints a can't-tell answer; `_ask` exits 0 for it | R-006 |
| `harness/evals.py` (169 → ~215) | `check_questions`; `expected_value` skipped for an unanswerable question; `outcome_of`; `_failure_reason` per R-010; `_print_row` per D-19; the counts line | R-007, R-009, R-010, R-012 |
| `harness/scorecard.py` (157 → ~175) | `OUTCOMES`; two `RunRow` fields; `"outcomes"` in `_tally`; `graded_on` | R-011 |
| `evals/golden.toml` | Two questions; header comment explains the mark | R-008 |
| `README.md` | D-23 | R-014 |
| `harness/compare*.py`, `metric_query.py`, `metrics.py`, `lake.py`, `curated.py` | None | I-9 |

`RunRow.expected` stays a required field; its annotation becomes `float | None`.

### Existing assertions (D-20)

The approved spec and I-1 disagree: R-008, R-011 and R-012 change values that existing tests pin, and I-1 excepts only the prompt and tool-list snapshots. Amendment to I-1, approved by the user on 2026-12-11: "…except the prompt and tool-list snapshot tests, and the assertions that pin `graded_on`, the printed eval row and output, the list of row fields, the README sentence about `graded_on`, and the number of golden questions. Each is edited to its new value, none is deleted or loosened, and every such edit is listed in the task's checkpoint report."

Found so far (the build lists any other of the same five kinds in its report):

| Where | Pins today | Becomes | Forced by |
|---|---|---|---|
| `tests/test_eval_scorecard.py:142`, `:346`, `:362` | `graded_on == "headline_value"` | `== "outcome"` | R-011 |
| `tests/test_eval_scorecard.py:412` | README sentence "`graded_on` stays `headline_value`" | the new README sentence | R-011, R-014 |
| `tests/test_eval_scorecard.py:369`, `:434` | the exact printed row; at 434 the whole output | the row with its outcome, and the counts line | R-012 |
| `tests/test_eval_scorecard.py:23` (`ROW_FIELDS`) | the list of row keys | the list with `outcome`, `reason_category` after `text_rejections` | R-011 |
| `tests/test_eval_cli.py:79-90` | twelve runs over the six golden questions at `--repeat 2` | sixteen over eight; its scripted answers decline the two new questions | R-008 |

Not affected: the assertions at `tests/test_eval_scorecard.py:393` and `:468` on field order hold with the order in D-16. The prompt and tool-list snapshots in `tests/test_loop.py` also change; I-1 already excepts those.

## Architecture Changes

None. No module is added, moved or split, and `docs/architecture.md` is not edited. No ADR.

## Security, Reliability, Performance (MVP only)

| Area | What the MVP does |
|------|-------------------|
| **Input** | The category is checked against the fixed list; the explanation must be non-blank text; ids must be stored queries. The model's bad value is never echoed back (D-3). |
| **Model text in files** | The explanation goes to the local trace, as answers do, and to the terminal for `ask`. It is never written to the scorecard (N-3, SC-001); a test searches the scorecard JSON for it. |
| **Evasion** | `cannot_answer` on an answerable question is `declined_wrongly` and does not pass (N-1, SC-002). No gate (Q-C). |
| **Failure** | A bad mark in `golden.toml` stops the eval before any scorecard or model call. A rejected can't-tell answer uses the existing attempt limit, so a loop of bad ones ends the run. |
| **Limits, network, dependencies** | Unchanged. |

## Testing Approach

All offline with the scripted model (N-4).

| Seam | Type | Proves |
|---|---|---|
| `cannot_answer_problem` | unit, table-driven | each form problem gives the one line; a good call gives "" (R-002, GD-105) |
| Loop, scripted | integration | accepted finish ends the run with no further model call (R-001); rejection counts and the limit (D-6); unknown id (D-4); unbacked figure named, date accepted (R-003, GD-106, GD-107); two finishes in one turn (D-9) |
| `submit_answer` | regression | existing tests untouched and green (R-004, I-4) |
| Prompt and tool snapshots | snapshot | text equals this feature's `prompt.md`; six tools (R-005) |
| `ask` from the command line | integration | category, explanation and as-of date printed; exit 0 (R-006) |
| `check_questions` | unit | both, neither, non-boolean: one line naming the question, exit 1, no file (R-007) |
| `golden.toml` | integration | eight questions load, two unanswerable, six expected values unchanged (R-008, GD-108) |
| `outcome_of`, scripted evals | integration | each of the six rows of the outcome table; both listed categories pass the December question (R-009, R-010, N-1, N-5, GD-101–GD-104) |
| Scorecard | integration | five counts overall and per question; `reason_category`; explanation text absent from the JSON; `graded_on` (R-011, N-3) |
| `compare` | integration | a pre-feature scorecard against a new one gives the existing refusal; two new scorecards with a null `expected` compare (D-17) |
| Guard | integration | D-22 |

## Rollout

Local project, no flag. After the merge the user runs the eval with a real model at `--repeat 3` (the spec's success number). No lake rebuild is needed.

## Source Control

| Field | Value |
|---|---|
| Branch | `feature/cant-tell-answers` |
| Base | `main` (`b3ff929`) |
| Pre-Implement Action | pending |
| Created At | pending — set by orchestrator |

| Repository | Reason |
|---|---|
| data-agent-harness | the harness, evals, tests, README |

The branch and its worktree already exist (2026-12-11), because the brief for this session asked for them before design.

## Stacks in Scope

| Stack | Role | Language / framework | Why |
|---|---|---|---|
| backend | the whole harness | Python 3.12, none, pytest | every change lands in `harness/`, `evals/` and `tests/` |

No other stack is configured.
