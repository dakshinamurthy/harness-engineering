# Tasks and test plan: model-retry

> Status: approved by the user on 2026-12-07 ("Yes"), including P-3 (one existing test line changes), the test plan folded into this file, and P-5. Spec: feature-spec.md. Design: technical-design.md (D1 to D12).

## TL;DR

- **3 tasks**, each test-first. T-002 is the first one a user can see: a refused call waits and the run goes on.
- **Critical path**: T-001 → T-002 → T-003.
- **Most risk**: T-002 (the retry rule and the loop's one failure path).
- All tests are offline and wait no real time.

| ID | Task | Needs | Size | Status |
|---|---|---|---|---|
| T-001 | Failures say what they are; retry settings load | - | M | done |
| T-002 | A temporary refusal waits and is retried; the trace and the run result show it | T-001 | M | done |
| T-003 | Scorecards record the retries; README | T-002 | S | todo |

## Plan decisions

| ID | Decision | Why |
|---|---|---|
| P-1 | The retry rule is tested in a new file, `tests/test_model_retry.py`, using the existing `ScriptedSession` from `tests/test_loop.py`, which already raises a scripted exception (`tests/test_loop.py:23-27`). Adapter and config tests go in a new file, `tests/test_model_errors.py`. | No existing test file's helpers change. |
| P-2 | `tests/conftest.py` gains one autouse fixture, `no_real_waiting`, that replaces `harness.model_retry.wait` with a recorder and yields the list of seconds asked for (D5). It is added in T-002, when the module exists. | No test can sleep. Existing fixtures are untouched. |
| P-3 | `ROW_FIELDS` in `tests/test_eval_scorecard.py:20-22` gains `"model_retries", "retry_wait_seconds"` at the end. This is the one existing test line that changes. | The same change the user approved for `text_rejections` (explanation-check P-4): the assertion stays an exact comparison. |
| P-4 | No existing test hits a retried status through the loop: the one 5xx test calls `session.step()` directly (`tests/test_error_text.py:91-95`), the 400 that goes through `main` (`tests/test_error_text.py:48-72`) is not a retried status, and the loop-level outage tests raise `ModelUnavailable` with no status or a connection error, neither of which is retried. So no existing assertion changes besides P-3. If the build finds one, it stops and reports. | Checked before planning. |
| P-5 | The verify step's command-line run is a short script under the scratchpad, not in the repo: it replaces `model_retry.wait`, scripts a session with one 429, runs `harness eval` through `main()` with its config, scorecards and traces in a temporary folder, and prints the scorecard row. "From the command line" in the contract is met by this script calling `main()`, since a real command line would need a real model. | The contract's `verified_means`; nothing test-only is added to the product. |

## T-001: Failures say what they are; retry settings load

**Covers:** R-003 (reasons unchanged), R-005, D2, D4, D6, D7 · **Tests:** TC-001 to TC-007

| File | Change |
|---|---|
| `tests/test_model_errors.py` (new) | TC-001 to TC-007 |
| `harness/models/__init__.py` | `ModelUnavailable(message, status=None, retry_after=None)`, `str()` unchanged; `retry_after_seconds(headers)` |
| `harness/models/openai_compatible_model.py`, `harness/models/anthropic_model.py` | `max_retries=0`; status errors carry `status` and `retry_after` |
| `harness/config.py`, `harness.toml` | The two `Limits` fields, `_check_retry_settings`, the settings shown under `[limits]` |

| Test | Proves |
|---|---|
| TC-001 | A 429 from each adapter gives `ModelUnavailable` with `status` 429 and today's message text |
| TC-002 | `retry-after: 40` gives `retry_after` 40.0; a date, junk, a negative value or no header gives None |
| TC-003 | A connection error and a missing credential give `status` None and today's messages |
| TC-004 | Each adapter builds its client with `max_retries=0` |
| TC-005 | Defaults are 3 and [15, 30, 60]; values in `harness.toml` are loaded |
| TC-006 | Bad settings (negative or fractional count, a bool, an empty list, a zero or negative wait, text) each give `harness: error:` and exit 2 |
| TC-007 | A scorecard's `setup.limits` holds both settings (the existing limits assertion passes unchanged) |

**Acceptance:** every existing failure reason is byte for byte as today. The SDKs' own retries are off from this commit and the harness's arrive in T-002, so between the two commits the branch has no retry at all; only the branch tip is verified, reviewed and merged.

## T-002: A temporary refusal waits and is retried

**Covers:** R-001, R-002, R-003, R-004, R-006 (trace and `RunResult`), R-007, D1, D3, D5, D8, D9, D10 (`RunResult`), D11, D12 · **Tests:** TC-008 to TC-018

| File | Change |
|---|---|
| `tests/conftest.py` | The `no_real_waiting` fixture (P-2) |
| `tests/test_model_retry.py` (new) | TC-008 to TC-018 |
| `harness/model_retry.py` (new, about 50 lines) | `TEMPORARY_STATUSES`, `RETRY_AFTER_CAP`, `wait`, `Waited`, `step_with_retries` |
| `harness/loop.py` | Calls `step_with_retries`; `RunResult.model_retries`, `retry_wait_seconds` |

| Test | Proves |
|---|---|
| TC-008 | 429 then success: answered, steps as without the failure, one retry, a wait of 15 |
| TC-009 | Each of 429, 500, 502, 503, 504, 529 is retried; each of 400, 401, 403, 404 and status None fails after one call with the reason unchanged |
| TC-010 | Three failures then success: waits 15, 30, 60 |
| TC-011 | Retry-after 40 on the first failure: wait 40. Retry-after 900: wait 120. Retry-after 5: wait 15 |
| TC-012 | A user schedule of [200] is not capped; more retries than entries repeat the last entry |
| TC-013 | Four 429s with 3 retries: failed, reason ends ` (after 3 retries)`, four calls, `model_retries` 3, `retry_wait_seconds` 105 |
| TC-014 | `max_model_retries = 0`: the first 429 fails the run with today's reason, no wait |
| TC-015 | A 429 then a 401: failed with the 401's reason as today, `model_retries` 1 |
| TC-016 | Each retry writes a `model_retry` trace event with attempt, status, wait_seconds and reason, and prints `429: waiting 15s (retry 1 of 3)` when echo is on |
| TC-017 | A reason that held a key reaches the event, the printed line and the final reason only in its cleaned form |
| TC-018 | A run with no failure has both counts 0 and writes no `model_retry` event; `seconds` is untouched by the fake wait |

**Acceptance:** `harness/loop.py`'s `run` stays under 40 lines; the loop keeps one failure path; no test sleeps.

## T-003: Scorecards record the retries; README

**Covers:** R-006 (rows), R-008, D10 (rows) · **Tests:** TC-019 to TC-022

| File | Change |
|---|---|
| `tests/test_eval_scorecard.py` | `ROW_FIELDS` (P-3); TC-019 to TC-021 appended |
| `harness/scorecard.py`, `harness/evals.py` | `RunRow.model_retries: int = 0`, `retry_wait_seconds: float = 0` as the last fields; `grade_one` copies them |
| `README.md` | What is retried, the defaults, how to change them, the two fields; TC-022 |

| Test | Proves |
|---|---|
| TC-019 | A scripted `main()` eval with one 429 then a correct answer: exit 0, PASS, the row has `model_retries` 1 and `retry_wait_seconds` 15, printed lines in today's format |
| TC-020 | A run that gives up is a failed row with the ` (after 3 retries)` reason and its counts |
| TC-021 | Both fields are last, default 0, and `schema_version` is 1 |
| TC-022 | The README names the retried statuses, both settings and both fields |

**Acceptance:** `harness/compare.py`, `compare_read.py` and `compare_text.py` are unchanged.

## Coverage

R-001: T-002 · R-002: T-002 · R-003: T-001, T-002 · R-004: T-002 · R-005: T-001, T-002 (TC-014) · R-006: T-002, T-003 · R-007: T-002 · R-008: T-003 and every task's offline tests. D1, D3, D5, D8, D9, D11, D12: T-002 · D2, D4, D6, D7: T-001 · D10: T-002, T-003. Q-A: TC-010, TC-011 · Q-B: TC-003, TC-009 · Q-C: TC-018 · Q-D: no code · Q-E: TC-004.
