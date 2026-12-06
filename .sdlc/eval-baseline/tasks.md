# Eval baseline - Task Breakdown

Date: 2026-12-06 · Inputs: [technical-design.md](technical-design.md), [user-flows.md](user-flows.md), [test-plan.md](test-plan.md)

## TL;DR

- **5 tasks**, all small. T-001 and T-002 can start at once and prepare the ground; **T-003 is the tracer bullet**: `harness eval` writes a scorecard end to end.
- **Critical path**: T-001 or T-002 → T-003 → T-004.
- **Most risk**: T-003 (file claiming, safe names, no secrets) and T-004 (the summary must agree with its rows).
- Each task is built test-first and leaves the whole suite green. All tests are offline.

## Summary

| Metric | Value |
|--------|-------|
| **Total tasks** | 5 |
| **Complexity** | S: 4, M: 1 |
| **Starting frontier** | T-001, T-002 |
| **Stack** | backend (Python, pytest) for every task |

## Dependency Graph

```mermaid
graph LR
    T001[T-001 run measurements] --> T003[T-003 eval writes a scorecard]
    T002[T-002 trace labels, public profile] --> T003
    T003 --> T004[T-004 repeats, summary, exit code]
    T003 --> T005[T-005 code version, README]
```

## Task List

| ID | Title | Blocked by | Complexity | Status |
|----|-------|-----------|-----------|--------|
| T-001 | A run reports its seconds, rejected answers, tool errors and recovered tool calls | None | S | pending |
| T-002 | Traces can carry a label and never hold the API key | None | S | pending |
| T-003 | `harness eval` writes a scorecard that is claimed first, safely named and secret-free | T-001, T-002 | M | pending |
| T-004 | `--repeat N` runs every question N times and the scorecard gains its summary | T-003 | S | pending |
| T-005 | The scorecard records the code version; README shows how to use it | T-003 | S | pending |

## Rules for every task

- Write the listed tests first, see them fail, then make them pass. Existing tests stay green.
- Code limits: functions ≤ 40 lines, files ≤ 300, nesting ≤ 3, complexity ≤ 10, ≤ 4 parameters.
- No new dependency. No change to the system prompt, tools, checks, budgets or golden questions.
- Tests reuse `ScriptedSession`, `call` and `submit` from `tests/test_loop.py` (import them; move them to a shared helper module only if the import does not work) and the fixtures in `tests/conftest.py`.
- Scorecards go to `config.root / "evals/results"` and traces to `config.root / "runs"`, so tests with a temporary root never write into the repo.
- Errors stay visible: a clash, a bad path or an unknown question id raises with a clear message, like config errors do today. Nothing is caught and dropped.

---

## Task Details

### T-001: A run reports its seconds, rejected answers, tool errors and recovered tool calls

| Field | Value |
|:------|:------|
| **Blocked by** | None |
| **Status** | pending |
| **Complexity** | S |
| **Test Cases** | TC-012, TC-013 |
| **Golden Cases** | — |
| **Requirements / Decisions** | R-001 · D1 |

**What it delivers:** every `RunResult` carries the four new measurements, so an eval can read them without opening a trace.

**Acceptance Criteria:**
- [ ] `RunResult` has `seconds`, `rejected_answers`, `tool_errors`, `recovered_tool_calls`, all defaulting to 0.
- [ ] `AgentRun` counts tool errors on the result (its own `tool_errors` attribute is gone); the `max_tool_errors` budget behaves as before.
- [ ] `rejected_answers` rises on each rejected `submit_answer`; a rejection is not a tool error. `submit_attempts` stays as the budget counter.
- [ ] `recovered_tool_calls` rises by the number of calls in a turn marked `recovered_from_text`.
- [ ] `run_agent` sets `seconds` with `time.monotonic`, also for failed runs.
- [ ] `SYSTEM_PROMPT` and `NUDGE` are unchanged. `harness ask` prints what it prints today.

**Likely files:** `harness/loop.py`, `tests/test_loop.py`

**Files changed:** *(filled in by build)*

### T-002: Traces can carry a label and never hold the API key

| Field | Value |
|:------|:------|
| **Blocked by** | None |
| **Status** | pending |
| **Complexity** | S |
| **Test Cases** | TC-014, TC-017, TC-SEC-002 |
| **Golden Cases** | — |
| **Requirements / Decisions** | R-012 (names), R-008 and R-011 (the profile function) · D2, D3, D10 |

**What it delivers:** two runs of one question in the same second can have different trace files, and a trace no longer contains the profile's `api_key`.

**Acceptance Criteria:**
- [ ] `Trace(folder, question, echo, label="")`: a label is appended to the file name as `-<label>`; with no label the name is exactly today's.
- [ ] `ask(config, question, echo=True, trace_label="")` passes the label through. `harness ask` passes none.
- [ ] `public_profile(profile) -> dict` in `harness/config.py` returns exactly name, provider, model, effort, max_tokens, fallbacks, recover_text_tool_calls, base_url. Fields are listed one by one; the profile is never dumped whole.
- [ ] `base_url` loses any `user:password@` part and any query string; a plain URL and an empty one are returned unchanged.
- [ ] `run_start` logs `public_profile(config.model)` (security: SC-001).

**Likely files:** `harness/trace.py`, `harness/app.py`, `harness/config.py`, `tests/test_config_and_evals.py`, `tests/test_loop.py` or a new `tests/test_trace.py`

**Files changed:** *(filled in by build)*

### T-003: `harness eval` writes a scorecard that is claimed first, safely named and secret-free

| Field | Value |
|:------|:------|
| **Blocked by** | T-001 (row fields), T-002 (`public_profile`, trace label) |
| **Status** | pending |
| **Complexity** | M |
| **Test Cases** | TC-004 (E2E-004), TC-007, TC-008, TC-009, TC-010, TC-011, TC-015, TC-SEC-001, TC-SEC-003 |
| **Golden Cases** | GD-004 |
| **Requirements / Decisions** | R-003, R-004, R-008, R-011 (profile, limits, repeat) · D5, D6, D7, D9 · plan decisions P-1, P-2 |

**What it delivers:** the tracer bullet. Running `harness eval` (one run per question, as today) leaves a complete scorecard file with one row per run and the setup that produced it, and prints its path.

**Acceptance Criteria:**
- [ ] New `harness/scorecard.py` with `RunRow`, `scorecard_path(folder, profile, started)`, `claim(path, setup)` and `finish(path, setup, rows)`.
- [ ] `RunRow` holds the 16 fields of R-004: question_id, repeat, passed, expected, headline_value, steps, tool_calls, warnings, rejected_answers, tool_errors, recovered_tool_calls, input_tokens, output_tokens, seconds, failure_reason, trace. `Grade` is removed; `__main__.py` reads rows.
- [ ] `failure_reason` is empty when passed, the run's reason when it failed, `"wrong number"` when it answered with a non-matching value. `input_tokens` and `output_tokens` are null when the run reported no usage. `trace` is the file name only.
- [ ] File name is `<YYYYmmdd-HHMM>-<profile>-<model>.json`; in the profile and model parts every character outside `A-Za-z0-9.-` becomes `-`; a resolved path outside the results folder raises (security: SC-002).
- [ ] Order in `run_evals`: select questions (none selected is an error, P-1) → compute every expected value (P-2) → claim → run → finish → print the path.
- [ ] `claim` creates the folder if needed and creates the file exclusively with `schema_version: 1`, `status: "incomplete"`, `started_at` and `setup`. An existing file raises and is left unchanged; no run starts (D9).
- [ ] `finish` writes the full scorecard to a temporary file in the same folder and replaces the claimed file; `status` becomes `"complete"`. In this task the file has `runs`; `summary` arrives in T-004.
- [ ] `setup` holds `profile` (from `public_profile`), `limits`, `repeat` (1 for now) and `question_ids`. The file contains no `api_key` field or value (security: SC-001).
- [ ] Each run's trace is labelled `r1`. An unexpected exception propagates and leaves the file `incomplete`.
- [ ] Exit code rule unchanged: 0 only when every row passed.

**Likely files:** `harness/scorecard.py` (new), `harness/evals.py`, `harness/__main__.py`, new `tests/test_scorecard.py`, `tests/test_config_and_evals.py`

**Files changed:** *(filled in by build)*

### T-004: `--repeat N` runs every question N times and the scorecard gains its summary

| Field | Value |
|:------|:------|
| **Blocked by** | T-003 |
| **Status** | pending |
| **Complexity** | S |
| **Test Cases** | TC-001 (E2E-001), TC-002 (E2E-002), TC-003 (E2E-003), TC-005, TC-006, TC-016 |
| **Golden Cases** | GD-001, GD-002, GD-003, GD-005 |
| **Requirements / Decisions** | R-002, R-005, R-006, R-007, R-009, R-010, R-012 (rows name different traces) · D4 · plan decision P-3 |

**What it delivers:** the feature the user asked for: `harness eval --repeat 3` runs 15 times and the scorecard shows pass rates, averages and failure reasons.

**Acceptance Criteria:**
- [ ] `eval --repeat N`, default 1. The parser's type refuses values below 1 and non-numbers with an error naming `--repeat`, before the config is loaded (D4).
- [ ] `run_evals(config, path, only, repeat)` runs each selected question `repeat` times; rows carry repeat 1..N; traces are labelled `r1`..`rN`; `setup.repeat` is N.
- [ ] Before the first run one line states the number of runs (questions × repeats), the profile and the model (P-3, SC-003).
- [ ] One printed line per run with PASS or FAIL, the question id and the repeat number; then the scorecard path and the overall count.
- [ ] `summarise(rows)` returns `overall` and `per_question`, each with passed, total, pass_rate, avg_steps, avg_input_tokens, avg_output_tokens, avg_seconds; and `failure_reasons` as reason → count.
- [ ] Token averages skip rows with null tokens; an average over no rows is null.
- [ ] A failed run (model unavailable, refusal, budget, wrong number) becomes a failed row and the eval carries on; the scorecard is still completed.
- [ ] Exit code 0 only when every run passed.

**Likely files:** `harness/scorecard.py`, `harness/evals.py`, `harness/__main__.py`, `tests/test_scorecard.py`, new `tests/test_eval_cli.py`

**Files changed:** *(filled in by build)*

### T-005: The scorecard records the code version; README shows how to use it

| Field | Value |
|:------|:------|
| **Blocked by** | T-003 |
| **Status** | pending |
| **Complexity** | S |
| **Test Cases** | TC-018, TC-019 |
| **Golden Cases** | — |
| **Requirements / Decisions** | R-011 (commit) · D8 |

**What it delivers:** every scorecard says which harness code produced it, and whether that code had uncommitted edits.

**Acceptance Criteria:**
- [ ] `code_version(root)` returns `{"commit": <hash>, "dirty": <bool>}` from `git rev-parse HEAD` and `git status --porcelain`, run in `root`.
- [ ] It catches only a missing git binary and a non-zero exit, and then returns nulls for both. The eval still runs.
- [ ] `setup.code` is in the claimed and the finished file.
- [ ] `README.md` gains the `--repeat` example and where scorecards are written. `.gitignore` needs no change (`evals/` is already not ignored); confirm and leave it.

**Likely files:** `harness/scorecard.py`, `harness/evals.py`, `tests/test_scorecard.py`, `README.md`

**Files changed:** *(filled in by build)*

---

## Coverage check

| | Task |
|---|---|
| R-001 | T-001 |
| R-002 | T-004 (T-003 for `--only`) |
| R-003 | T-003 |
| R-004 | T-003 |
| R-005 | T-004 |
| R-006 | T-004 |
| R-007 | T-004 (null row fields in T-003) |
| R-008 | T-002, T-003 |
| R-009 | T-004 |
| R-010 | T-004 |
| R-011 | T-002, T-003, T-005 |
| R-012 | T-002, T-004 |
| D1 | T-001 |
| D2, D3, D10 | T-002 |
| D5, D6, D7, D9 | T-003 |
| D4 | T-004 |
| D8 | T-005 |

All 22 automated test cases belong to exactly one task: T-001 has 2, T-002 has 3, T-003 has 9, T-004 has 6, T-005 has 2. TC-M01 (the real Claude baseline) is manual and happens after merge. All five golden cases are placed.

## Notes

- **Evals**: this feature is itself the eval harness, and `evals/eval-plan.md` does not exist yet (the eval-plan phase follows this one). No eval criteria are linked to tasks; the first real baseline is TC-M01.
- **Prefactoring**: none needed as a separate task. T-001 and T-002 are small, independent behaviour changes that T-003 builds on.

## Amendments approved in the plan phase (2026-12-06, user: "Accept and approve")

These override anything above or in the spec that disagrees.

- **A1 File name has seconds**: `evals/results/<YYYYmmdd-HHMMSS>-<profile>-<model>.json` (was `HHMM`), so a rerun in the same minute is not refused.
- **A2 `graded_on`**: the setup record holds `"graded_on": "headline_value"`.
- **A3 No upper bound on `--repeat`**; one line before the first run prints the run count, profile and model (P-3).
- **A4 Empty selection** (unknown `--only`): error before the claim, no file written (P-1).
- **A5 Claim order**: all expected values are computed before the file is claimed (P-2).
- `.gitignore` needs no change.
