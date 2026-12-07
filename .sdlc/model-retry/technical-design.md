# Technical design: model-retry

> Status: approved by the user on 2026-12-07 ("Yes, approve and skip"), including the new module `harness/model_retry.py`; security review skipped by the user. Spec: feature-spec.md (approved 2026-12-07).

## TL;DR

The adapters say what kind of failure they hit (status code, the provider's retry-after). One new small module decides whether to wait and call again. The loop calls it in place of `session.step()`. Counts flow to the trace and the scorecard the way `rejected_answers` does today.

## MVP scope

R-001 to R-008 of the spec. Nothing from its out-of-scope list.

## How it works

```mermaid
flowchart LR
    L[loop: one step] --> R[model_retry.step_with_retries]
    R --> S[session.step]
    S -- ok --> L
    S -- ModelUnavailable, status temporary, retries left --> W[trace event, wait] --> S
    S -- any other failure, or no retries left --> F[loop fails the run with the reason]
```

*Caption: a temporary refusal loops through a wait; everything else fails the run as today.*

## Decision log

| ID | Decision | Why | Covers |
|---|---|---|---|
| D1 | A new module `harness/model_retry.py` (about 50 lines) holds the rule: which statuses are temporary, how long to wait, when to give up. Public: `step_with_retries(session, limits, trace, waited) -> ModelTurn` and `Waited`, a two-field record (`retries`, `seconds`) that it adds to before each wait, so the counts survive when the call ends in an exception. The loop owns one `Waited` per run and calls the function at `loop.py:62`; the loop's own change is a few lines, so `run` stays under 40. | One concept, one module. `loop.py` is 172 lines on `main` and 221 on `feature/explanation-check`; putting the rule in the loop would push the merged file toward its limit. | R-001, R-004 |
| D2 | `ModelUnavailable` gains two optional attributes set by the adapters: `status` (the HTTP status, or None for a connection or credentials failure) and `retry_after` (seconds as a number, or None). Its message text is unchanged. | The loop must not parse the status out of error text. Reasons stay byte for byte as today (I-7). | R-001, R-003 |
| D3 | Temporary statuses are the constant `TEMPORARY_STATUSES = {429, 500, 502, 503, 504, 529}` in `model_retry.py`. A `status` of None is never retried. | Q-B: an unreachable server and missing credentials fail at once. | R-001, R-003 |
| D4 | `retry_after` is read from the `retry-after` response header only, and only when it is a plain number of seconds. A date, a missing header or junk gives None. The wait is `max(schedule, min(retry_after, RETRY_AFTER_CAP))` with `RETRY_AFTER_CAP = 120`: only the provider's value is capped, never a wait the user set. | The header is the standard both SDKs expose on the error's response. Gemini's body-level `retryDelay` is not parsed: the schedule already waits. | R-002 |
| D5 | Waiting goes through one module-level name, `model_retry.wait = time.sleep`. Tests replace it; `tests/conftest.py` replaces it for every test with a function that records the seconds asked for, so no test can sleep by accident. | `run_agent` already has four parameters; a fifth for a sleep function would break the limit for a test-only need. | R-002, I-2 |
| D6 | `Limits` gains `max_model_retries: int = 3` and `model_retry_waits: list = [15, 30, 60]` (a list through `default_factory`, not a tuple). `load_config` validates both in a helper `_check_retry_settings` and raises `ConfigError`: the count must be a whole number of 0 or more (not a bool), the waits a non-empty list of positive numbers (not bools). `harness.toml` shows both under `[limits]` with a comment. | An existing test compares the scorecard's limits with `limits.__dict__` (`tests/test_eval_scorecard.py:133`); JSON reads a list back, so a tuple would break that assertion. Limits are already written to every scorecard, and `compare` already notices a difference. | R-005 |
| D7 | Both SDK clients are created with `max_retries=0`. | Q-E. | R-005 |
| D8 | `step_with_retries` writes one `model_retry` trace event per retry (`attempt`, `status`, `wait_seconds`, `reason`), with the printed summary `429: waiting 15s (retry 1 of 3)`. `reason` is the exception's message, which the adapters already clean with `safe_error_text`. | R-007: no second place where error text is handled. | R-006, R-007 |
| D9 | When retries run out, `step_with_retries` raises `ModelUnavailable` with the last message plus ` (after N retries)`; the loop's existing `except` fails the run with it. With `max_model_retries = 0` or a non-temporary failure the original exception passes through unchanged; that includes a non-temporary failure that follows a retry (a 429, then a 401 fails with the 401's reason as it reads today, and the retry is still counted). | The loop keeps one failure path. | R-003, R-004 |
| D10 | `RunResult` gains `model_retries: int = 0` and `retry_wait_seconds: float = 0`, filled from the run's `Waited` record when the run ends, whether it answered or failed. `RunRow` gains the same two as its last fields with default 0; `grade_one` copies them. `summarise`, `compare` and printed eval lines are unchanged. | Same pattern as `rejected_answers`. `compare` requires only four row fields, so old and new scorecards compare; a limits notice already appears. | R-006 |
| D11 | `seconds` is unchanged (wall clock around the run). | Q-C. | R-006 |
| D12 | The step counter is not touched by a retry: `steps += 1` stays before the call (`loop.py:60`), and the retry happens inside it. | R-001: the step counts once. | R-001 |

## Changes by layer

| Layer | File | Change |
|---|---|---|
| Models | `harness/models/__init__.py` | `ModelUnavailable.__init__(message, status=None, retry_after=None)`; a helper `retry_after_seconds(headers)` shared by both adapters (D4) |
| Models | `harness/models/openai_compatible_model.py`, `anthropic_model.py` | `max_retries=0`; `APIStatusError` branches pass `status` and `retry_after` |
| Retry | `harness/model_retry.py` (new) | D1, D3, D5, D8, D9 |
| Loop | `harness/loop.py` | Calls `step_with_retries`; two `RunResult` fields (about 8 lines) |
| Config | `harness/config.py`, `harness.toml` | D6 |
| Scorecard | `harness/scorecard.py`, `harness/evals.py` | D10 |
| Docs | `README.md` | What is retried, defaults, settings, the two fields |

## Security, reliability, performance

- No new input from outside except one response header, parsed as a number or ignored.
- Error text reaches traces only through `safe_error_text`, as today.
- Worst case per call: 105 s of waiting by default (120 s per wait if the provider asks). Worst case per run is that times the step budget; in practice a refusing provider uses up the retries on the first call and the run fails.

## Testing

All offline. The scripted session raises `ModelUnavailable(status=...)` for chosen calls. Adapter tests build SDK errors by hand (as `tests/test_error_text.py` does) to check `status`, `retry_after` and `max_retries=0`. The conftest fixture of D5 records waits. One scripted `main()` eval shows a run that waited and passed, with the two fields in the scorecard. The verify step's command-line run is a short script that replaces `model_retry.wait` itself, because the conftest fixture does not reach it.

## Known costs

- D5 is a module-level name that tests replace, plus a test-wide fixture. It is the simplest way to meet R-002's "one function that tests replace" within the four-parameter limit.
- D6 puts a list inside a frozen dataclass, so the list itself could be changed by code that tried to. Nothing does, and nothing hashes `Limits`.
- A scorecard from before this feature has no retry settings, so `compare` shows them as differing limits (old `None`, new set).

## Merge note

`feature/explanation-check` also adds a `RunResult` field, a `RunRow` field, a line in `grade_one` and an entry at the end of `ROW_FIELDS` in `tests/test_eval_scorecard.py`. The merged order is `text_rejections`, then `model_retries`, `retry_wait_seconds`. Whichever branch merges second will have small conflicts there; they are resolved at that merge, keeping both fields.

## Source control

Branch `feature/model-retry` from `main` (c83a5f4). Commits per task under SA-1.

## Amendment approved at the T-003 checkpoint (2026-12-07, user: "Yes, add and verify")

- **A1, extends R-006 and D8**: a retry is announced even in a quiet run. `Trace.notice` writes the event like `Trace.event` and, when echo is off, prints one line: the kind, the trace's label and the summary (`model_retry  emea-march-r2  429: waiting 15s (retry 1 of 3)`). `step_with_retries` calls it. Why: `harness eval` runs with echo off, so a wait of up to 105 s printed nothing and looked like a hang. Two of this feature's own tests change to match: the echo-off test in `tests/test_model_retry.py` and the printed lines in TC-019. Files: `harness/trace.py`, `harness/model_retry.py`, `README.md`, those two test files.

## Review fix round (2026-12-07, user: "Yes, start fixes")

Findings are in review.md. Fixed: 1 (the wait and its announcement run outside the exception handler, so an interrupt carries no provider error), 2 (a wait over 3,600 s is a config error), 4 (an unknown `[limits]` setting is a config error naming it), 5 (one test per adapter that a refused call records nothing), note 6 (` (after 1 retry)`; R-004's text is unchanged for every other count), note 7 (wording above). Kept with the user's decision: 3 (connection failures and timeouts are not retried, as Q-B says; the README now states that the SDKs' own retries of them are off). Left: note 8 (an empty schedule cannot come from the config file).
