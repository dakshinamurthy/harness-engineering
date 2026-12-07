# Conversation log: plan

Feature: explanation-check. Append-only record of this phase.

## 2026-12-07 — phase_start (plan sandbox, bob-plan, headless)
- Read: bob-plan skill, manifest and references; feature-spec.md, technical-design.md (D1-D8), prompt.md, golden-data.md/.json, goal-contract.yaml, progress.yaml, definition-of-done.yaml; compare's plan files for house style; harness/loop.py, checks.py, tools.py, scorecard.py, evals.py, compare.py, compare_read.py, compare_text.py, sql_runner.py; tests/test_loop.py, test_eval_scorecard.py, test_eval_cli.py, test_compare.py, conftest.py; README.md.
- No security-review.md (skipped by the user); spec callouts SC-001 to SC-003 used instead. BoB's shared templates/ folder is missing; the skill's own text was followed.
- Ran the suite once: 233 passed. No network, no key or environment value read, `evals/results/` and `runs/` not opened.
- Not done: a script that built a temporary warehouse to compare its results with the golden rows was refused by the permission system and was not retried. TC-003 makes that comparison at build.

## 2026-12-07 — artifacts written
- user-flows.md: 8 flows (2 primary, 1 alternative, 2 error, 3 edge).
- test-plan.md: 27 cases: 14 unit, 8 integration, 4 E2E (in-process main() or run_evals), 1 manual (TC-M01, the user's paid run). No Playwright.
- tasks.md: T-001 figure rules on the golden cases → T-002 the gate in the loop → T-003 prompt and tool text → T-004 scorecard, eval, compare, README.

## 2026-12-07 — autonomy_decision (moderate)
- P-1 Golden results are built from the JSON rows; a guard test checks three runnable queries against the test warehouse. (Returned to the user: interprets D7.)
- P-2 The 24 cases run through the functions (T-001) and through the loop (T-002); reject cases are submitted twice with the budget of 2.
- P-3 Non-text answer or caveats: rejected with "answer must be text and caveats must be a list of text."; not a text rejection. (Returned to the user: new wording the model sees.)
- P-4 `RunRow.text_rejections` last, default 0; `ROW_FIELDS` gains it. (Returned to the user: R-005 says no assertion changes.)
- P-5 The compare notice shows the checks comma-joined, built in compare.py; a hand-edited value is shown cleaned, never refused.
- P-6 Prompt and description text held as test literals, checked against the code and against prompt.md; rule 6 on one source line.

## 2026-12-07 — definition of done, phases.plan
- Two to five test-first tasks: met (4).
- Every requirement and decision maps to a task and at least one test: met (R-001..R-010, Q-A..Q-E, D1..D8; test-plan.md Traceability).

## 2026-12-07 — checks asked for
- (a) No existing test submits text or caveats holding a checked figure: every submit goes through `submit()` (tests/test_loop.py:40-42). What does break without an edit: `list(row) == ROW_FIELDS` at tests/test_eval_scorecard.py:82 and tests/test_eval_cli.py:155 (P-4).
- (b) The golden SQL cannot be run as written (placeholders in 20 of 24 cases; JSON has no Decimal), so results are hand-built from the file's rows (P-1).
- (c) No existing test asserts prompt or description text. Rule 6 is one 379-character line (longest today 119); the tool description is about 250 characters, split across source lines as today.

## 2026-12-07 — differences and open questions returned to the orchestrator
- Spec vs design (design wins): non-text answer is rejected (D2), not "checked in its text form" (R-006); the rules live in a new module (D1), not checks.py; compare_text.py unchanged, so the R-009 wording comes from compare.py (P-5); the design's "about 45 tests" is 26 test cases, several parametrized.
- Contract vs design: G-3 lists compare_read.py and compare_text.py; the design leaves both unchanged, and so does the plan.
- Open for the user: P-1, P-3, P-4, each with a recommended yes.

## 2026-12-07 — approval
- Arbiter: P-2,3,5,6 inside; P-4, P-7 edge; P-1 outside, asked the user with a recommendation; eval-plan skip recommended.
- user (verbatim): "Yes, start T-001". Design amendment A1 recorded.
