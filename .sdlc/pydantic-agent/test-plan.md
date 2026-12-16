# pydantic-agent: test plan

> Status: drafted 2026-12-16, waiting for the user's approval. Stack: `backend` only (pytest, `.venv/bin/python -m pytest -q`; 991 pass on `main`). Every case is offline: scripted model, no network, no key (N-1, I-2). Every write goes to `tmp_path`. Flows are in `user-flows.md`; tasks in `tasks.md`.

## TL;DR

- 74 automated cases: 8 command-line end-to-end, 30 integration, 26 unit (10 of them framework probes), 10 security. Plus 7 numbered checks (CK-) that are commands, not tests.
- The P0 set alone shows the MVP works: both commands run, the six tools equal `TOOL_SPECS`, the gate accepts and rejects by the harness's rules, each limit stops the run with the first version's reason, and the same scripted replies give the same outcome in both versions.
- Riskiest areas, security first: error text reaching a scorecard (F-1: TC-SEC-01a, TC-SEC-01b), which finish counts (F-2: TC-SEC-02a, TC-SEC-02b), arguments of any JSON type (F-3: TC-SEC-03a, TC-SEC-03b), then the framework facts the design rests on (TC-022 to TC-031, written and run before any agent code).
- Not tested here: anything against a real model. That is the user's run. Q-1 is settled offline by capturing the request (TC-083, TC-084).
- "E2E" means the real command line, in process, with a scripted model. There is no browser, so no Playwright.
- Stored records: none beyond traces and scorecards, as today. No roles or permissions, so the access and state matrix does not apply.

## How the tests are set up

| Piece | What it is | Where |
|---|---|---|
| Scripted model | PydanticAI's `FunctionModel`, replying from a list of turns | built in `tests/pydantic_support.py` (new, T-002) |
| Injection | `monkeypatch.setattr("pydantic_agent.app.open_model", ...)`, as `harness.app.open_session` is replaced today (D-18) | each test |
| No real request | `pydantic_ai.models.ALLOW_MODEL_REQUESTS = False`, set when `tests/pydantic_support.py` is imported (P-3) | suite-wide |
| No real waiting | `RetryingModel` waits through `harness.model_retry.wait`, which the existing autouse fixture already replaces (P-4) | `tests/conftest.py`, unedited |
| Made-up key | A text such as `sk-test-SECRET` written in the test. No test reads a key from the environment | each test |
| Project folder | `curated_project`, `make_config`, `GOLDEN`, `right_answer` from `tests/test_eval_scorecard.py`; `warehouse_as_lake` from `tests/conftest.py`; all imported, none edited | existing |
| One script, two versions | `as_session(turns)` gives a `ScriptedSession`; `as_function_model(turns)` gives a `FunctionModel` | `tests/pydantic_support.py` (T-005 adds these two) |
| Command line | `runpy.run_module("pydantic_agent", run_name="__main__")` with `sys.argv` replaced; the exit code is read from `SystemExit` (P-2) | E2E cases |

A probe (TC-022 to TC-031) builds a small agent inside the test from `TOOL_SPECS`, with the constructors the design names. It tests the framework, not our code. Its first failure is the missing package; after the install it must pass. If one fails then, the build stops and reports: the design's fact is wrong (P-5).

## Summary

| Priority | Unit | Integration | E2E | Security | Total |
|---|---|---|---|---|---|
| P0 | 23 | 26 | 7 | 9 | 65 |
| P1 | 3 | 4 | 1 | 1 | 9 |
| **Total** | **26** | **30** | **8** | **10** | **74** |

All 74 are automated with pytest. Per task: T-001 11, T-002 18, T-003 15, T-004 13, T-005 17.

## E2E (command line) — all written by T-005

| ID | Sets up | Does | Asserts | Req / flow | Pri |
|---|---|---|---|---|---|
| E2E-001 | Curated project in `tmp_path`; scripted model: `run_sql`, then a backed `submit_answer` | `pydantic_agent ask "EMEA March?" --as-of <date>` | Exit 0. Stdout holds the answer ending "As of <date>.", a `Headline:` line, `Evidence: q1`, and `Trace: ` with a path under `tmp_path/runs` that exists | R-001, R-005, UF-001 | P0 |
| E2E-002 | Scripted model: `list_tables`, then `cannot_answer` (`not_in_data`) | `ask` | Exit 0. Stdout holds `Can't tell (not_in_data): ` and "As of <date>."; no `Headline:` line | R-006, UF-002 | P0 |
| E2E-003 | `max_submit_attempts = 3`; scripted model sends four unbacked `submit_answer` calls | `ask` | Exit 1. Stdout holds `No answer: Answer rejected 3 times. Last reason: `; the scripted model was asked exactly three times | R-007, UF-004 | P0 |
| E2E-004 | Scripted model answers each golden question rightly (a number, or a can't-tell answer for the two unanswerable ones) | `eval --repeat 2 --questions evals/golden.toml` | Exit 0. "16 runs" in the first line; 16 lines start `PASS`; last line `Outcomes: correct 12, wrong_number 0, declined_rightly 4, declined_wrongly 0, failed 0`. The one scorecard is `complete`, `schema_version` 1, `setup.agent == "pydantic_agent"`, 16 rows | R-011, D-3, D-4, UF-003 | P0 |
| E2E-005 | Profile `local`, base URL `http://u:p@localhost:11434/v1`; the model raises the framework's connection error on every request | `--model local eval --repeat 2` | Exit 1. Scorecard `complete` with 16 rows, each `outcome == "failed"` and `failure_reason == "Can't reach http://localhost:11434/v1. Is the local server running?"`; no traceback on stderr | R-012, D-16, UF-007 | P0 |
| E2E-006 | One scripted eval through `harness` and one through `pydantic_agent`, same two questions | `harness compare <first> <second>` | Exit 0. Stdout holds a `Notices` block with `agent differs: harness → pydantic_agent` and the comparison table | R-011, D-4, UF-003 | P0 |
| E2E-007 | Config with profile `gemini` (`api_key_env = "GEMINI_API_KEY"`); the variable removed with `monkeypatch.delenv`; `open_model` replaced by a spy | `--model gemini ask "q"` | Exit 2. Stderr is one line starting `pydantic_agent: error: Profile 'gemini' reads its API key from GEMINI_API_KEY`; the spy was never called; no file under `runs/` | R-008, D-3, UF-008 | P0 |
| E2E-008 | Nothing | `pydantic_agent --help`; `harness --help` | Both exit 0. The first starts `usage: pydantic_agent`, the second `usage: harness`; each lists `ask` and `eval` | R-001, D-1, D-3, UF-008 | P1 |

## Integration and unit cases

### T-001: harness seams (no new dependency)

| ID | Type | Sets up / does | Asserts | Covers | Pri |
|---|---|---|---|---|---|
| TC-001 | Unit | `answer_gate.form_problem(answer, queries)` on: a missing key, an unknown key, `headline_value` as text and as `True`, `answer` not text, `caveats` not a list of text, no ids, an id that did not run, a well-formed answer | Each returns the exact text the loop returns today for that input (the literals are copied into the test from `harness/loop.py` on `main`); the well-formed answer returns `""` | D-2, R-005, I-4 | P0 |
| TC-002 | Unit | `answer_gate.evidence_problem(answer, results)` with a headline no result holds; with a figure in the text no result holds; with both; with all backed | Returns `(problem, figures)`: the headline text names the value and the cited ids; both problems are joined by `" Also, "`; all backed gives `("", [])` | D-2, R-005, N-3 | P0 |
| TC-003 | Unit | `answer_gate.decline_problem(answer, queries)` with 7 unknown ids of 40 characters; with an unbacked figure in the explanation; with a clean decline | Unknown ids: the line names 5 ids of 24 characters and "and 2 more"; the figure case returns the figures line and the figures; clean gives `("", [])` | D-2, R-006 | P0 |
| TC-004 | Unit | Import `harness.loop` and `harness.answer_gate` | `loop` has no `_headline_problem`, `_text_problem`, `_named`, `_figures_problem`; `AgentRun` has `_cited_results` and no `_evidence_problem`, `_explanation_problem`, `_citation_problem`; `loop.NUDGE`, `loop.SYSTEM_PROMPT`, `loop.ALREADY_ACCEPTED` exist; `answer_gate` does not import `harness.loop` (AST) | D-2 (moved, not copied) | P0 |
| TC-005 | Integration | A scripted first-version run: one unbacked `submit_answer`, one `cannot_answer` with `too_hard`, then a backed answer | Each tool reply equals `"Answer rejected: "` + the gate function's text for that input; the run ends `answered`; `rejected_answers == 2` | D-2, R-005, R-006 | P0 |
| TC-006 | Unit | `harness.app.HARNESS` and `AgentVersion` | `HARNESS.name == "harness"`; `HARNESS.ask is harness.app.ask`; `AgentVersion("x", f)` holds both fields | D-3 | P0 |
| TC-007 | Integration | `run_evals(config, path, version=fake)` where `fake.ask` returns canned results (answered right, `cannot_answer`, failed); `harness.app.open_session` replaced by a spy | Rows carry the outcomes of the canned results; the spy is never called; `fake.ask` got `echo=False`, a label ending `-r1`, and the question's date; passing the version as a sixth positional argument raises `TypeError` | D-3, R-011 | P0 |
| TC-008 | Integration | Two scripted evals: default version, and a fake version named `"other"` | Scorecards hold `setup.agent == "harness"` and `"other"`; both `schema_version == 1`; `setup_record(...)` itself returns no `agent` key; the file name pattern is unchanged | D-4 | P0 |
| TC-009 | Integration | `main(version=fake)` with a fake named `pydantic_agent`: `--help`; an unset key variable; `ask "q"` | Usage starts `usage: pydantic_agent`; the key error is one line `pydantic_agent: error: ...`, exit 2; `ask` calls `fake.ask` and prints its result. `main()` with no argument still prints `harness: error:` | D-3, R-001 | P0 |
| TC-010 | Unit | `compare(old, new)` on hand-built scorecards: `agent` harness vs pydantic_agent; no key vs harness; no key vs pydantic_agent | One notice `{"kind": "differs", "field": "agent", "old": "harness", "new": "pydantic_agent"}`; none; one with `old == "harness"`. `check_comparable` raises nothing in all three. `render` prints `agent differs: harness → pydantic_agent` | D-4 | P0 |
| TC-011 | Unit | AST scan of every file under `harness/` | No module imports `pydantic_agent` or `pydantic_ai` | Architecture rule (one-way), I-5 | P1 |

### T-002: install, framework facts, models

| ID | Type | Sets up / does | Asserts | Covers | Pri |
|---|---|---|---|---|---|
| TC-020 | Unit | Read `README.md` | The install line holds `pydantic-ai-slim[openai,anthropic]==2.81.0`. A line beside it names each of the 11 packages of D-17 as `name==version`, and each version equals `importlib.metadata.version(name)` | D-17, F-5, I-5 | P0 |
| TC-022 | Probe | An agent built in the test: four `Tool.from_schema` and two `ToolOutput(StructuredDict(...))` from `TOOL_SPECS`; a `FunctionModel` records what it is given | Function tools and output tools together: names, descriptions and parameter schemas equal `TOOL_SPECS` for all six; nothing else is offered | D-5, D-7, R-002 | P0 |
| TC-023 | Probe | A tool that raises `ToolFailed("Query refused: X")` 8 times in a row with the default budgets | The model's next request holds exactly that text, marked as a failed tool call; the run is not ended by a framework budget | D-6 | P0 |
| TC-024 | Probe | An output validator that raises `ModelRetry("Answer rejected: X")` | The next request holds a retry part whose content is exactly `Answer rejected: X` | D-7, R-005 | P0 |
| TC-025 | Probe | `submit_answer` with `headline_value: "12"` (text); a turn with two finishing calls | The validator receives the arguments as sent (text, not coerced or refused); only the first finishing call of a turn reaches the end of the run | D-7 | P0 |
| TC-026 | Probe | `retries={'tools': 8, 'output': 8}`, `UsageLimits(request_limit=8)`; 7 failed calls spread over two tools, then 7 rejected finishes in a second run | Neither run is ended by a framework budget; a ninth request raises `UsageLimitExceeded` | D-8 | P0 |
| TC-027 | Probe | A reply with text and no tool call | At the stepping layer the next request holds a `RetryFeedbackPart` whose content is exactly `Please include your response in a tool call.`; the scripted model receives that text wrapped in `<system>` tags in a user turn (corrected 2026-12-16) | D-10 | P0 |
| TC-028 | Probe | `agent.iter(...)` stepped node by node inside `asyncio.run` | Each model reply (its tool calls) and each request to the model is visible at a node, with the usage so far; the final result is the accepted output | D-11 | P0 |
| TC-029 | Probe | A test-local exception raised from a tool, from the validator, and from the body of the stepping loop | In all three it leaves `agent.iter` as the same exception object, and the scripted model gets no further request | D-9 | P0 |
| TC-030 | Probe | One turn: a data tool call with arguments `{bad` and a valid finishing call | The run does not end with that output: the model is asked again (retry-wins) | D-15, F-2 | P0 |
| TC-031 | Probe, then unit (amendment A-1) | A data tool call and a finishing call with arguments `[]`, `"x"`, `1`, `null`, and with text that is not JSON; once on a bare scripted model, once wrapped in `RetryingModel` | Values: the JSON texts `[]`, `[1,2]`, `"x"`, `1`, `null` and a Python list. Bare, data tool: the framework raises out of the run. Bare, finishing tool: no raise; the framework sends a validation message and asks again, and our validator is not called. Wrapped: the tool function, or the output validator, receives the marker object of design D-5 and nothing is raised; the non-JSON text is unchanged and the framework asks the model again. Python `None` and the empty string are passed through unmarked and arrive as `{}`: a data tool call then counts as a failed call and a finishing call as a rejected finish, by the harness's own form checks (corrected 2026-12-16; the last sentence added at the arbiter's request) | D-5, D-11, F-3 | P0 |
| TC-034 | Integration | `RetryingModel` around a scripted model that raises `ModelHTTPError(503)` twice, then replies; `model_retry_waits = [15, 30, 60]` | The run completes; the waits asked for are `[15, 30]`; `waited.retries == 2`, `waited.seconds == 45`; the trace holds two `model_retry` events with `attempt`, `status == 503`, `wait_seconds` | R-009, D-12 | P0 |
| TC-035 | Unit | The same wrapper: always 503 with `max_model_retries = 3`; status 400; `max_model_retries = 0`; `retry_after` 500 and 5 | 4 requests then the error leaves, `waited.retries == 3`; 400: 1 request, no wait; 0: 1 request; waits are 120 (the cap) and 15 (the schedule wins) | R-009, D-12 | P0 |
| TC-036 | Unit | A 503 whose body and message hold `sk-test-SECRET` and `\x1b[2J` | The `model_retry` trace line and the printed notice hold neither; they hold `[key removed]` | D-12, D-16, N-4, F-1 | P0 |
| TC-037 | Unit | `open_model` for one `openai_compatible` and one `anthropic` profile | The result is a `RetryingModel` around an `OpenAIChatModel` / `AnthropicModel`; model name and `max_tokens` are the profile's; the Anthropic settings carry the profile's `effort`; no model name string is passed to the framework | D-14, R-008 | P0 |
| TC-038 | Unit | Import `tests.pydantic_support` | `pydantic_ai.models.ALLOW_MODEL_REQUESTS is False`; calling a real `OpenAIChatModel` in a run raises the framework's "requests not allowed" error and reaches no SDK method (spy) | D-18, R-014, N-1 | P0 |
| TC-SEC-04 | Security | `open_model` for every profile in the repo's `harness.toml` (the `gemini` variable set to a made-up value with `monkeypatch.setenv`; `ANTHROPIC_API_KEY` removed) | Each SDK client has `max_retries == 0`; the OpenAI client's key and base URL are the profile's; the Anthropic profiles raise no `UserError`; an `openai_compatible` profile with an empty key is refused with `ConfigError` before any client is built; no SDK request method is called (spy) | F-4, D-14, R-008, UF-012 | P0 |
| TC-SEC-06 | Security | `import pydantic_agent`; then a small scripted run with `HOME` and `XDG_CACHE_HOME` set to `tmp_path` | `pydantic_ai._version_check.version_check_enabled()` is False; `pydantic_ai.BANNER_ENABLED` is False; no `pydantic-ai` folder exists under `tmp_path` after the run | F-7, D-13, SC-003 | P0 |

### T-003: the agent answers and declines

| ID | Type | Sets up / does | Asserts | Covers | Pri |
|---|---|---|---|---|---|
| TC-040 | Unit | `build_agent(system_prompt)`; a scripted model records what it is offered | Six tools; each name, description and schema equals its `TOOL_SPECS` entry; no seventh tool | R-002, D-5, D-7 | P0 |
| TC-041 | Unit | The same agent | `instrument` resolves to off; `end_strategy == 'graceful'`; the four data tools are sequential; no toolsets, capabilities or native tools are set | F-7, F-8, security constraints | P1 |
| TC-042 | Integration | `ask(config, "EMEA March?", echo=False, as_of=<date>)`; the scripted model records its first request | The system text it receives equals `harness.loop.system_prompt(metrics, as_of)`; the user text equals the question | R-004 | P0 |
| TC-043 | Integration | Scripted: `run_sql` with two statements; `run_sql` on `fact_orders` with no status filter; `query_metric`; then a finish | The first reply equals `Toolbox.call`'s refusal text for the same arguments and is marked failed, and no query is stored; the second reply's JSON has the harness's warning and `query_id == "q1"`; `result.warnings` holds it; the metric query id is in `toolbox.metric_query_ids` | R-003, I-7, D-5, D-6, SC-004 | P0 |
| TC-044 | Integration | Scripted: `run_sql`, then a backed `submit_answer` | `status == "answered"`; the answer ends " As of <date>." and has `as_of`; the free-SQL caveat is added exactly when the first version adds it; `steps == 2`; `usage` has `input_tokens` and `output_tokens` | R-005, D-7 | P0 |
| TC-045 | Integration | Scripted: `run_sql`, `submit_answer` with headline 123.0, then the right one | The model's second request holds `Answer rejected: ` + `evidence_problem`'s text naming 123.0; the run ends `answered`; `rejected_answers == 1`. With an unbacked figure in the text, `text_rejections == 1` | R-005, N-3, D-7 | P0 |
| TC-046 | Integration | Scripted: `cannot_answer` with `too_hard`, then a valid one | The first is sent back with `CANNOT_ANSWER_FORM` (it lists the three categories); the run ends `cannot_answer`; the explanation ends " As of <date>."; `rejected_answers == 1` | R-006 | P0 |
| TC-047 | Integration | Scripted run of three tool calls, a rejected finish, an accepted finish | Trace kinds in order: `run_start`, then `model_turn` and `tool_result` three times, `model_turn`, `answer_rejected`, `model_turn`, `answer_accepted`, `run_end`. `tool_result` has `name`, `input`, `output`, `is_error`; `model_turn` has `tool_calls` as name and input. No line holds `api_key`, the made-up key, or the text `ModelResponse(` | R-010, D-11, N-4 | P0 |
| TC-048 | Integration | Scripted: one refused query, one good query, one rejected finish, one accepted finish | `tool_calls == 4` (finishing calls and the failed call included); `tool_errors == 1`; `recovered_tool_calls == 0`; `seconds > 0`; `model_retries == 0` | Data model | P1 |
| TC-049 | Integration | `ask` with no curated file; `ask` whose run raises a `RuntimeError` from a stubbed `run_agent`; a normal run | No curated file: `LakeError`, `open_model` spy not called, no file under `runs/`. In the other two the DuckDB connection is closed (spy on `close`); the `RuntimeError` is not swallowed. `inspect.signature(ask)` has the first version's five parameters | Backend table, Reliability, D-1 | P0 |
| TC-050 | Integration | Profiles with `recover_text_tool_calls=True`, with `fallbacks="default"`, with neither; `ask(echo=True)` and `ask(echo=False)` | With echo, stdout holds one line naming the ignored setting and the trace one `setting_ignored` event; with neither setting, none; with `echo=False`, stdout holds no such line | D-15, UF-013 | P1 |
| TC-051 | Integration | One turn: a valid `cannot_answer`, then `run_sql`; `Toolbox.call` replaced by a recording stub | The run ends `cannot_answer`; the stub recorded no call; the tool's reply was `ALREADY_ACCEPTED`; `tool_calls` and `tool_errors` did not count it | D-7, F-2, UF-009 | P0 |
| TC-SEC-02b | Security | One turn: `run_sql` with arguments `{bad`, and a valid `submit_answer`; the next turn is a valid `cannot_answer` | The run ends `cannot_answer`. The dropped answer's `answer_accepted` event is followed by `answer_superseded`; the last acceptance event in the trace is the `cannot_answer_accepted` that matches `result.answer`. `rejected_answers == 0` | F-2, D-7, D-15, UF-009 | P0 |
| TC-SEC-03a | Security | Table-driven. Each of the four data tools and both finishing tools with arguments `[]`, `"x"`, `1`, `null`; `run_sql` with `sql` as a list, a number, `null`; `describe_table` with `table` as a list. Then a valid finish | Each gives exactly one failed tool call (`tool_errors == 1`), a traced `tool_result` with `is_error`, a reply of `Arguments must be a JSON object.` or `<tool> failed: <type name>: ...` of at most 80 cleaned characters, and no exception; the run ends with the valid finish (corrected 2026-12-16 to match design D-5: a finishing tool gives one rejected finish) | F-3, D-5, D-7, UF-010 | P0 |
| TC-SEC-07 | Security | AST scan of `pydantic_agent/`; one turn with two `run_sql` calls against a `Toolbox` stub that fails if entered twice at once | No module imports `duckdb`; the stub saw the two calls one after the other, in the order the model sent them | SC-004, I-7, D-5 | P0 |

### T-004: the agent stops by the harness's rules

| ID | Type | Sets up / does | Asserts | Covers | Pri |
|---|---|---|---|---|---|
| TC-060 | Integration | `max_tool_errors = 3`; scripted: a refused `run_sql`, an unknown table in `describe_table`, a refused `query_metric`, then two more turns | `status == "failed"`, `reason == "3 failed tool calls; stopping."`; the scripted model was asked 3 times, not 5; trace ends `run_failed`, `run_end` | R-007, D-8, D-9, UF-005 | P0 |
| TC-061 | Integration | Scripted: a call to tool `no_such_tool`; a `run_sql` with arguments `{bad`; then a finish. Then the same with `max_tool_errors = 2` | First run: `tool_errors == 2`, two traced `tool_result` events with `is_error`, the run ends with the finish. Second run: failed with `2 failed tool calls; stopping.` | D-11, R-007 | P0 |
| TC-062 | Integration | `max_submit_attempts = 3`; scripted: four unbacked finishes. Then: one rejected `cannot_answer` and two rejected `submit_answer` | Failed after the third with `Answer rejected 3 times. Last reason: ` + the third problem; the model was asked 3 times. The mixed run fails the same way | R-007, D-8, N-3, UF-004 | P0 |
| TC-063 | Integration | Scripted: text-only replies. (a) two, then a valid finish; (b) three | (a) ends with the finish; two `nudge` trace events; `rejected_answers == 0`, `tool_errors == 0`. (b) failed with `The model kept stopping without submitting an answer.` after the third reply | D-10, R-007, UF-005 | P0 |
| TC-064 | Integration | `max_steps = 4`; scripted: `list_tables` on every turn | Failed with `Step budget of 4 used up without an accepted answer.`; `steps == 4`; the model was asked exactly 4 times | R-007, D-8 | P0 |
| TC-065 | Integration | `max_steps = 20`, `max_tool_errors = 3`, `max_submit_attempts = 3`; scripted: 2 failed calls on one tool, 2 rejected finishes, 2 text-only replies, then a valid finish | The run ends `answered`: no counter borrowed from another and no framework budget ended it | D-8 | P0 |
| TC-066 | Integration | Through `ask`, model wrapped in `RetryingModel`. (a) 503 twice, then a normal script; (b) always 503, `openai_compatible` profile; (c) always 503, `anthropic` profile; (d) 400 | (a) `answered`, `model_retries == 2`, `retry_wait_seconds == 45`. (b) `Model server error 503: <detail> (after 3 retries)`. (c) `Anthropic API error 503: <detail> (after 3 retries)`. (d) `Model server error 400: <detail>`, one request | R-009, D-12, D-16, UF-006 | P0 |
| TC-067 | Integration | The model raises the framework's connection error (base URL `https://u:p@host:1/v1?key=sk-test-SECRET`); the same for an `anthropic` profile; an Anthropic authentication error | `Can't reach https://host:1/v1. Is the local server running?`; `Can't reach the Anthropic API: <detail>`; ``No Anthropic credentials. Run `ant auth login` or set ANTHROPIC_API_KEY.`` | D-16, UF-007 | P0 |
| TC-068 | Integration | Table-driven over every row of the D-16 table, plus `ContentFilterError`, another `UnexpectedModelBehavior`, and a plain `RuntimeError` | Each framework error gives `status == "failed"` with exactly the table's text, a `run_failed` and a `run_end` event, and no exception out of `ask`. `ContentFilterError` gives `The model declined the request.` The `RuntimeError` is raised, not hidden | D-16, Reliability | P0 |
| TC-069 | Integration | The made-up key inside: a status error's message, a connection error's text, a retried 503 | Through `ask(echo=True)`: the key is absent from `result.reason`, every trace line and stdout; `[key removed]` is present where the text was kept | N-4, D-16, SC-002 | P0 |
| TC-SEC-01a | Security | The scripted model raises `UnexpectedModelBehavior("bad", body=B)` and `ModelHTTPError(500, ..., body=B)`, where `B` holds `sk-test-SECRET` and `\x1b[2J` and is 2,000 characters long | For each: `result.reason`, the trace file and stdout hold neither the key nor an ESC byte; the reason after its prefix is at most 300 characters | F-1, N-4, D-16, UF-011 | P0 |
| TC-SEC-02a | Security | `max_tool_errors = 3`; two failed calls; then one turn: a valid `cannot_answer` and a `run_sql` that would fail; `Toolbox.call` wrapped by a recorder | The run ends `cannot_answer`, not failed; the recorder saw no call after the acceptance; `tool_errors == 2` | F-2, D-7, UF-009 | P0 |
| TC-SEC-05 | Security | A scripted call to a tool named `x\x1b[2J`, `ask(echo=True)` | Stdout holds no ESC byte; the trace JSON line, once decoded, holds the full name | F-6, D-11, UF-011 | P1 |

### T-005: command line, evals, parity, README

| ID | Type | Sets up / does | Asserts | Covers | Pri |
|---|---|---|---|---|---|
| TC-080 | Integration | `run_evals(config, GOLDEN, version=PYDANTIC_AGENT)` over scripted runs of each kind: right number, wrong number, rightly declined, wrongly declined, three rejected finishes | The five rows have outcomes `correct`, `wrong_number`, `declined_rightly`, `declined_wrongly`, `failed`; each row has exactly the first version's row fields; each `trace` file exists; failure reasons are `wrong number`, `declined an answerable question`, and the limit's text | R-011, D-3 | P0 |
| TC-081 | Integration | Five scripts, one per outcome, each written once as a neutral list of turns. Each is run through `harness.app.ask` (as a `ScriptedSession`) and `pydantic_agent.app.ask` (as a `FunctionModel`) on the same curated file | For each of the five: equal `status`, equal `answer`, equal `outcome_of(question, expected, result)`. The `wrong_number` and `failed` scripts include an unbacked headline that neither version accepts | R-013, N-3, G-3, D-18 | P0 |
| TC-082 | Integration | The same five pairs of runs | `tool_calls`, `rejected_answers`, `text_rejections`, `tool_errors` and `len(warnings)` are equal in both versions. A difference stops the build for a report; it is not "fixed" by changing either count | Data model, R-011 | P1 |
| TC-083 | Integration | An `openai_compatible` and an `anthropic` profile through the real `open_model`, with the SDK client given a mock HTTP transport that records the request and returns one canned finishing call (P-9). Model requests are allowed only inside this test | Q-1 (e): the system text sent equals `system_prompt(metrics, as_of)` and the first user message equals the question, with no added block. Q-1 (f): the request lists exactly the six tools and no native tool. The `Authorization` or `x-api-key` header is the profile's made-up key and goes only to the profile's host | R-004, Q-1 (e) (f), F-8, D-14 | P0 |
| TC-084 | Integration | The same transport, with canned replies that lead to: a rejected finish and a failed tool; a refusal stop reason | Pins what was observed for Q-1 (a) how the rejection and the failed tool are sent on the next request, (b) whether `strict` is on the Anthropic tool schemas, (c) whether a `fallbacks` field is sent, (d) that a refusal ends the run with `The model declined the request.` The README states the same four facts | Q-1 (a) to (d), D-15, D-16 | P1 |
| TC-085 | Unit | Read `README.md` | It has a section for the second version that holds: the two commands (`python -m pydantic_agent ask`, `eval`); a lines-of-code comparison naming `harness/loop.py`, `harness/models/`, `harness/model_retry.py` and the `pydantic_agent/` modules; "what the framework handles"; "what it hides"; and each difference by name: the fixed nudge text (D-10), text tool calls not recovered, strict schemas, `fallbacks` (D-15), and retry-wins (F-2) | R-015, D-10, D-15, G-4 | P0 |
| TC-089 | Unit | List `pydantic_agent/*.py` | Exactly `__init__`, `__main__`, `app`, `run`, `tools`, `models`; each file is at most 300 lines; `__main__.py` contains `main(PYDANTIC_AGENT)` | D-1, I-3 | P1 |
| TC-SEC-01b | Security | A scripted eval of one question whose run fails with the two errors of TC-SEC-01a | The scorecard row's `failure_reason`, the keys of `summary.failure_reasons`, and the eval's stdout hold neither the key nor an ESC byte | F-1, N-4, UF-011 | P0 |
| TC-SEC-03b | Security | A scripted eval of two questions; the first run meets a tool call with arguments `[]`, then finishes | The scorecard is `complete` with both rows; the first row has `tool_errors == 1` | F-3, UF-010 | P0 |

## Checks that are commands, not tests

| ID | When | Command | Expected | Covers |
|---|---|---|---|---|
| CK-1 | Every task | `.venv/bin/python -m pytest -q` | Green; the count is 991 plus the new tests so far | N-2, I-1, I-2, R-014 |
| CK-2 | Every task | `git diff --name-only main -- tests/` and `git status --short tests/` | Only new files; no existing test file listed | N-2, I-1 |
| CK-3 | Every task | `git diff --name-only main -- harness/` | A subset of: `answer_gate.py`, `loop.py`, `app.py`, `evals.py`, `__main__.py`, `compare.py`. After T-001 it does not change | N-5, I-6 |
| CK-4 | T-002 | `uv pip list --python .venv/bin/python` before and after the one install command; `uv pip check --python .venv/bin/python` | Exactly the 11 packages of D-17 added; none of the 23 already installed changed; check passes. The install ran once, after the design approval | N-6, I-5, D-17, F-5 |
| CK-5 | Every task | A scratchpad script that measures each new or edited function and file | Functions ≤ 40 lines, files ≤ 300, nesting ≤ 3, complexity ≤ 10, ≤ 4 parameters, or a `limit:` comment at the spot | I-3 |
| CK-6 | Every task | `grep -rn "sk-\|api_key *= *\"" pydantic_agent/ README.md` and a read of the diff | No secret in any file; test keys are made up and only in tests | N-4, definition of done |
| CK-7 | Verify, after T-005 | `.venv/bin/python -m pydantic_agent --help`; `.venv/bin/python -m pydantic_agent --model local eval --repeat 2` with no model server | Exit 0; then exit 1 with a complete scorecard of 16 failed rows | Contract `verified_means`, R-012 |

Review-only (no automation): `docs/architecture.md` has rows for `harness/answer_gate.py` and `pydantic_agent/`; each `except` in `run.py` and `models.py` matches a row of the D-16 table; no `str(error)`, `repr(error)`, `.body`, `.headers` or `__cause__` of a framework or SDK error is used; the validator never sets `RunResult.status`; the README's line counts match `wc -l` on the commit (P-10); the README reads sensibly.

## Failure categories

| Category | Cases |
|---|---|
| Bad input (from the model) | TC-SEC-03a, TC-SEC-03b, TC-061, TC-046, TC-045 |
| Something it depends on fails (model, server) | TC-034, TC-035, TC-066, TC-067, TC-068, E2E-005 |
| Limits | TC-060, TC-062, TC-063, TC-064, TC-065, E2E-003 |
| Bad setup | E2E-007, TC-049, TC-SEC-04 |
| Secrets and awkward text | TC-036, TC-069, TC-SEC-01a, TC-SEC-01b, TC-SEC-05, TC-047 |
| Order of events | TC-051, TC-SEC-02a, TC-SEC-02b, TC-SEC-07 |
| Not allowed, not there, concurrency of users | Skipped: one local user, no stored records, one run at a time |

## Coverage

### Requirements and must-nots

| ID | Cases |
|---|---|
| R-001 | E2E-001, E2E-008, TC-009, TC-089 |
| R-002 | TC-040, TC-022 |
| R-003 | TC-043, TC-SEC-07 |
| R-004 | TC-042, TC-083 |
| R-005 | TC-001, TC-002, TC-005, TC-044, TC-045, E2E-001 |
| R-006 | TC-003, TC-046, E2E-002 |
| R-007 | TC-060, TC-061, TC-062, TC-063, TC-064, E2E-003 |
| R-008 | E2E-007, TC-037, TC-SEC-04 |
| R-009 | TC-034, TC-035, TC-066 |
| R-010 | TC-047 |
| R-011 | TC-007, TC-080, E2E-004, E2E-006 |
| R-012 | E2E-005, CK-7 |
| R-013 | TC-081 |
| R-014 | TC-038, CK-1 |
| R-015 | TC-085 |
| N-1 | TC-038, CK-1 |
| N-2 | CK-1, CK-2 |
| N-3 | TC-002, TC-045, TC-062, TC-081 |
| N-4 | TC-036, TC-047, TC-069, TC-SEC-01a, TC-SEC-01b, CK-6 |
| N-5 | CK-3, TC-004 |
| N-6 | CK-4, TC-020 |

### Design decisions

| ID | Cases |
|---|---|
| D-1 | TC-089, TC-049 |
| D-2 | TC-001, TC-002, TC-003, TC-004, TC-005 |
| D-3 | TC-006, TC-007, TC-009, E2E-004, E2E-007, E2E-008 |
| D-4 | TC-008, TC-010, E2E-004, E2E-006 |
| D-5 | TC-022, TC-031, TC-040, TC-043, TC-SEC-03a, TC-SEC-07 |
| D-6 | TC-023, TC-043 |
| D-7 | TC-024, TC-025, TC-044, TC-045, TC-051, TC-SEC-02a, TC-SEC-02b |
| D-8 | TC-026, TC-060, TC-062, TC-064, TC-065 |
| D-9 | TC-029, TC-060 |
| D-10 | TC-027, TC-063, TC-085 |
| D-11 | TC-028, TC-047, TC-061, TC-SEC-05 |
| D-12 | TC-034, TC-035, TC-036, TC-066 |
| D-13 | TC-SEC-06 |
| D-14 | TC-037, TC-SEC-04, TC-083 |
| D-15 | TC-030, TC-050, TC-084, TC-085, TC-SEC-02b |
| D-16 | TC-066, TC-067, TC-068, TC-069, TC-SEC-01a, E2E-005 |
| D-17 | TC-020, CK-4 |
| D-18 | TC-038, TC-081 |
| Q-1 (a) to (d) | TC-084 |
| Q-1 (e), (f) | TC-083 |

### Security findings and callouts

| ID | Cases |
|---|---|
| F-1 | TC-SEC-01a, TC-SEC-01b, TC-036, TC-069 |
| F-2 | TC-SEC-02a, TC-SEC-02b, TC-051, TC-030 |
| F-3 | TC-SEC-03a, TC-SEC-03b, TC-031 |
| F-4 | TC-SEC-04 |
| F-5 | TC-020, CK-4 (the online vulnerability scan is the user's) |
| F-6 | TC-SEC-05 |
| F-7 | TC-SEC-06, TC-041 |
| F-8 | TC-083, TC-041 |
| F-9 | TC-SEC-04 (key and base URL are the profile's); no new behaviour, as the review says |
| F-10 | None in this feature: it is the first version's code, kept out by I-6. Its twin in the second version is TC-SEC-03a. A ticket was approved |
| SC-001 | TC-020, CK-4 · SC-002: TC-069, TC-SEC-01a, TC-SEC-04 · SC-003: TC-SEC-06 · SC-004: TC-043, TC-SEC-07 |

### LLM Top 10

| Entry | Status in the review | Cases |
|---|---|---|
| LLM01 | Risk, accepted | TC-045, TC-081 (the gate holds); direct and indirect injection against a real model is the user's run |
| LLM02 | Gap, F-1 | TC-SEC-01a, TC-SEC-01b |
| LLM03 | Gap, F-5 | TC-020, CK-4 |
| LLM04, LLM08 | N/A | TC-041 (no toolsets, no capabilities); no training or embedding code exists to test |
| LLM05 | Gap, F-2, F-3, F-6 | TC-SEC-02a, TC-SEC-02b, TC-SEC-03a, TC-SEC-03b, TC-SEC-05 |
| LLM06 | Pass | TC-SEC-07, TC-083 |
| LLM07 | Pass | TC-042, TC-047 (the trace holds no prompt) |
| LLM09 | Pass | TC-081, TC-SEC-02b |
| LLM10 | Gap, F-4 | TC-SEC-04, TC-064, TC-065 |

### Flows

| Flow | Cases |
|---|---|
| UF-001 | E2E-001, TC-042, TC-043, TC-044, TC-047 |
| UF-002 | E2E-002, TC-046 |
| UF-003 | E2E-004, E2E-006, TC-080, TC-081 |
| UF-004 | E2E-003, TC-045, TC-062 |
| UF-005 | TC-060, TC-061, TC-063, TC-064, TC-065 |
| UF-006 | TC-034, TC-035, TC-066 |
| UF-007 | E2E-005, TC-067, TC-068 |
| UF-008 | E2E-007, E2E-008, TC-049 |
| UF-009 | TC-051, TC-SEC-02a, TC-SEC-02b |
| UF-010 | TC-SEC-03a, TC-SEC-03b |
| UF-011 | TC-SEC-01a, TC-SEC-01b, TC-SEC-05, TC-069 |
| UF-012 | TC-SEC-04 |
| UF-013 | TC-050 |

## Gaps

| Gap | Why | What to do |
|---|---|---|
| Nothing runs against a real model | N-1 and the contract's hard stop | The user's run after T-005; whether it is a merge condition is the user's call |
| Known vulnerabilities in the 11 packages | Needs network and a scanner not on the approved list (F-5) | The user runs a scan once, online |
| F-10, the first version's crash on non-text arguments | `harness/tools.py` is outside the approved list (I-6) | The approved ticket |

No requirement, decision, finding or flow is without a case.
