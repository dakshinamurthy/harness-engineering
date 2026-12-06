# Conversation log: plan

Feature: gemini-provider. Append-only record of this phase.

## 2026-12-06 — phase_start (plan sandbox, bob-plan, headless)
- Read: bob-plan skill, manifest, references; feature-spec.md, technical-design.md (D1-D7), goal-contract.yaml, prompt.md, golden-data.md, progress.yaml, .sdlc/config.yaml; eval-baseline plan files for house style; harness/config.py, __main__.py, models/__init__.py, models/openai_compatible_model.py, models/anthropic_model.py, evals.py, harness.toml, README.md; tests/.
- No security-review.md (skipped by the user); spec callouts SC-001..SC-005 used instead. BoB's shared templates/ folder is missing; the skill's own text was followed. DoD waived.
- Ran the suite once to confirm the starting point: 89 passed. Checked SDK error constructors offline (openai 3.65.0, anthropic 2.17.0; both on httpx2; `anthropic.Anthropic()` builds without credentials). No network, no key read.

## 2026-12-06 — artifacts written
- user-flows.md: 5 command-line flows (1 primary, 3 error, 1 edge).
- test-plan.md: 14 cases: 8 unit, 2 integration, 3 E2E (in-process main()), 1 manual (TC-M01, the user's paid run; A1-A8 table). No Playwright.
- tasks.md: T-001 key from the environment (tracer bullet) → T-002 safe error text → T-003 README and hand-off. D5 fallback recorded as contingency C-1, not a task.

## 2026-12-06 — autonomy_decision (moderate)
- P-1 Whitespace-only variable counts as unset (spec R-001, Q2; design says "unset or empty"); a valid value is not trimmed.
- P-2 Two existing test helpers get `api_key = "sk-test-SECRET"` so the Q-B rule does not fail 6 existing test items; no assertion changes (I-1 holds).
- P-3 D5 is a contingency triggered only by TC-M01.

## 2026-12-06 — checks asked for by the orchestrator
- Keyless `openai_compatible` through `load_config`: yes. `command_line` in tests/test_eval_cli.py:46-52 (3 tests reach load_config; the --repeat refusal test stops in argparse) and in tests/test_eval_scorecard.py:226-231 (3 test items). Direct `ModelProfile(...)` builds (tests/test_scorecard.py:20) bypass load_config and are unaffected.
- Error text over 300 characters: none. No test references the Anthropic adapter or `APIStatusError`; the longest asserted reason is the fixed "Can't reach http://host:1/v1. Is the local server running?" line, which D4 does not touch.

## 2026-12-06 — differences and open questions returned to the orchestrator
- Design vs spec: `init-data` with `--model gemini` is stopped too (D2; spec named ask and eval); exit code is 2 via ConfigError (spec: non-zero, ValueError); design says "unset or empty", spec adds whitespace (P-1).
- Design vs code: the design's "no keyless openai_compatible profile exists" holds for harness.toml but not for the tests (P-2). Design counts about 12 tests; the plan has 13 automated cases.
- Open for the user: confirm P-2 (editing two existing test helpers); add `.env` to `.gitignore` (SC-005 left it to design, design is silent; `.gitignore` holds only `.venv/`).

## 2026-12-06 — approval
- Arbiter: P-1 inside; P-2, P-4, P-0 edge; P-3 (.env in .gitignore) outside, asked the user with recommendation yes; eval-plan skip recommended.
- user (verbatim): "Yes, start T-001"
