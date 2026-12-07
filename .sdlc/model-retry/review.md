# Code Review: model-retry

> Branch `feature/model-retry` at 8ee82d7 against `main` (c83a5f4), 4 commits. Reviewer: an independent model that did not write the code. Suite: 302 passed. Verify: completed on its offline part (progress.yaml); the real-model run is the user's and not a merge condition. Security review was skipped by the user, so there are no security-review findings to trace.

## TL;DR

- **Request Changes.** The one finding that matters: pressing Ctrl-C during a retry wait prints a traceback that holds the provider's raw error text, uncleaned, so a key the server echoed reaches the terminal (R-007, I-6). Reproduced.
- Counts: 0 critical, 1 major, 4 minor, 4 notes.
- Before merge: move the wait out of the `except` block (and add a test). Put the minor findings to the user.

## Verdict: Request Changes

## Summary

The retry rule matches the spec. The retry count, the schedule with a repeating last entry, the retry-after cap (applied only to the provider's value), the statuses retried, `max_model_retries = 0`, a 401 after a 429, the counts on a failed run and the step counter are all correct. The adapters keep every failure message exactly as on `main`. Resending after a failed `step()` is safe in both sessions, because history is only appended after a successful call. Old scorecards still load and compare. The one real defect is where the wait happens: it runs inside the `except` block, so any exception raised during the wait chains back to the uncleaned SDK error.

## Findings

| # | Severity | Category | File | Line | Finding | Suggestion |
|---|----------|----------|------|------|---------|------------|
| 1 | Major | Security (R-007, I-6, CWE-532) | harness/model_retry.py | 42-46 | `trace.notice(...)` and `wait(seconds)` run inside `except ModelUnavailable as error:`. If the wait raises, Python prints the full context chain, and that chain includes the original `openai.APIStatusError`, whose message is the raw response body. The likeliest cause is KeyboardInterrupt, since the spec's Q-D answer is "Ctrl-C works" and A1 now invites it with "waiting 60s". An OverflowError (see #2) does the same. `main()` does not catch either. On `main` no code ran inside that handler, so this path is new. **Ran:** a scripted 429 whose message holds `FAKE_KEY`, with `wait` raising KeyboardInterrupt; `traceback.format_exception` contains the raw key (scratch `test_interrupt.py`). | Leave the `except` block before waiting: keep `error` in a variable, then call `trace.notice` and `wait` after the try/except. Add a test that a KeyboardInterrupt in `wait` leaves no raw key in the formatted traceback. |
| 2 | Minor | Correctness / config (R-005) | harness/config.py | 93-97 | `_is_positive_number` accepts any finite value, so `model_retry_waits = [1e300]` loads. At the first retry, `time.sleep` raises `OverflowError: timestamp out of range for platform time_t`. That crashes the eval with a traceback (and the chained key text of #1) and leaves the scorecard incomplete, where a bad setting should give a `ConfigError` with exit 2. **Ran:** the setting loads; `run(...)` with the real `time.sleep` raises OverflowError. | Put an upper bound on each wait in validation (for example at most 3600 s, with that in the message). |
| 3 | Minor | Design gap / behaviour change (R-003, R-005, Q-B, Q-E) | harness/models/openai_compatible_model.py, anthropic_model.py | 66, 20 | `max_retries=0` also turns off what the SDKs retried on `main`: connection errors and timeouts (`APITimeoutError` is an `APIConnectionError`), 408, 409, and the `x-should-retry` and `retry-after-ms` headers. For a remote provider (Gemini, Claude), a dropped connection or a timeout that `main` retried twice now fails the run at once, and the reason reads "Can't reach … Is the local server running?". This matches the letter of R-003 ("a connection failure"), but Q-B's reasoning covered only a local server, and §2 row 1 does not say transport blips lose their retries. The harness also retries a 429 or 5xx that the server marked `x-should-retry: false`. Not run (read from the SDK's `_should_retry` and `_should_retry_failure`). | Ask the user to confirm the trade-off. If kept, say in the README that timeouts and dropped connections are not retried. Otherwise, retry connection failures only when `base_url` is not localhost. |
| 4 | Minor | Config robustness (R-005) | harness/config.py | 72 | A misspelt `[limits]` key, such as `max_retries = 3` or `model_retries = 3`, raises `TypeError: Limits.__init__() got an unexpected keyword argument` as a traceback, not `harness: error:` with exit 2. This already happens on `main`, but the feature adds two keys users will type by hand. **Ran.** | In `load_config`, turn unknown `[limits]` keys into a `ConfigError` that names the key and lists the known ones. |
| 5 | Minor | Test gap (R-001, spec §2 row 4) | tests/test_model_errors.py | n/a | The claim that resending is safe (a failed `step()` leaves history untouched) is proved only by reading the code. No adapter test fails a call, then succeeds, and checks `session.messages`. A future change that appends before the call would pass every test while sending a duplicate or broken history. | For each adapter: fail with a 429, then succeed, and assert `messages` has exactly one new assistant entry. For Anthropic, also check the thinking blocks are carried over. |
| 6 | Note | Wording | harness/model_retry.py | 36 | With `max_model_retries = 1`, the reason reads `(after 1 retries)`. | Use "retry" when the count is 1, or accept it as is. |
| 7 | Note | Compare output | harness/compare_text.py | 52-57 | Against a scorecard from before this feature, `compare` prints `limits max_model_retries differs: None → 3`. The design's known costs describe the old side as "empty". **Ran:** compare exits 0, and both limit notices appear. | Optionally show a missing value as "(not recorded)". |
| 8 | Note | Robustness | harness/model_retry.py | 49-50 | `_wait_seconds` raises IndexError for an empty schedule. Config validation blocks that, but a `Limits` built in code (with `dataclasses.replace`) does not go through validation. | None needed; validation is the gate. |
| 9 | Note | Readability | harness/model_retry.py | 41 | `{seconds:g}` prints a large wait in exponent form (`1e+300s`). This only matters if #2 stays open. | Bounding waits (#2) removes it. |

### Checked and fine (not findings)

- **Retry rule.** With 3 retries there are 4 calls. The waits are 15, 30, 60, and the last entry repeats. Retry-after is used as `max(schedule, min(retry_after, 120))`; a user schedule of 200 is not capped. Only {429, 500, 502, 503, 504, 529} are retried; a status of None never is. A 0 passes the original exception through unchanged. A 429 then a 401 fails with the 401's reason, and the 429's retry is still counted. Counts survive a failed run. `steps` counts once per step.
- **Adapters.** Every message string is byte-identical to `main`. `retry_after_seconds` returns None for a date, junk, an empty value, a negative value, nan or inf. httpx `Headers.get` matches case-insensitively, and joins duplicate headers into "a, b", which gives None. `AuthenticationError` is caught before `APIStatusError` in the Anthropic adapter, so it has no status. Anthropic's `OverloadedError` (529) and `InternalServerError` subclasses reach the `APIStatusError` branch.
- **Resend safety.** Both sessions append the reply only after `create` returns. A recovered text tool call is appended in the success path only. Tool results and notes are added once by the loop, before the step.
- **`Trace.notice`.** With echo on it prints once, through `event` (ran). With echo off it prints `kind  label  summary`, or `kind  summary` without a label. The only quiet caller is `evals.grade_one`.
- **Scorecard.** The new `RunRow` fields come last with default 0. `schema_version` is still 1. `compare_read` does not require the new fields.
- **Tests.** `git diff main..HEAD -- tests/` removes no assertion; `ROW_FIELDS` was only extended. The autouse fixture patches the module global that `step_with_retries` resolves at call time, and both clients use `max_retries=0`, so no test sleeps.
- **Code limits.** All functions are 40 lines or fewer, nesting is at most 3, and no function takes more than 4 parameters. `loop.py` has 178 lines and `config.py` 182. There is no indirection with only one use.
- **README.** Statuses, defaults, the cap, the settings, the two fields and the suffix all match the code. The one gap is in #3.

## Coverage Assessment

### Requirements Coverage
| Requirement | Covered by Tests | Covered by Code | Gap |
|-------------|:----------------:|:---------------:|-----|
| R-001 | Yes | Yes | Resend safety not tested at the adapter level (#5) |
| R-002 | Yes | Yes | |
| R-003 | Yes | Yes | Transport blips that `main` retried are now not retried (#3) |
| R-004 | Yes | Yes | |
| R-005 | Yes | Yes | Waits have no upper bound (#2); misspelt keys crash (#4) |
| R-006 | Yes | Yes | |
| R-007 | Partly | Partly | Raw text reaches a traceback on Ctrl-C during a wait (#1) |
| R-008 | Yes | Yes | |

### Test Plan Coverage
| Test Case | Has Test | Test Passes | Notes |
|-----------|:--------:|:-----------:|-------|
| TC-001 to TC-007 | Yes | Yes | tests/test_model_errors.py |
| TC-008 to TC-018 | Yes | Yes | tests/test_model_retry.py, including the A1 tests |
| TC-019 to TC-022 | Yes | Yes | tests/test_eval_scorecard.py |

## Verdict Rationale

The verdict is Request Changes because there is one major finding and no critical one. Finding #1 is a key-exposure path (CWE-532) and breaks R-007 and I-6. It is rated major rather than critical (the security-severity floor) because it needs two things to happen together, a provider that echoes the key and a user interrupt during a wait, and the text reaches only the user's own terminal (exposure: personal). The fix is a few lines in one function.

## Hand-off to PR Plan

### Suggested PR Groupings

| Suggested PR | Rationale | Files (representative) | Related Tasks | Notes for Reviewer |
|--------------|-----------|------------------------|---------------|--------------------|
| Group A: model-retry | One small, cohesive feature | `harness/model_retry.py`, `harness/models/*.py`, `harness/config.py`, `harness/loop.py`, `harness/trace.py`, `harness/scorecard.py`, `harness/evals.py`, `README.md`, tests | T-001 to T-003, A1 | Merge note: conflicts with `feature/explanation-check` at the end of `RunResult`/`RunRow`, in `grade_one` and in `ROW_FIELDS` |

### Cross-PR Concerns

- **Migrations & data backfills**: none.
- **API contracts**: scorecard rows gain two trailing fields; `schema_version` stays 1.
- **Feature-flag staging**: none. `max_model_retries = 0` turns retrying off.

### Files Out of Scope for PRs

- `.sdlc/gemini-provider/goal-contract-changes.draft.yaml` and `evals/results/` are untracked and not part of this feature.
