# Code review: cant-tell-answers

> 2026-12-14, on `feature/cant-tell-answers` at `4295bfd` (`git diff main...HEAD`, tree clean). Review model: Claude Opus 5.5; the code was written by Claude Fable 5.2. `models.review` is not set in `.sdlc/config.yaml`; the model came from the session that started this review. No model API was called, no key read, `evals/results/` and `runs/` not opened.

## TL;DR

- **Approve with follow-ups.** Nothing Critical or Major. The finding that matters most: the both-or-neither check on `unanswerable` only looks at the questions `--only` selects (F-1, Minor).
- Findings: 0 Critical, 0 Major, 2 Minor, 3 Nit.
- Nothing must change before the next phase. F-1 and F-2 are worth a small fix round or a ticket; the nits are optional.

## Verdict: Approve (with follow-ups)

## Summary

The change does what the spec and design say, in the design's shape: no new module, no change to `compare*`, no new dependency, `submit_answer` untouched. The suite is green (935 passed, re-run here). Mutation runs on a scratch copy (14 mutants of the new grading, checking, loop and `ask` code) showed the new tests catch 12; of the two that survived, one is dead code (F-3) and one is an equivalent mutant. Every edit to an existing test is of a kind the amended I-1 names, moved to its new value, none loosened or deleted. The explanation text never reaches the scorecard.

## Findings

| # | Severity | Category | Stack | File | Line | Finding | Suggested fix |
|---|---|---|---|---|---|---|---|
| F-1 (resolved 2026-12-14) | Minor | Correctness / spec fit | backend-python | `harness/evals.py` | 206-208 | `check_questions` runs on `select_questions(path, only)`, so with `--only` a question elsewhere in the file with both or neither of `unanswerable = true` and `[question.expected]` is not reported; the README (line 10-11) says "Each question needs exactly one of the two; with both or neither the eval stops". R-007, D-13 and G-3 do not say whether "the eval" means the file or the selected questions, so this is a gap in wording, not a broken requirement. A bad mark sits unnoticed until a full run. | Check the whole file: `check_questions(load_questions(path))` before `select_questions`, plus one test (`--only emea-march` over a file with a bad other question exits 1, no file). Or, if selected-only is wanted, say so in the README sentence. |
| F-2 (resolved 2026-12-14) | Minor | Docs | — | `.sdlc/cant-tell-answers/feature-spec.md` | 77 | N-2 still says "existing assertions unchanged except the prompt pin and the tool list"; the contract's I-1 (amended twice) also allows the `graded_on`, row-line, row-field, README-sentence, question-count, tally-key and walk-every-question edits. The code follows I-1, so read literally against N-2 the T-003/T-004 test edits break the spec. | Apply the back-propagation `progress.yaml` already records as proposed: reword N-2 to point at I-1. |
| F-3 | Nit | Test coverage | backend-python | `harness/evals.py` | 171 | The restored fallback `return result.reason or "wrong number"` is unreachable today (`loop._fail` always gives a reason, and a `wrong_number` outcome returns above it) and no test covers it: removing `or "wrong number"` leaves all 935 tests green. It keeps main's behaviour, so it is harmless. | Keep it (it matches main) or drop it; either way no test is needed. If kept, the existing comment says why. |
| F-4 | Nit | Limits | backend-python | `harness/loop.py` | 1-290 | 290 of 300 lines. Within I-3, but the next feature that touches the loop will cross it. | None now. A later task splits the answer gate (`_submit`, `_decline`, `_explanation_problem`, `_rejected`) into its own module when it next grows. |
| F-5 | Nit | Limits | backend-python | `harness/tools.py` | 103-120 | `cannot_answer_problem` measures complexity 10, at the limit (counted with the `all(...)` generator as a branch, as mccabe does). | None now. If it grows, move the `evidence_query_ids` check into a helper. |

Pre-existing, not this branch: `harness/tools.py:92` `argument_problem` measures complexity 11 on `main` too, with no `limit:` comment. Out of scope here; worth a ticket.

## Fix round, 2026-12-14

The user approved a fix round for the two Minor findings. F-3, F-4 and F-5 are left as they are.

| Finding | Status | What changed | Proof |
|---|---|---|---|
| F-1 | Resolved | `run_evals` (`harness/evals.py`) runs `check_questions(load_questions(path))` before `select_questions`, so every question in the file is checked, before the lake lookup and the claim. No parameter added; `evals.py` is 228 lines. | Two new tests in `tests/test_eval_outcomes.py`, both seen failing first: `test_eval_only_a_good_question_still_stops_on_a_bad_mark_elsewhere_in_the_file` (the eval ran and exited 0) and `test_a_bad_mark_on_an_unselected_question_is_reported_before_the_lake_is_looked_up` (a `LakeError` came first). Suite: 937 passed. No existing test edited. |
| F-2 | Resolved | `feature-spec.md` N-2 now points at invariant I-1 of `goal-contract.yaml` for the edits to existing assertions it allows. Records only. | Read against I-1. |

## Open points from earlier steps

1. **T-003 tests, seen failing only as a collection error.** Mutated on a scratch copy and run against the four new test files: `declined_wrongly` passing, a number for an unanswerable question graded `correct`, each of the three `check_questions` branches removed, the `declined_wrongly` failure reason changed, the `outcomes` key renamed, a decline not counted toward the submit budget, the D-9 guard off, any reason category accepted, `ask` exiting 1 on a can't-tell answer, and the as-of stamp not taken off before the cut: each made a test fail. Two mutants survived: the fallback (F-3) and taking `reason_category` from any answer rather than only on status `cannot_answer`, which is equivalent today because only an accepted `cannot_answer` puts a category in `result.answer`. The tests do catch regressions.
2. **The restored fallback `or 'wrong number'`** (`harness/evals.py:171`). Re-ruled here: correct to keep. It is the line `main` has, so it keeps failure reasons exactly as before (what the arbiter's reason assumed), and it cannot fire today. See F-3.
3. **Both-or-neither check covers only `--only`'s questions.** Yes, it covers only those. The spec and design don't settle it; the README's wording reads as the whole file. See F-1.
4. **Existing-test edits against I-1.** Read every hunk in `tests/test_eval_scorecard.py`, `tests/test_eval_cli.py`, `tests/test_config_and_evals.py`, `tests/test_answer_figures.py`, `tests/test_scorecard.py` and `tests/test_loop.py`. All are of kinds I-1 names: `graded_on` (3), the printed row and output (2, now with the outcome column and the counts line pinned exactly), the row-field list (1), the README sentence (1), the question count (12 to 16 rows, with a rename of the test to match), the tally keys (`"outcomes"` added in `test_eval_cli.py:189` and `test_scorecard.py:99-104`), and the walk-every-question tests, which now walk the questions with `[question.expected]` (`test_answer_figures.py:86-87`, `test_config_and_evals.py:33-51`). None deleted. None loosened: `test_eval_cli.py` gains an exact `Outcomes:` line and an `expected is None` check for the two new questions, and the six old ones keep their to-the-cent check. The prompt and tool-list snapshots in `test_loop.py` move to the new prompt and add the sixth tool, as I-1 allows.
5. **README: a rejected can't-tell answer counts toward the submit budget.** True. `harness/loop.py:178` (`_decline`) adds to `submit_attempts`, and every rejection goes through `_rejected` (`loop.py:206-213`), which fails the run at `max_submit_attempts`. A mutant that drops the count fails a test.
6. **Spec N-2 lags I-1.** The code follows the contract's I-1, not N-2's literal text. See F-2.
7. **Readable-code limits, measured.** An AST script (no new dependency, run from the scratchpad) over the six changed source files: no function over 40 lines, no nesting over 3. Files: `loop.py` 290, `evals.py` 227, `tools.py` 201, `__main__.py` 171, `scorecard.py` 166, `app.py` 64. Complexity: `cannot_answer_problem` 10, `loop.run` 9, `_explanation_problem` 8, `_handle` 8; no new or changed function above 10. Parameters: `app.ask` and `evals.run_evals` have 5, each with a `limit:` comment from earlier features; this branch adds no parameter to either.
8. **The scorecard holds no explanation text.** `RunRow` (`harness/scorecard.py:24-48`) has no explanation field; `grade_one` records only `outcome` and `reason_category`, and only on an accepted `cannot_answer` (`evals.py:158`). A run that fails on rejected declines carries the rejection line, whose figures and ids are capped at 5 × 24 characters (`loop.py:196`, `_named` at `loop.py:269`), and the form reply is fixed text (`tools.py:26`). Proved by `tests/test_scorecard_outcomes.py:82` and `:95`, and by verify step 6.

## Security review findings

| Finding | Addressed | Where |
|---|---|---|
| F-1 (Low) terminal control in the explanation | Yes | `__main__.py:73-83` cleans and cuts to 600, stamp after; `tests/test_ask_cannot_answer.py:99` (TC-SEC-01, GD-113) |
| F-2 (Medium) model ids echoed into records | Yes | `loop.py:192-198`; `tests/test_cannot_answer.py:298` (TC-SEC-02a), `tests/test_eval_outcomes.py:285` (TC-SEC-02b) |
| F-3 (Low) any JSON type in any field | Yes | `tools.py:103-120`, form checked before any read (`loop.py:180`); `tests/test_cannot_answer.py:59`, `:134` (TC-SEC-03, GD-115) |
| F-4 (Low) mark read by type; null expected | Yes | `evals.py:41-54`, `:129-139`, `:178`; `tests/test_eval_outcomes.py:68`, `:86` (TC-SEC-04) |
| F-5 (Low) evasion | Yes, by grading | `declined_wrongly` fails (N-1); watched in the user's real eval |
| F-6 (Low) two finishes in one turn | Yes | `loop.py:123-124`, `:143-148` (D-9); D-9 guard mutant fails a test |
| F-7, F-8 (Info) | F-8 not in scope (I-4); its ticket waits for the user | — |

## Coverage

### Requirements

| Requirement | Tested | Built | Gap |
|---|:-:|:-:|---|
| R-001..R-004 | Yes | Yes | |
| R-005 | Yes | Yes | prompt pinned to `prompt.md` |
| R-006 | Yes | Yes | |
| R-007 | Yes | Yes | F-1 (`--only`) |
| R-008..R-012 | Yes | Yes | |
| R-013 | Yes | Yes | all offline; 935 passed |
| R-014 | Yes | Yes | |

### Test plan

Every TC and TC-SEC case named in `test-plan.md` and the security hand-off has a test that passes, per the task checkpoints and the grep here; not re-traced case by case beyond the TC-SEC ones above.

## Verification and evals

Verify run-1 green on `4e04e33` (suite, launch, 8-step smoke); the only commit since is the verify record. AI feature: the offline golden cases (GD-101..GD-115) pass with the scripted model; the real-model eval at `--repeat 3` (spec success number, `evals/eval-plan.md`) has not run and is the user's.

## Architecture

The design's Architecture Changes says none; the code adds no module, dependency or store, and no ADR is contradicted. `docs/architecture.md` needs no edit.

## Verdict Rationale

No Critical or Major finding. F-1 is a wording gap in a setup check with a cheap workaround (run without `--only`), and F-2 is a spec sentence. Neither breaks a must-not or a contract invariant, so Approve, with F-1 and F-2 as follow-ups.

## Hand-off to PR Plan

### Suggested PR Groupings

| Suggested PR | Why together | Main files | Tasks | Notes |
|---|---|---|---|---|
| A: one PR | Small, one concern, no remote | all of `harness/`, `tests/`, `evals/golden.toml`, `README.md` | T-001..T-004 | The project has no remote; merge locally on the user's word |

### Cross-PR Concerns

- **Scorecards**: `graded_on` becomes `outcome`; compare refuses old against new with its existing message. No migration.

### Files Out of Scope for PRs

- None.

## What this review could not check

- The real-model eval (user's run, needs a key).
- A real pre-feature scorecard against a new one (`evals/results/` not opened); verify used a hand-made one.
- Complexity by a standard tool: no linter is installed and none was added (I-5); measured with an AST script that counts as mccabe does.
