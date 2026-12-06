# Gemini provider - Task Breakdown

Date: 2026-12-06 · Inputs: [technical-design.md](technical-design.md), [user-flows.md](user-flows.md), [test-plan.md](test-plan.md)

## TL;DR

- **3 tasks**, all small. **T-001 is the tracer bullet**: `harness --model gemini eval` takes its key from the environment end to end, with a scripted model.
- **Critical path**: T-001 → T-002 → T-003 → the user's own run (TC-M01).
- **Most risk**: T-001 (the "neither" rule touches two existing test helpers) and what no task can prove: Google accepting the tool schema (contingency C-1).
- Each task is test-first and leaves the suite green (89 today). All tests offline.

## Dependency Graph

```mermaid
graph LR
    T001[T-001 key from the environment] --> T002[T-002 safe error text]
    T002 --> T003[T-003 README]
    T003 --> M[TC-M01 user's run]
    M -. only if the schema is rejected .-> C1[C-1 tool schema fallback]
```

## Task List

| ID | Title | Blocked by | Complexity | Status |
|----|-------|-----------|-----------|--------|
| T-001 | The `gemini` profile reads its key from the environment; a wrong key setup stops with one line | None | S | done |
| T-002 | Server error text is cleaned before it becomes a failure reason | T-001 | S | pending |
| T-003 | README shows how to run Gemini; hand over the user's one-question run | T-001, T-002 | S | pending |

T-002 needs T-001 because TC-010 loads its key through `load_config`. T-003 comes last so the README never invites a real run before error text is safe.

## Rules for every task

- Write the listed tests first, see them fail, then make them pass. The whole suite stays green.
- Code limits: functions ≤ 40 lines, files ≤ 300, nesting ≤ 3, complexity ≤ 10, ≤ 4 parameters.
- Tests are offline. The only key value anywhere is `sk-test-SECRET`; the environment is set and cleared with `monkeypatch` only.
- Hard stops (goal contract): no git action, no paid call, never read or print the real key, no change to an approved requirement or decision, checkpoint after each task.
- No new dependency. No change to the prompt, tools, loop, checks or golden questions. Errors stay visible: `main()` catches `ConfigError` only.

---

## T-001: The `gemini` profile reads its key from the environment

**Covers:** R-001, R-002, R-003 (passing run), R-005, R-006, Q-B, D1, D2, D3, D6, D7 · **Flows:** UF-001, UF-002, UF-003, UF-005 · **Tests:** TC-001 to TC-008, TC-012

**Files**

| File | Change |
|---|---|
| `tests/test_api_key_env.py` (new) | TC-001 to TC-008, TC-012 |
| `tests/test_eval_cli.py`, `tests/test_eval_scorecard.py` | P-2: `api_key = "sk-test-SECRET"` in the two `command_line` helpers; nothing else |
| `harness/config.py` | `ConfigError(ValueError)`; `ModelProfile.api_key_env: str = ""`; `_with_api_key(profile)` with the three rules, called by `load_config` after the `--model-id` override; `import os` |
| `harness/__main__.py` | `main()` wraps `load_config` in `try/except ConfigError`: `harness: error: <message>` on stderr, return 2 |
| `harness.toml` | `[models.gemini]` per D7, with a comment that the key is exported in the shell |

**Acceptance criteria**

- [ ] With the variable set, `load_config(..., "gemini", "other-id")` returns the key in memory and model `other-id`; the OpenAI client is built with that key.
- [ ] Unset, empty or whitespace-only: `ConfigError` with the design's message; via `main()` exit 2, one stderr line, no session, no file, for `eval`, `ask` and `init-data`.
- [ ] Both set → refused. `openai_compatible` with neither → refused. Messages are the design's; no key value in any of them.
- [ ] `claude` and `local` load as today with the variable unset; an unknown profile still raises `ValueError`.
- [ ] A passing scripted `--model gemini eval` leaves no key in scorecard, trace or console; `public_profile` is untouched.
- [ ] The 89 existing tests pass, with only the two helper lines changed.

**Notes:** `_with_api_key` order: both → neither (only for `openai_compatible`) → read the variable. Rebuild the frozen profile the way `load_config` does for `--model-id`.

## T-002: Server error text is cleaned before it becomes a failure reason

**Covers:** R-003 (failed run), R-004, D4 · **Flow:** UF-004 · **Tests:** TC-009, TC-010, TC-011

**Files**

| File | Change |
|---|---|
| `tests/test_error_text.py` (new) | TC-009, TC-010, TC-011 |
| `harness/models/__init__.py` | `safe_error_text(text, key)`: replace a non-empty key with `[key removed]`, then cut to 300 characters; a comment says why (R-004) |
| `harness/models/openai_compatible_model.py` | Line 80: `safe_error_text(error.message, self.profile.api_key)` |
| `harness/models/anthropic_model.py` | Lines 43 and 47: `safe_error_text(..., "")` |

**Acceptance criteria**

- [ ] Replace happens before the cut, so a key lying across character 300 leaves no fragment.
- [ ] A 2,000-character server error holding the key gives `Model server error 400: ` + at most 300 characters, with no key in the scorecard row, `summary.failure_reasons`, the trace or the console.
- [ ] Anthropic status and connection error text is cut to 300 characters; short messages and the status code are unchanged. The fixed "No Anthropic credentials" and "Can't reach <url>" messages are untouched.

## T-003: README shows how to run Gemini; hand over the user's run

**Covers:** R-007, SC-005 · **Tests:** TC-013; hands over TC-M01

**Files**

| File | Change |
|---|---|
| `tests/test_api_key_env.py` | TC-013 |
| `README.md` | Gemini section: `export GEMINI_API_KEY=...` in the shell (never in a file in the repository); `--model gemini eval --only emea-march` first; then the full eval; `--model-id` for another model name. Intro line names Gemini as a third option. |

**Acceptance criteria**

- [ ] README names the variable and shows the three commands; contains no key value; still says scorecards hold no API key.
- [ ] The checkpoint message gives the user TC-M01's commands and its A1–A8 table. The agent does not run it.

---

## Contingency (not a task)

**C-1 (D5):** if TC-M01 fails with a 400 naming the tool schema, drop `additionalProperties` in `_function_spec` only, test-first, and the user reruns. See [test-plan.md](test-plan.md).

## Coverage check

Every automated case belongs to exactly one task: T-001 has TC-001 to TC-008 and TC-012; T-002 has TC-009 to TC-011; T-003 has TC-013. R-001 to R-007, Q-B and D1 to D7 each map to a task and at least one case (test-plan.md, Traceability); D5 maps to TC-M01 and C-1 only.
