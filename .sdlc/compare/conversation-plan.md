# Conversation log: plan

Feature: compare. Append-only record of this phase.

## 2026-12-07 — phase_start (plan sandbox, bob-plan, headless)
- Read: bob-plan skill and manifest; feature-spec.md, technical-design.md (D1-D6), goal-contract.yaml, progress.yaml, definition-of-done.yaml; gemini-provider plan files for house style; harness/__main__.py, harness/scorecard.py, README.md, tests/test_scorecard.py, tests/test_eval_cli.py, tests/test_api_key_env.py.
- No security-review.md (skipped by the user); spec callouts SC-001 and SC-002 used instead. BoB's shared templates/ folder is missing; the skill's own text was followed.
- Ran the suite once: 125 passed (87 test functions). Checked offline that `argparse` calls `os.environ.get` (through `gettext`) while parsing on Python 3.12. No network, no key or environment value read, `evals/results/` and `runs/` not opened.

## 2026-12-07 — artifacts written
- user-flows.md: 6 command-line flows (1 primary, 2 error, 3 edge).
- test-plan.md: 23 cases: 12 unit, 5 integration, 5 E2E (in-process main()), 1 manual (TC-M01, the user's own free run). No Playwright, no paid case.
- tasks.md: T-001 comparison end to end (tracer bullet) → T-002 refusals → T-003 notices, failure reasons, cleaning, README.

## 2026-12-07 — autonomy_decision (moderate)
- P-1 Header shows name and model (design); each differing profile field is a notice; `setups match` when nothing differs (spec R-007).
- P-2 Check order: readable → JSON object → schema_version → status → fields, so an unfinished scorecard is not reported as missing 'runs'.
- P-3 `expected` compared exactly, first row per question.
- P-4 The "no environment read" proof sits below main(), because argparse reads the environment itself.
- P-5 Change in points from the counts; tokens as whole numbers with separators (design), not `1200.0` (spec example).
- P-6 Caution line names both run counts when repeats differ.
- P-7 Paths shown as typed; other read errors use the "is not a scorecard" line.

## 2026-12-07 — definition of done, phases.plan
- Two to five test-first tasks: met (3).
- Every requirement and decision maps to a task and at least one test: met (R-001..R-009, Q-A, Q-B, D1..D6; test-plan.md Traceability).

## 2026-12-07 — differences and open questions returned to the orchestrator
- Spec vs design: refusals for a pair say "the two scorecards", not both file names (design wins); reasons cut to 120 characters (design only); token format (P-5); profile fields and the "nothing differs" line are in the spec only (P-1); spec says "existing 87" tests, the suite reports 125 items.
- Spec vs code: R-006's given "os.environ.get raises" cannot hold through main() (P-4).
- Design vs code: none in the files it touches; the design's 150 lines for compare.py is likely low (limit 300).
- Open for the user: none blocking. To confirm: P-1 and P-4.

## 2026-12-07 — approval
- Arbiter: P-1,2,3,5,6,7 inside; P-8 edge; P-0 (agent approves plan) and P-4 (R-006 test replaced) outside, asked the user with recommendations.
- user (verbatim): "Yes, start T-001"
