# cant-tell-answers - Task Breakdown

> Status: approved by the user on 2026-12-14 ("Approve both": the plan and the I-1 additions). Built test-first, one task at a time, each in a fresh session, with a checkpoint report after each (goal contract). No design decision is taken here: every choice comes from `technical-design.md` (D-1..D-24, amended after security) and the security hand-off (F-1..F-6). Test IDs are in `test-plan.md`; flows in `user-flows.md`. Plan decisions P-1..P-9 and their arbiter verdicts are at the end.

## TL;DR

- Four tasks, built in order T-001 → T-002 → T-003 → T-004.
- T-001 goes first: the loop accepts `cannot_answer`. Every later task needs the new run status.
- Most risk: T-001 (it changes what the model sees and adds the checks on untrusted model output; `harness/loop.py` ends near 285 of 300 lines) and T-003 (it changes grading and edits existing assertions under the amended I-1).
- Evals: grading is by rule, so the existing offline eval path with the scripted model is the eval harness. The agent runs only scripted evals. The real-model run at `--repeat 3` is the user's, after T-004.

## Summary

| Metric | Value |
|--------|-------|
| **Total Tasks** | 4 |
| **Complexity** | S: 2, M: 2 |
| **Starting frontier** | T-001 |
| **Waves** | 3 (widest: 2 tasks, built one after the other) |

## Dependency Graph

```mermaid
graph LR
    T001[T-001 the agent can finish with cannot_answer] --> T002[T-002 ask prints a can't-tell answer]
    T001 --> T003[T-003 evals grade five outcomes]
    T003 --> T004[T-004 scorecard counts, compare proof, README]
```

*Caption: T-002 and T-003 both need T-001's run status; T-004 needs T-003's rows.*

## Waves

| Wave | Tasks | Why together |
|------|-------|--------------|
| 1 | T-001 | The shared contract (tool, status, checks), alone |
| 2 | T-002, T-003 | Both blocked only by T-001; footprints do not overlap. Built one after the other (T-002 first, it is smaller) because they share this branch and worktree |
| 3 | T-004 | Blocked by T-003; shares `harness/scorecard.py` and the README with it |

## Task List

| ID | Title | Blocked by | Wave | Complexity | Stacks | Status |
|----|-------|-----------|------|-----------|--------|--------|
| T-001 | The agent can finish with `cannot_answer` | None | 1 | M | backend-python | done |
| T-002 | `ask` prints a can't-tell answer with its as-of date | T-001 | 2 | S | backend-python | done |
| T-003 | Evals hold unanswerable questions and grade five outcomes | T-001 | 2 | M | backend-python | done |
| T-004 | The scorecard counts outcomes; `compare` proof; README | T-003 | 3 | S | backend-python | done |

---

## Task Details

### T-001: The agent can finish with `cannot_answer`

| Field | Value |
|:------|:------|
| **Blocked by** | None |
| **Complexity** | M |
| **Test Cases** | TC-001, TC-003, TC-004, TC-005, TC-010, TC-011, TC-012, TC-013, TC-014, TC-015, TC-016, TC-017, TC-SEC-02a, TC-SEC-03, E2E-002 |
| **Golden Cases** | GD-105, GD-106, GD-107, GD-109, GD-111, GD-114, GD-115 |
| **Requirements** | R-001, R-002, R-003, R-004, R-005, R-013 |
| **Decisions** | D-1..D-11; security F-2, F-3, F-6 |
| **Contract goal** | G-1 |
| **Footprint** | `harness/tools.py`, `harness/loop.py`, `tests/test_cannot_answer.py` (new), `tests/test_loop.py` (the two snapshots only) |

**What it delivers:** a scripted model that calls `cannot_answer` with a listed category and a text explanation ends the run with status `cannot_answer` and no further model call. A bad call is sent back in one line and counts as a rejected answer. `submit_answer` behaves exactly as before.

**Acceptance criteria:**
- [x] `TOOL_SPECS` has a sixth entry with the design's schema and description; `CANNOT_ANSWER` and `REASON_CATEGORIES` (a tuple) are in `harness/tools.py`.
- [x] `cannot_answer_problem` checks types before values, in the order of security F-3, returns the one fixed form line for any problem of form, never echoes a value and never raises.
- [x] `_decline` runs form, then ids, then figures; no argument is used before the form check returned "".
- [x] The unknown-id line names at most 5 ids of 24 characters, then "and N more" (F-2). The figures line for the explanation is its own literal; `submit_answer`'s literal is untouched (I-4).
- [x] A rejection counts in `submit_attempts`, `rejected_answers`, and `text_rejections` when a figure was named; the limit's failure text is today's.
- [x] After an accepted `cannot_answer` no later call of that turn is processed; a `cannot_answer` after an accepted `submit_answer` in the same turn is not processed; each gets "An answer was already accepted." The run's end-of-turn test covers the new status (D-9, F-6).
- [x] `SYSTEM_PROMPT` equals the fenced text of this feature's `prompt.md`; `NUDGE` and the unknown-tool line read as in `prompt.md` (D-10, D-11).
- [x] `harness/answer_figures.py` is unchanged (O-2). No new module (D-7).
- [x] `harness/loop.py` is under 300 lines; every function within the code limits (I-3). If it would pass 295 lines, stop and ask the user: no module is split without their word.
- [x] Whole suite green offline.

**Existing assertions edited (already excepted by I-1):** the prompt snapshot in `tests/test_loop.py` now reads `.sdlc/cant-tell-answers/prompt.md`; the tool-list snapshot gains the sixth tool. No other existing assertion changes.

**Likely files:** `harness/tools.py` (164 → about 190 lines), `harness/loop.py` (239 → about 285).

**Files changed (built 2026-12-14, suite 885 passed offline):** `harness/tools.py` (164 → 201 lines), `harness/loop.py` (239 → 290), `tests/test_cannot_answer.py` (new, 64 tests), `tests/test_loop.py` (the prompt pin's path at lines 430-437 and the sixth entry of the tool-list snapshot at lines 473-479).

---

### T-002: `ask` prints a can't-tell answer with its as-of date

| Field | Value |
|:------|:------|
| **Blocked by** | T-001 |
| **Complexity** | S |
| **Test Cases** | E2E-001, TC-020, TC-SEC-01 |
| **Golden Cases** | GD-113 |
| **Requirements** | R-006 |
| **Decisions** | D-12; security F-1 |
| **Contract goal** | G-2 |
| **Footprint** | `harness/app.py`, `harness/__main__.py`, `tests/test_ask_cannot_answer.py` (new) |

**What it delivers:** `harness ask` on a run that finished with `cannot_answer` prints `Can't tell (<category>): <explanation> As of DATE.` and exits 0.

**Acceptance criteria:**
- [x] `app.ask` stamps an accepted can't-tell answer after the loop: " As of YYYY-MM-DD." on the explanation and `answer["as_of"]`; no free-SQL caveat. An answered run is stamped as today.
- [x] `_print_result` prints the can't-tell line and, when ids were cited, an Evidence line. The explanation is printed in this one place, through `compare_read.clean(text, limit=600)`. `harness/compare_read.py` is imported, not edited (I-9).
- [x] `_ask` returns 0 for status `cannot_answer`; a failed run still prints "No answer: …" and returns 1.
- [x] The trace keeps the full explanation.
- [x] Whole suite green offline.

**Existing assertions edited:** none expected.

**Files changed (built 2026-12-14, suite 892 passed offline):** `harness/app.py` (53 → 64 lines: `stamped_decline`), `harness/__main__.py` (150 → 167: `_print_cannot_answer`, `EXPLANATION_WIDTH`, the exit code), `tests/test_ask_cannot_answer.py` (new, 7 tests). Existing assertions edited: none. Note for review: an explanation longer than about 580 characters is cut at 600 on screen, so its " As of DATE." ending is not shown there (D-12 as written); the answer and the trace hold it.

---

### T-003: Evals hold unanswerable questions and grade five outcomes

| Field | Value |
|:------|:------|
| **Blocked by** | T-001 |
| **Complexity** | M |
| **Test Cases** | TC-002, TC-030, TC-031, TC-032, TC-033, TC-034, TC-035, TC-SEC-02b, TC-SEC-04, E2E-003, E2E-004 |
| **Golden Cases** | GD-101, GD-102, GD-103, GD-104, GD-108, GD-110 |
| **Requirements** | R-007, R-008, R-009, R-010, R-012; from R-011 the row fields and `graded_on` |
| **Decisions** | D-13, D-14, D-15, D-16 (row fields), D-18, D-19, D-20, D-22; security F-4 |
| **Contract goal** | G-3 |
| **Footprint** | `harness/evals.py`, `harness/scorecard.py` (`OUTCOMES`, two `RunRow` fields, `graded_on`), `evals/golden.toml`, `README.md` (the one sentence about `graded_on`), `tests/test_eval_outcomes.py` (new), and the assertions listed below in `tests/test_eval_scorecard.py`, `tests/test_eval_cli.py`, `tests/test_config_and_evals.py`, `tests/test_answer_figures.py` |

**What it delivers:** `harness eval` loads eight questions, two marked `unanswerable = true`, and grades every run into one of five outcomes. Each printed row names its outcome and a last line prints the five counts. A bad mark stops the eval before anything is claimed.

**Acceptance criteria:**
- [x] `check_questions` runs before the lake lookup and the claim. The mark counts only when `isinstance(value, bool)`; "has expected" is key presence. Both, neither, or a non-boolean mark raise `EvalSetupError` naming the question (D-13, F-4).
- [x] `evals/golden.toml` gains `emea-profit-march` and `revenue-dec-2025`, both as of 2026-05-14; the six existing questions and their expected values are unchanged.
- [x] For an unanswerable question no expected value is computed, `is_match` is never called, and a null `expected` is never formatted as a number.
- [x] `outcome_of` gives the six rows of the design's outcome table; `passed` is true only for `correct` and `declined_rightly`; failure reasons as R-010.
- [x] `RunRow` gains `outcome` and `reason_category` after `text_rejections` and before `model_retries`; `reason_category` is set only from an accepted call.
- [x] `setup.graded_on` is `"outcome"`; the README sentence that says it stays `headline_value` is rewritten.
- [x] Printed rows and the counts line as D-19.
- [x] The guard test of D-22 passes.
- [x] `harness/evals.py` stays under 300 lines and within the code limits. Whole suite green offline.

**Existing assertions edited under the amended I-1** (each to its new value, none deleted or loosened, each listed in the checkpoint report):

| Where | Becomes |
|---|---|
| `tests/test_eval_scorecard.py:23` `ROW_FIELDS` | gains `outcome`, `reason_category` after `text_rejections` |
| `tests/test_eval_scorecard.py:142`, `:346`, `:362` | `graded_on == "outcome"` |
| `tests/test_eval_scorecard.py:369`, `:434` | the row with its outcome; at 434 also the counts line |
| `tests/test_eval_scorecard.py:412` | the new README sentence |
| `tests/test_eval_cli.py:79-100` | sixteen runs over eight questions; its scripted answers decline the two new ones |

**Existing tests that need the user's I-1 addition ("For the user" 1), found by the arbiter:**

| Where | Today | Becomes |
|---|---|---|
| `tests/test_config_and_evals.py:35`, `:44-50` | compute `expected_value` for every golden question and compare all ids with the six golden values | the same for the questions that have `[question.expected]`: the same six |
| `tests/test_answer_figures.py:84-86` | every golden question id is among the explanation-check's accepted cases | the same for the questions that have `[question.expected]`: the same six |

Any other assertion of the kinds I-1 names that the build finds is edited the same way and listed. An assertion of any other kind stops the task for the user.

**Files changed (built 2026-12-14, suite 928 passed offline):** `harness/evals.py` (169 → 227 lines: `check_questions`, `outcome_of`, `PASSING`, `_failure_reason`, `_print_row`, `_print_totals`), `harness/scorecard.py` (157 → 164: `OUTCOMES`, two `RunRow` fields, `graded_on`), `evals/golden.toml` (two questions, header comment), `README.md` (the `graded_on` sentence), `tests/test_eval_outcomes.py` (new, 36 tests), and the listed assertions in `tests/test_eval_scorecard.py`, `tests/test_eval_cli.py`, `tests/test_config_and_evals.py`, `tests/test_answer_figures.py`.

**Existing assertions edited (all of kinds I-1 names; none beyond the tables above):** `ROW_FIELDS`; `graded_on == "outcome"` three times; the printed row twice (outcome column) and the counts line once; the README sentence (`graded_on` is `outcome`); the twelve-run test, now `test_repeat_two_over_the_golden_questions_writes_sixteen_passing_rows` (16 runs, traces and passes; `expected` null for the two unanswerable questions; "16/16" on the line before the counts line, which is asserted); the helper `script_by_question` declines the two new questions (new helper `cant_tell`); `tests/test_config_and_evals.py` walks the questions that have `[question.expected]` in two tests (new helper `numbered_questions`); `tests/test_answer_figures.py` does the same in one.

**Build choices (arbiter: edge):** the three `check_questions` lines ("…has both…; keep one. Nothing was run.", "…has neither…; add one. Nothing was run.", "…: unanswerable must be true or false. Nothing was run."); the counts line `Outcomes: correct N, wrong_number N, declined_rightly N, declined_wrongly N, failed N`, printed last; the outcome column padded to 16 characters; `check_questions` checks the questions selected by `--only`. The new tests were seen failing only as a collection error (the names they import did not exist), not one by one.

---

### T-004: The scorecard counts outcomes; `compare` proof; README

| Field | Value |
|:------|:------|
| **Blocked by** | T-003 |
| **Complexity** | S |
| **Test Cases** | TC-040, TC-041, E2E-005 |
| **Golden Cases** | GD-112 |
| **Requirements** | R-011 (summary counts, the explanation kept out), R-014 |
| **Decisions** | D-16 (summary), D-17, D-23 |
| **Contract goals** | G-4, G-5 |
| **Footprint** | `harness/scorecard.py` (`_tally`), `README.md`, `tests/test_scorecard_outcomes.py` (new), and the assertions listed below in `tests/test_scorecard.py`, `tests/test_eval_cli.py` |

**What it delivers:** a finished scorecard holds the five outcome counts overall and per question, at `schema_version` 1, and never the explanation. `compare` refuses a pre-feature scorecard against a new one with its existing line, with no change to `compare`. The README describes `cannot_answer`, the unanswerable mark and the five outcomes.

**Acceptance criteria:**
- [x] `_tally` gains `"outcomes"` with all five keys, zeros included; the counts add up to `total`.
- [x] The scorecard JSON of a declined run, and of a run that failed at the attempt limit after rejected can't-tell answers, does not contain the explanation text (N-3, I-7).
- [x] `compare` on a pre-feature scorecard holding the same question ids against a new one prints the "graded differently" refusal (with different ids `compare` refuses earlier, on the questions); two new scorecards with a null `expected` compare. `git diff main -- harness/compare.py harness/compare_read.py harness/compare_text.py` is empty (I-9).
- [x] README: the tools section names `cannot_answer`; the eval section describes the mark and the five outcomes; the architecture table row no longer says "graded on the headline number" (D-23). `docs/architecture.md` is not touched.
- [x] Verified, from the command line with no key set: the eight questions load, two unanswerable; a scripted eval writes a scorecard holding all five counts (contract `verified_means`).
- [x] Whole suite green offline.

**Existing tests that need the user's I-1 addition ("For the user" 1), found by the arbiter:**

| Where | Today | Becomes |
|---|---|---|
| `tests/test_scorecard.py:97`, `:99` | the exact contents of `summary.overall` and of one `per_question` tally | the same, plus the `outcomes` key and its counts |
| `tests/test_eval_cli.py:176` | the exact list of a tally's keys | the same list plus `outcomes` |

If a README-pinning assertion fails, it is of a kind I-1 names; it is edited and listed.

**Files changed (built 2026-12-14, suite 935 passed offline):** `harness/scorecard.py` (164 → 166 lines: `"outcomes"` in `_tally`), `README.md` (the outcomes table and the mark in the eval section, the scorecard paragraph, the new section "When the data can't answer: `cannot_answer`", the Tools and Evals rows of the architecture table), `tests/test_scorecard_outcomes.py` (new, 7 tests), and the listed assertions in `tests/test_scorecard.py` and `tests/test_eval_cli.py`.

**Existing assertions edited (all of the kind I-1 names, the exact keys of a summary tally):** `tests/test_scorecard.py`, `test_summarise_counts_reasons_by_exact_text_and_has_null_token_averages_without_usage`: the two exact tally dicts gain `"outcomes": NO_OUTCOME` (new constant, all five counts zero, because the rows built there carry no outcome). `tests/test_eval_cli.py`, `test_summary_agrees_with_the_rows_of_a_mixed_eval`: the key list gains `"outcomes"`. No README-pinning assertion failed.

**Build choices (arbiter: inside):** the README had no tools section, so `cannot_answer` gets its own short section and a place in the Tools row; the pre-feature scorecard of E2E-005 is a new scorecard with the new fields stripped, `graded_on: headline_value` and a number for every `expected`; the empty `git diff main` over the compare modules and `docs/architecture.md` was checked by command, not by a test; the "different ids are refused earlier" clause rests on the existing `test_different_question_sets_are_refused_listing_the_ids_on_one_side_only`. The two N-3 tests failed first only on the missing `outcomes` key: the explanation was already absent since T-003, so they pin behaviour that held. Verified by command with no key set: eight questions load, two unanswerable. The scripted eval holding all five counts is `test_a_mixed_scripted_eval_writes_all_five_counts_at_schema_version_1` (it writes under `tmp_path`).

---

## Coverage check

| Item | Task |
|---|---|
| R-001..R-005, R-013 | T-001 |
| R-006 | T-002 |
| R-007..R-010, R-012 | T-003 |
| R-011 | T-003 (row fields, `graded_on`), T-004 (summary, N-3) |
| R-014 | T-004 (one sentence in T-003) |
| N-1, N-5 | T-003 · N-2: T-001 · N-3: T-004, T-003 (TC-SEC-02b) · N-4: every task |
| D-1..D-11 | T-001 |
| D-12 | T-002 |
| D-13..D-15, D-18..D-20, D-22 | T-003 |
| D-16 | T-003 (row), T-004 (summary) |
| D-17, D-23 | T-004 |
| D-21, D-24 | no task (a report and a records decision) |
| GD-105..107, 109, 111, 114, 115 | T-001 |
| GD-113 | T-002 |
| GD-101..104, 108, 110 | T-003 |
| GD-112 | T-004 |
| TC-SEC-02a, TC-SEC-03 | T-001 · TC-SEC-01: T-002 · TC-SEC-02b, TC-SEC-04: T-003 |

All 32 test cases and 15 golden cases belong to exactly one task. GD-114 is proved in two halves (TC-SEC-02a in T-001, TC-SEC-02b in T-003) and is owned by T-001.

## Plan decisions

| # | Decision | Why | Arbiter |
|---|----------|-----|---------|
| P-1 | Four tasks in the order T-001, T-002, T-003, T-004, one at a time | Each is a thin slice a user can see; the definition of done asks for two to five | inside |
| P-2 | New tests go in new files (`tests/test_cannot_answer.py`, `tests/test_ask_cannot_answer.py`, `tests/test_eval_outcomes.py`, `tests/test_scorecard_outcomes.py`); existing test files change only where I-1 allows | Keeps the I-1 edits easy to see in a diff | inside |
| P-3 | `graded_on` and the README sentence about it change in T-003, with the grading | A scorecard written between tasks would otherwise say `headline_value` while graded by outcome | edge (T-003 also touches G-4's and G-5's files; all are in the design) |
| P-4 | The printed row and the counts line are built in T-003; the scorecard summary in T-004 | The row must already handle a null `expected` in T-003, so its format is settled once | inside |
| P-5 | TC-SEC-02 is split into a loop half (T-001) and an eval half (T-003). GD-112 is likewise proved in two tasks (TC-033 in T-003, TC-041 in T-004) and owned by T-004 | One case, one task | inside |
| P-6 | If `harness/loop.py` would pass 295 lines in T-001, the build stops and asks | D-7 forbids a new module; the limit is 300 | inside |
| P-7 | No real-model baseline before the build; the user's real run follows T-004. The agent runs only scripted evals | `compare` would refuse a before/after pair anyway (`graded_on` differs); N-4 | inside |
| P-8 | Each finished task is committed under SA-1 after the arbiter's ruling and a green suite, then reported at the checkpoint | The contract | edge (see "For the user" 2) |
| P-9 | The plan records stay uncommitted until the user says so | SA-1 does not cover them | inside |
| P-10 | The plan as a whole against the definition of done | Four test-first tasks; every requirement, must-not, golden case and security test maps to a task and a test. D-21 and D-24 have no task (a report and a records decision); D-7, D-20 and D-23 are checked by review | edge |
| P-11 | The lists of existing assertions | Every listed edit is of a kind I-1 names, except the two tables marked "need the user's I-1 addition" | edge: the user rules |

## For the user

Items 1 and 2 were approved on 2026-12-14 ("Approve both") and are in `goal-contract.yaml`. Item 3 is still open.

1. **I-1 needs two more kinds.** The arbiter found existing tests the design's list missed. None can pass unchanged once the design is built:
   - *The exact keys of a scorecard summary tally* (`tests/test_scorecard.py:97`, `:99`; `tests/test_eval_cli.py:176`). D-16 adds `outcomes` to each tally. The edit adds that key and nothing else.
   - *Tests that walk every golden question and expect a number for each* (`tests/test_config_and_evals.py:35`, `:44-50`; `tests/test_answer_figures.py:84-86`). They would walk the questions that have `[question.expected]`, which are the same six they cover today.
   Proposed wording to add to I-1: "…and the assertions that pin the exact keys of a scorecard summary tally, and the tests that walk every golden question expecting a number, which then walk the questions that have `[question.expected]`."
2. **Do I-1 edits stop the build?** The hard stops say the build "stops for the user on an I-1 test change"; the amended I-1 says allowed edits are "listed in the task's checkpoint report". This plan reads it as: an allowed edit is listed and the build continues; any other test change stops. The arbiter asks that the user confirm.
3. **Spec N-2** still says only the prompt pin and the tool list may change. The proposed edit to mirror I-1 is not applied.
