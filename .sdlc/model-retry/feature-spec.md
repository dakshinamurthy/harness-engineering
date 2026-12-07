# Feature spec: model-retry

> Status: approved by the user on 2026-12-07 ("Yes, approve"), with Q-A to Q-E answered as recommended. Work type: reliability. AI-driven: no (no prompt, tool text or grading changes).
> Request, verbatim: "Yes, build retry" (2026-12-07), in answer to "Do you want retry-with-wait built next, ahead of `sql-lints`?"

## TL;DR

A model call that the provider refuses for a temporary reason (rate limit, overloaded server) is retried after a wait, so one refused call no longer fails a whole run. A permanent error still fails at once. Traces and scorecards show how often and how long a run waited.

## 1. Why

On 2026-12-07 the user ran `harness --model gemini eval --repeat 3` on `main`. The first run passed; 11 of the next 12 failed with `Model server error 429` (10) or `503` (1), most within about 2 seconds, and the scorecard was useless as a baseline. Every real-model step the user has planned (the baseline, the explanation-check before/after run) is blocked by this.

## 2. What the code does today

| # | Today | Source |
|---|---|---|
| 1 | Both SDK clients are built with defaults: 2 automatic retries, waits of 0.5 s growing to at most 8 s. That covers a blip, not a per-minute rate limit, which is why the failed runs ended in about 2 seconds. | `harness/models/openai_compatible_model.py:64`, `harness/models/anthropic_model.py:18`; SDK constants `DEFAULT_MAX_RETRIES = 2`, `INITIAL_RETRY_DELAY = 0.5`, `MAX_RETRY_DELAY = 8.0` |
| 2 | Any SDK error becomes `ModelUnavailable` with a text reason; the status code is only inside the text. | `openai_compatible_model.py:74-81`, `anthropic_model.py:42-49` |
| 3 | The loop fails the run on the first `ModelUnavailable`. | `harness/loop.py:61-64` |
| 4 | A session adds the model's reply to its history only after a successful call, so calling `step()` again after a failure resends the same request. | `openai_compatible_model.py:82-91`, `anthropic_model.py:50-51` |
| 5 | `Limits` holds the budgets, is loaded from `[limits]` in `harness.toml`, and is written into every scorecard's setup; `compare` prints a notice when limits differ. | `harness/config.py:15-21`, `:71`; `harness/scorecard.py` `setup_record`; `harness/compare.py` `_notices` |
| 6 | With no local server running, a run fails at once with "Can't reach ... Is the local server running?". The eval-baseline smoke flow relies on that being fast. | `openai_compatible_model.py:74-78` |

## 3. Requirements (all P0)

| ID | Requirement | Given / when / then |
|---|---|---|
| R-001 | **A temporary refusal is retried.** A model call that fails with HTTP 429, 500, 502, 503, 504 or 529 is made again after a wait, up to `max_model_retries` times per call (default 3). The run continues from the same step; the step counts once. | **Given** a scripted session whose first call fails with 429 and whose second succeeds, **when** the run goes on, **then** it is `answered`, `steps` is as without the failure, and one retry is recorded. |
| R-002 | **The wait.** Before retry N the harness waits `model_retry_waits[N-1]` seconds (default 15, 30, 60). When the provider sent a `Retry-After` value, that is used instead if it is longer, capped at 120 s. Waiting is done through one function that tests replace, so tests take no real time. | **Given** defaults and three failures then success, **then** the waits asked for are 15, 30, 60. **Given** a failure carrying retry-after 40 on the first try, **then** the first wait is 40. **Given** retry-after 900, **then** 120. |
| R-003 | **A permanent error fails at once, as today.** 400, 401, 403, 404, any other status, a missing key, and a connection failure (Q-B) are not retried, and their reasons are unchanged. | **Given** a 401, **then** the run fails after one call with today's reason. **Given** no local server, **then** the run fails at once with today's "Can't reach" reason. |
| R-004 | **Giving up.** When the call still fails after the last retry, the run fails with today's reason followed by ` (after N retries)`. | **Given** four 429s and `max_model_retries` 3, **then** status `failed`, reason `Model server error 429: ... (after 3 retries)`, four calls made. |
| R-005 | **Settings.** `max_model_retries` (whole number, 0 or more; 0 turns retry off) and `model_retry_waits` (list of positive numbers; the last one repeats if there are more retries than entries) live in `[limits]`. A bad value is a `ConfigError` with exit 2, like other config errors. The harness's own retry replaces the SDKs' built-in one: clients are created with `max_retries=0`, so waits are not doubled and every retry is visible. | **Given** `max_model_retries = 0`, **then** the first 429 fails the run. **Given** `model_retry_waits = [-1]`, **then** `harness: error:` and exit 2. **Given** either adapter, **then** its client is built with `max_retries=0`. |
| R-006 | **It is visible.** Each retry writes a `model_retry` trace event (attempt, status, wait in seconds, the safe reason) and prints one line when echo is on. `RunResult` and each scorecard row gain `model_retries` (count) and `retry_wait_seconds` (total). `seconds` stays wall-clock time and so includes the waits (Q-C). `schema_version` stays 1; both fields are added last with default 0, as `text_rejections` was. | **Given** a run with two retries of 15 s and 30 s, **then** the trace has two `model_retry` events and the row has `model_retries: 2`, `retry_wait_seconds: 45`. **Given** a run with none, **then** both are 0. |
| R-007 | **No key leaks.** The retry event and the final reason use the same cleaned error text as today (`safe_error_text`). | **Given** a 429 whose body echoes the key, **then** no trace event, printed line or reason holds it. |
| R-008 | **Proof and docs.** All tests are offline with the scripted session and a replaced wait function. The README states what is retried, the defaults, how to change them and what the two new fields mean. | **Given** no network, **when** `pytest` runs, **then** new and existing tests pass, with no existing assertion changed. |

## 4. Out of scope

- A per-call timeout (declined earlier with "Not now"; the 414-second call was slow, not refused).
- Per-run token or cost budgets.
- Stopping an eval early when the provider keeps refusing (Q-D).
- Pacing between runs or a requests-per-minute throttle.
- Retrying a run that failed for any other reason (a rejected answer, a budget).
- Telling a daily quota from a per-minute limit: both are 429; a quota simply uses up the retries and fails with the reason.

## 5. Questions for the user (each with a recommended answer)

| ID | Question | Recommended |
|---|---|---|
| Q-A | How long to wait? | 3 retries, waiting 15, 30, 60 s (up to 105 s per call), a longer `Retry-After` honoured up to 120 s. A per-minute limit clears within a minute; this covers it once with room. |
| Q-B | Retry a connection failure (server unreachable)? | No. For a local model it means the server is not running, and waiting 105 s to say so is worse than today. Gemini's failures were 429 and 503, which are retried. |
| Q-C | Do waits count in a run's `seconds`? | Yes, `seconds` stays wall-clock, and `retry_wait_seconds` is recorded beside it so the waiting can be subtracted. |
| Q-D | Stop an eval when the provider keeps refusing? | Not now. If a quota is exhausted, each remaining run waits up to 105 s and fails; 15 runs would take about 26 minutes. Ctrl-C works, and the scorecard is marked incomplete. Revisit if it happens. |
| Q-E | Replace the SDKs' own 2 quick retries with the harness's? | Yes (R-005): one retry mechanism, every retry in the trace. |

## 6. Risks

| Risk | Likelihood | Effect | Answer |
|---|---|---|---|
| A retried call is charged twice | Low | Low | A refused call (429, 5xx) returns no completion; providers bill completed calls. |
| Waiting hides a real outage for minutes | Medium | Low | Each retry prints a line; the cap is 105 s per call by default. |
| Scorecards before and after differ in limits | Certain | Low | `compare` already prints a limits notice. |
| Resending after a 5xx that did complete server-side | Low | Low | The session keeps no reply from a failed call (row 4), so history stays consistent. |
