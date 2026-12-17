# Code review: pydantic-agent

> 2026-12-17, on `feature/pydantic-agent` at `2e3d23b` against `main` (`92522b2`), `git diff main..2e3d23b`. Written by Claude Fable 5.2; reviewed by Claude Opus 5.5, a different model (`.sdlc/config.yaml` has no `models.review`; the brief named this reviewer). No model was called, no network was used, nothing was installed and no key was read. `evals/results/` and `runs/` were not opened. The uncommitted `verify/` records and `progress.yaml` were left alone.

## TL;DR

- **Request changes**, for one Major finding (#1). The second version tells its own tool calls from the framework's by tool call id, kept for the whole run. A server that reuses ids across replies (`call_0` every turn) makes unknown-tool and bad-JSON calls invisible: they are not counted, not traced, and the `max_tool_errors` limit never fires. Confirmed by running it. The fix is one line.
- Findings: **0 Critical, 1 Major, 6 Minor, 4 Nit.**
- Before merge: fix #1 with a test. The Minor findings are two README statements that are not true of the code, one stale architecture row, one difference the README does not list, one step count off by one on a model-error ending, and two test gaps. Each is a few lines.
- The moved gate is correct: rules, order, texts and counts are identical to `main` (I-4). The first version's behaviour is unchanged for every caller.

## Verdict: Request Changes

## Summary

The work is careful. The gate moved without a change of text or order; `harness/` changed only in the six approved files; every security finding (F-1 to F-10) is answered in code and by a test; the code limits hold; the README's line counts are exact. The tests are strong: 27 of 29 real breaks were caught (one more break was equivalent). The one real defect is in how `run.py` recognises framework-made failures, which rests on tool call ids being unique for the whole run. The framework itself does not assume that (`pydantic_ai/models/_tool_call_ids.py`, "IDs are only unique within it").

Verification status: verify run-1 green on `2e3d23b` (suite 1259 passed; `--help` exits 0; smoke 7 of 7). The reviewer re-ran the whole suite at `2e3d23b`: **1259 passed** (104.9 s). AI feature: no new prompt, golden data or judge; the real-model run is the user's. `~/.cache/pydantic-ai` does not exist after this review.

## Findings

| # | Severity | Category | File | Line | Finding | Suggested fix |
|---|---|---|---|---|---|---|
| 1 | Major | correctness (limit skipped) | `pydantic_agent/run.py`; `pydantic_agent/tools.py` | run.py 155-158; tools.py 47-49, 80, 122 | `handled_calls` holds every id our code answered, for the whole run, and a `retried` part whose id is in it is not counted. When a server reuses ids across replies, a later unknown tool or bad-JSON call carries an id already in the set, so it is not counted as a tool call or a failed tool call and gets no `tool_result` event. **Scenario (run in the scratch copy):** `max_tool_errors = 2`; replies `list_tables` (id `call_0`), then `no_such_tool` three times (id `call_0`), then a valid `cannot_answer` (id `call_0`). First version: fails with "2 failed tool calls; stopping." Second version: ends `cannot_answer` with `tool_errors == 0`. With the default limits the run can go on to the step budget. R-007 and README difference #10 are both broken for such a server. The repo's own request-capture test sends `call_1` on every reply, which is what a simple server does. | In `_record_request`, after the loop over `request.parts`, add `state.handled_calls.clear()`: the set only needs to cover the reply just answered. Add a test with `ToolCallPart(..., tool_call_id="call_0")` on every turn that reaches `max_tool_errors`. Checked in the scratch copy: with the line added, both probes pass and all 139 tests of the pydantic test files still pass. |
| 2 | Minor | docs (false statement) | `README.md` | "What the framework handles", bullet 2 | "Checking tool arguments against each tool's schema before a tool runs" is not true. `Tool.from_schema` and `StructuredDict` check nothing beyond JSON (and, for finishing tools, that it is an object). Run here: `run_sql` with `sql: 5` reaches `Toolbox` and fails with `run_sql failed: TypeError: ...`; `submit_answer` with `headline_value: "abc"` reaches the gate. The README's own difference #6 and design D-7 say the same. | Replace with "Reading tool arguments as JSON; for the two finishing tools, also that they are an object. It does not check them against the schema: the harness's `Toolbox` and gate do." |
| 3 | Minor | docs (difference not listed) | `README.md` | "Behaviour that differs", items 1-13 | Arguments that are valid JSON but not an object (`[]`, `1`) on `submit_answer` or `cannot_answer` are a rejected finish here (amendment A-1): they count toward `max_submit_attempts`. The first version (OpenAI-compatible profiles) counts them as a failed tool call (`harness/models/openai_compatible_model.py:30-31`). Run here: `submit_answer` with `"[1, 2]"` gives an `answer_rejected` event and `rejected_answers == 1`, `tool_errors` unchanged. | Add item 14 naming it. No code change: A-1 was approved. |
| 4 | Minor | correctness (count) | `pydantic_agent/run.py` | 105, 117-119 | `steps` is the framework's request count, which counts only requests that returned. A run that ends on a model error reports one step fewer than the first version, which counts the step before calling (`harness/loop.py:82-83`). Run here: `list_tables`, then a 400 gives `steps == 1`; the first version gives 2 (by reading). The README says step counts are equal; that holds for the five parity scripts only, none of which ends on a model error. It shows in the scorecard's steps. | Either set `state.result.steps += 1` in the model-error branches of `_failure_reason`, with a test, or add it to the README's differences. The code fix is smaller than the explanation. |
| 5 | Minor | docs (stale map) | `docs/architecture.md` | `harness/loop.py` row | The row still says the loop "gates answers" and depends on `checks, answer_figures`. After the move it calls `answer_gate` and imports neither. | Change the row to "Agent loop; counts, traces and ends runs; calls the answer gate" and its dependencies to `answer_gate, tools, metrics, catalog, models, model_retry, trace`. |
| 6 | Minor | test gap (I-4) | `tests/test_answer_gate.py` | 34-55 | Every TC-001 case has exactly one problem of form, so the order of the checks is not pinned. Swapping the headline and text checks in `form_problem` passes the whole relevant suite (mutation M01). I-4 makes the order part of the gate. | Add a case with two problems, for example `{**GOOD, "headline_value": "x", "answer": 5}`, expecting the headline message, and one with a text headline and no ids. |
| 7 | Minor | test gap (F-2) | `tests/test_pydantic_ask.py` | 259-281 | Deleting `state.pending = ()` (`run.py:151`) passes every test (M17). TC-SEC-02b ends one turn after the drop, so a pending answer that is never cleared is not seen. Left uncleared, a dropped `cannot_answer` would make every later data tool return "An answer was already accepted." | Extend TC-SEC-02b, or add a test: after the drop, one more data tool turn runs through `Toolbox` and the trace has exactly one `answer_superseded`. |
| 8 | Nit | secrets (parity) | `pydantic_agent/run.py` | 94 | For Anthropic profiles `profile.api_key` is `""`, so `safe_error_text` removes nothing. This is the first version's rule too (`harness/models/anthropic_model.py:46, 51`), the key is never in the harness's hands, and Anthropic's API does not echo it. A gateway set by `ANTHROPIC_BASE_URL` that echoes `x-api-key` would leak it in both versions. Right for this feature. | None now. If wanted for both versions, pass the key the SDK client already resolved (`client.api_key`) rather than reading the environment. See "Decisions for the user". |
| 9 | Nit | robustness | `pydantic_agent/tools.py`; `models.py` | tools.py 85; models.py 27 | A model can send the marker `{"_arguments_were_not_an_object": true}` itself. It gets "Arguments must be a JSON object." (data tool) or a form rejection (finishing tool), each counted. Harmless: it is a wrong call either way. | None. |
| 10 | Nit | design | `pydantic_agent/models.py` | 74-75 | `model_retry.wait` blocks the event loop inside an async method. Nothing else runs on that loop and the comment says why; the wait is outside the `except`, so an interrupt carries no provider text. | None. |
| 11 | Nit | test quality | `tests/test_pydantic_framework_facts.py` | 218-224 | `pytest.raises((TypeError, AssertionError))`: the `AssertionError` is the scripted model running out of turns, so the probe also passes if the framework had asked again twice. `reached == []` still holds the point. | Assert `TypeError` alone, or give the model enough turns. |

## Answers to the brief

### 1. The moved gate (I-4)

`harness/answer_gate.py` was compared line by line with `main:harness/loop.py:160-279`. `form_problem` keeps the order argument, headline, text, citations. `evidence_problem` computes the unbacked figures, then the headline check, and joins with " Also, ", as `_unbacked_figures` then `_evidence_problem` did. `decline_problem` keeps form, then unknown ids, then figures. Every message text, `FIGURES_NAMED = 5` and `FIGURE_CHARACTERS = 24` are unchanged. `loop.py` still counts `submit_attempts` for every finish, `rejected_answers`, `text_rejections` (by `bool(figures)`), and calls `_cited_results` once per well-formed submit. Nothing outside the gate referenced the removed private functions (searched). `python -m harness` keeps its program name, error lines and exit codes; the only new output is `setup.agent = "harness"` in a new scorecard, which `compare` treats as the default. Mutations M02-M06 were all caught; M01 (order) was not (#6).

### 2. Same rules in the second version

Checked against `harness/loop.py`:

- **Tool calls.** Data tools, finishing calls and framework-made failures are each counted once. A call answered with `ALREADY_ACCEPTED` is not counted, as in `_handle`. A second finishing call in a turn is skipped by the framework and not counted (README #7). Double counting: a call our code answered and the framework also marks `retried` is excluded by `handled_calls`. The flaw is the opposite case (#1).
- **Failed tool calls.** `ToolFailed` gives outcome `failed`, not `retried`, so a failure of ours never also counts as framework-made. The limit fires at `>=`, as `_count_error`; M11 and M29 were caught.
- **Finish attempts and rejections.** Counted in `_gate` for every finishing call, accepted or not, as `submit_attempts`; the limit fires at `>=` with the first version's words. M12 and M13 were caught.
- **Nudges.** `no_output` feedback is counted; the third fails with the first version's words. An empty reply is also nudged (run here: three empty replies fail with "The model kept stopping..."). M16 was caught.
- **Steps.** `request_limit = max_steps` gives exactly `max_steps` requests (M21 caught). Off by one on a model-error ending (#4).
- **Accepted answers.** The validator never sets `RunResult.status`. `_accept_final_result` sets it only when the framework's final output equals the pending, gate-accepted one, and raises otherwise (M18 caught). No path ends a run as answered without the gate. A dropped answer gets `answer_superseded` (run here). `ALREADY_ACCEPTED` applies only after a `cannot_answer`, as `_already_accepted` does (M09, M10 caught).
- **Order inside a turn.** Under `'graceful'` the framework runs tools in the order the model sent them (`_tool_execution.py:1934-1950`), so `run_sql` then `submit_answer` citing it works as in the first version.

### 3. Secrets and error text (N-4, D-16, F-1, F-6)

Every framework error text reaching a reason, trace, scorecard or terminal goes through `safe_error_text(error.message, key)` and `clean(…, 300)` (`run.py:89-94`, `models.py:68`). No `str(error)`, `repr`, `.body`, `.headers` or `__cause__` reaches output. The one `str(error)` (`tools.py:91`) is a `Toolbox` exception, cleaned to 80 characters; no provider text can be in it. `run_failed` is written outside the handler (`run.py:29-33`) and the retry wait is outside its `except`, so an interrupt prints no provider context. Echo summaries clean model-written names (`run.py:127, 173`; `tools.py:98, 105`). M15, M19, M24 and M28 were caught. The Anthropic empty key is #8.

### 4. `pydantic_agent/models.py`

The retry rule matches `harness/model_retry.py`: the same statuses (`TEMPORARY_STATUSES`), at most `max_model_retries` retries, the same schedule (last wait repeats), `retry_after` capped at 120 s and only lengthening a wait, `Waited` added to before each wait, and the last error re-raised for `run.py` to word with "(after N retries)". M20, M22 and M23 were caught. `open_model` builds both SDK clients with `max_retries=0` (M26 caught), refuses an empty key for `openai_compatible` (M27 caught), passes no model name string, and leaves Anthropic credentials to the SDK. The framework forwards `max_retries` to the SDK only if the settings name it (`models/_sdk_retries.py:34`); they don't. Settings as plain dicts are what `ModelSettings` (a `TypedDict`) expects; the request-capture tests show `max_completion_tokens`, caching and `effort` arriving. The marker: #9.

### 5. Tests

The tests go through public seams: `ask`, `run_evals`, `main`, the command line, `open_model` and a mock HTTP transport; fakes sit at the model edge only. The framework-fact tests are honest probes: each builds its own agent from `TOOL_SPECS` and asserts what the framework does, not what our code does (one loose `raises`, #11). The parity test feeds one neutral script to both versions through each version's real `ask` and compares status, answer, reason, six counts and warnings for all five outcomes; its last line checks the scripts really reach the gate and a failing tool. Every TC-SEC case has a running test. Gaps: #6, #7, and no test with reused ids (#1).

**Mutations** (scratch copy from `git archive 2e3d23b`; each break alone; 18 test files: the 13 new ones plus `test_loop`, `test_cannot_answer`, `test_answer_figures`, `test_eval_scorecard`, `test_scorecard`, `test_compare`; 806 tests per run):

| # | Break | File | Caught? | By (first failing test) |
|---|---|---|---|---|
| M01 | Text check before headline check in `form_problem` | `harness/answer_gate.py` | **Survived** | — (#6) |
| M02 | " Also, " → " And, " | `harness/answer_gate.py` | Caught (2) | `test_evidence_problem_joins_both_problems_with_also` |
| M03 | Unknown ids in `cannot_answer` not checked | `harness/answer_gate.py` | Caught (3) | `test_decline_problem_names_five_unknown_ids_...` |
| M04 | `FIGURES_NAMED` 5 → 6 | `harness/answer_gate.py` | Caught (6) | same, and `test_the_figures_line_names_at_most_five_figures` |
| M05 | `True` accepted as a headline | `harness/answer_gate.py` | Caught (2) | `test_form_problem_gives_the_loops_text_...[a headline of True]` |
| M06 | A rejected decline never counts a text rejection | `harness/loop.py` | Caught (2) | `test_a_figure_no_cited_query_returned_is_sent_back_naming_it` |
| M07 | `setup.agent` always `harness` | `harness/evals.py` | Caught (3) | `test_a_scorecard_names_the_version_that_wrote_it` |
| M08 | The eval run ignores the version | `harness/evals.py` | Caught (6) | `test_run_evals_runs_the_version_it_is_given_...` |
| M09 | No `ALREADY_ACCEPTED` after a decline | `pydantic_agent/tools.py` | Caught (3) | `test_tc_sec_02a_a_failing_call_after_an_accepted_decline_...` |
| M10 | An already-accepted call is counted | `pydantic_agent/tools.py` | Caught (1) | `test_tc051_after_an_accepted_cannot_answer_...` |
| M11 | Tool-error limit `>=` → `>` | `pydantic_agent/tools.py` | Caught (3) | `test_tc060_the_third_failed_tool_call_stops_the_run_...` |
| M12 | Finish limit `>=` → `>` | `pydantic_agent/tools.py` | Caught (5) | `test_e2e003_ask_exits_1_after_the_third_rejected_answer` |
| M13 | No text rejection counted | `pydantic_agent/tools.py` | Caught (1) | `test_tc045_an_unbacked_figure_in_the_text_counts_as_a_text_rejection` |
| M14 | Gate calls not marked handled (double count) | `pydantic_agent/tools.py` | Caught (16) | `test_tc048_the_run_result_counts_as_the_first_version_counts` |
| M15 | `Toolbox` exception text not cleaned | `pydantic_agent/tools.py` | Caught (4) | `test_tc_sec_03a_...[run_sql-arguments0]` |
| M16 | Three nudges allowed | `pydantic_agent/run.py` | Caught (3) | `test_tc063_the_third_reply_with_no_tool_call_fails_the_run` |
| M17 | Pending answer never cleared | `pydantic_agent/run.py` | **Survived** | — (#7) |
| M18 | Final result not checked against the gate | `pydantic_agent/run.py` | Caught (1) | `test_tc_sec_02b_a_final_result_the_gate_did_not_accept_...` |
| M19 | `str(error)` in place of `.message` | `pydantic_agent/run.py` | Caught (1) | `test_tc068_every_framework_error_is_a_failed_run_...` |
| M20 | No "(after N retries)" | `pydantic_agent/run.py` | Caught (4) | `test_tc066_a_503_every_time_fails_...` |
| M21 | Request limit `max_steps + 1` | `pydantic_agent/run.py` | Caught (1) | `test_tc064_the_step_budget_ends_the_run_after_exactly_...` |
| M22 | One retry too many | `pydantic_agent/models.py` | Caught (7) | `test_tc066_a_503_every_time_fails_...` |
| M23 | `retry_after` not capped | `pydantic_agent/models.py` | Caught (1) | `test_tc035_the_providers_retry_after_is_capped_...[500-120]` |
| M24 | Retry notice keeps the key | `pydantic_agent/models.py` | Caught (4) | `test_tc069_the_key_reaches_no_reason_...`, `test_tc_sec_01a_...` |
| M25 | No marker for non-object arguments | `pydantic_agent/models.py` | Caught (45) | `test_tc_sec_03b_...` and others |
| M26 | SDK retries left at 2 | `pydantic_agent/models.py` | Caught (4) | `test_tc_sec_04_every_profile_in_harness_toml_opens_with_sdk_retries_off` |
| M27 | Empty key allowed | `pydantic_agent/models.py` | Caught (1) | `test_tc_sec_04_an_openai_compatible_profile_with_no_key_is_refused_...` |
| M28 | Failed-call reply text changed | `pydantic_agent/tools.py` | Caught (5) | `test_tc_sec_03a_...[describe_table-arguments3]` |
| M29 | Framework failures counted but never stop the run | `pydantic_agent/run.py` | Caught (1) | `test_tc061_failures_the_framework_makes_itself_reach_the_limit` |
| M30 | `steps` rewritten as `max(requests, 0) or 1` | `pydantic_agent/run.py` | Survived: equivalent | not a real break; excluded |

**27 of 29 real breaks caught.**

### 6. Code limits (measured by an AST script; no `radon` installed)

| File | Lines | Longest function | Highest complexity | Deepest nesting | Most parameters |
|---|---|---|---|---|---|
| `harness/answer_gate.py` | 106 | `decline_problem` 19 | `decline_problem` 8 | 1 | 2 |
| `harness/loop.py` | 204 | unchanged functions | — | — | — |
| `harness/evals.py` | 241 | `run_evals` 32 | `run_evals` 7 | 1 | 6, `limit:` comment present |
| `harness/app.py` | 80 | `ask` 24 | 4 | 2 | 5, `limit:` comment present (on `main`) |
| `pydantic_agent/tools.py` | 158 | `_gate` 25 | `call_data_tool` 7 | 2 | 4 |
| `pydantic_agent/run.py` | 184 | `_failure_reason` 22 | `_record_request` 7 | 2 | 4 |
| `pydantic_agent/models.py` | 134 | `request` 15 | `_is_valid_json_but_not_an_object` 6 | 3 | 5 (`RetryingModel.__init__`), `limit:` comment present |
| `pydantic_agent/app.py` | 64 | `ask` 26 | 4 | 2 | 5, `limit:` comment present |
| `__init__.py`, `__main__.py` | 12, 9 | — | — | — | — |

All within the limits or carrying a `limit:` reason. One concept per module; no wrapper without a second use (`AgentVersion` has two). Comments say why and cite the decision. The only broad `except Exception` (`tools.py:89`) traces, counts and returns the error, as F-3 asks; nothing is swallowed. `_failure_reason` lets anything it does not name raise.

### 7. README and architecture doc

Checked against code, tests or a run here:

| Statement | Result |
|---|---|
| Line counts: loop 204, sessions 93+71+107 = 271, retries 56, total 531; second 184+158 = 342, 134, total 476; package 561 (`wc -l`) | True |
| `compare` prints `agent differs: harness → pydantic_agent` | True (`compare.py:120`, test) |
| The framework checks arguments against each schema | **False** (#2, run here) |
| Its budgets are set as high as the step budget | True (`run.py:101`) |
| #1 nudge: framework text, two allowed, third fails | True (TC-063, M16) |
| #3 an accepted answer can be dropped; trace shows `answer_superseded` | True (run here) |
| #4 a tool failure at the limit beats a finish in the same turn; first version ends with the finish's status and a reason | True (TC-SEC-02a; `loop.py:96`) |
| #5 detail is `status_code: N, model_name: ..., body: ...` | True (run here) |
| #6 wrong-typed arguments are one counted failed call | True (run here: `run_sql failed: TypeError: ...`) |
| #7 a second finishing call is skipped and not counted | True (TC-025; `_tool_execution.py:559-562`) |
| #10 unknown tools and bad JSON are counted; the trace holds the name only | True, except with reused ids (#1) |
| Wire: exact prompt and question, six tools, `tool_choice`, strict schemas, error wrapping | True (pinned by `test_pydantic_requests.py`) |
| "the counts of steps ... are equal" | True for the five scripts; not for a model-error ending (#4) |
| A difference for non-object finishing arguments | Missing (#3) |
| Architecture: `answer_gate.py` row; `pydantic_agent/` row; one-way rule | True (grep: nothing in `harness/` imports `pydantic_agent` or `pydantic_ai`) |
| Architecture: `harness/loop.py` row | Stale (#5) |

### 8. Invariants

I-1 kept: `git diff --name-status main..2e3d23b -- tests/` lists only added files (13). I-3 kept (above). I-4 kept (§1). I-6 kept: exactly the six approved files under `harness/`. I-7 kept: every data tool calls `Toolbox.call` (`tools.py:88`); no module in `pydantic_agent/` mentions `duckdb`; `app.py` opens the connection only through `harness.sql_runner.connect`. Nothing in `harness/` imports `pydantic_agent`.

## Security findings

| Finding | Addressed in code | Test |
|---|---|---|
| F-1 (Medium) error text | `run.py:89-94`, `models.py:68` | TC-SEC-01a, 01b, TC-069; M19, M24 caught |
| F-2 (Medium) which finish counts | pending, `answer_superseded`, `ALREADY_ACCEPTED`, `_accept_final_result` | TC-SEC-02a, 02b, TC-051; M09, M10, M18 caught; M17 not (#7) |
| F-3 (Low) non-object and wrong-typed arguments | marker (`models.py`), `tools.py:85-92`, `finish_problem` | TC-SEC-03a, 03b, TC-031; M15, M25, M28 caught |
| F-4 (Low) credentials and SDK retries | `open_model` | TC-SEC-04, request capture; M26, M27 caught |
| F-5 (Low) transitive versions | README lists the 11 at exact versions | TC-020 |
| F-6 (Low) escapes on the terminal | `clean` on every model-written summary value | TC-SEC-05 |
| F-7 (Info) side channels | `__init__.py` switches | TC-SEC-06; `~/.cache/pydantic-ai` absent |
| F-8 (Info) framework text in the prompt | none added (captured) | TC-083 |
| F-9 (Info) base URL from the environment | as the first version | — |
| F-10 (Info) first version's crash | `docs/issues/0006-...` written | — |

## Coverage

### Requirements

| Requirement | Tested | Built | Gap |
|---|:-:|:-:|---|
| R-001 | Yes | Yes | |
| R-002 | Yes | Yes | |
| R-003 | Yes | Yes | |
| R-004 | Yes | Yes | |
| R-005 | Yes | Yes | #6 (order of form checks unpinned) |
| R-006 | Yes | Yes | |
| R-007 | Yes | Yes | #1 (reused ids skip the tool-error count), #4 (steps on a model-error ending) |
| R-008 | Yes | Yes | |
| R-009 | Yes | Yes | |
| R-010 | Yes | Yes | #1 (no `tool_result` event for the skipped calls) |
| R-011 | Yes | Yes | |
| R-012 | Yes | Yes | verify run-1 step 2 |
| R-013 | Yes | Yes | |
| R-014 | Yes | Yes | |
| R-015 | Yes | Yes | #2, #3 |

N-1 to N-6 hold: suite offline (TC-038, request capture refuses real requests); no existing test changed; N-3 by the gate and `_accept_final_result`; N-4 (§3); N-5 (I-6); N-6 (D-17 pinned install, README record).

### Test plan

| Case | Has a test | Passes | Notes |
|---|:-:|:-:|---|
| TC-001 to TC-089, TC-SEC-01a to TC-SEC-07, E2E-001 to E2E-008 | Yes | Yes | 1259 passed. Gaps #6, #7; a reused-id case is missing (#1) |

## Architecture

`docs/architecture.md` gains rows for `harness/answer_gate.py` and `pydantic_agent/` and the one-way rule, as the design's Architecture Changes proposed. ADR 0004 is followed. One row is stale (#5). The dependency `pydantic-ai-slim[openai,anthropic]==2.81.0` is real and pinned; `httpx2`, used by the request-capture tests, is an existing dependency of `openai` and `anthropic` (Pydantic's fork, checked in its METADATA), not a new one.

## Verdict Rationale

Request changes, for #1 only. It is a confirmed break of R-007 (the same limits as the first version) that a plausible server triggers, it hides failures from the trace, and its fix is one line plus a test. Everything else is Minor: the gate, the answer and decline paths, the retry rule and the secret handling are right and well tested. Once #1 is fixed and each Minor is fixed or decided, this meets the definition of done.

## Decisions for the user

1. **#1:** fix now (recommended; one line and one test).
2. **#4:** fix the step count in code (recommended) or list it in the README.
3. **#3:** list the non-object finishing arguments as difference 14 (recommended; A-1 stays as approved).
4. **#8:** leave the Anthropic key removal as the first version does it (recommended). If wanted, a ticket for both versions to remove the key the SDK resolved.
5. **#2, #5, #6, #7:** fix (recommended; docs and tests only).

## What this review could not verify

- A real-model run, and whether the configured local or Gemini servers actually reuse tool call ids (#1 is shown with a scripted model).
- The first version's step count on a model-error ending was read from code, not run (#4).
- Cyclomatic complexity with a standard tool: none installed; counts are from an AST walk.
- Known vulnerabilities in the 11 packages (needs network; F-5's scan is the user's).

## Hand-off to PR Plan

Nothing is pushed and the project has no CI; the branch merges locally on the user's word. Suggested: one merge of `feature/pydantic-agent` after the fix round. If split, `harness/answer_gate.py` with the `loop.py` change and `tests/test_answer_gate.py` can go first, since both versions build on it. Files out of scope: none.
