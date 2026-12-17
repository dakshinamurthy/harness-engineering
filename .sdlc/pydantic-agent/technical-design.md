# pydantic-agent — Technical Design

> Written for the engineer who will build it. Spec: [`feature-spec.md`](./feature-spec.md). Contract: [`goal-contract.yaml`](./goal-contract.yaml).

| Field | Value |
|:------|:------|
| **Author / Reviewers** | orchestrator (Fable 5.2) / arbiter (Sonnet), the user |
| **Issue** | none |
| **Status** | Approved by the user on 2026-12-16 ("Approved"): the design with the six recommendations (D-2, D-3, D-4, D-10, D-15, D-17), the six files under `harness/`, and the install into the project `.venv` |
| **Feature flag** | None. The second version is its own command; the first is untouched for anyone who does not run it. |

## TL;DR

- A package `pydantic_agent/` runs the same question through PydanticAI 2.81.0. It owns about five small modules; data access and answer checking stay in `harness/`.
- One flow must work end to end: `python -m pydantic_agent ask "..."` answers, declines or fails by the first version's rules, and `eval` writes a scorecard `harness compare` reads.
- Three decisions shape the code: the answer gate moves out of the loop class so both versions call it (D-2); the harness's limits are counted by our code, not the framework's retry budgets, because the framework counts differently (D-8); the run is stepped node by node so every turn is traced and can be stopped (D-11).
- Six files under `harness/` change: one new (`answer_gate.py`) and five edited (`loop.py`, `app.py`, `evals.py`, `__main__.py`, `compare.py`) (D-2, D-3, D-4). Spec rule N-5 makes that list the user's decision.
- Four behaviours cannot match the first version and are listed for the user (D-10, D-15).
- Facts marked **probed** were observed by the orchestrator on 2026-12-16 with the framework installed in a scratch environment and its scripted model, offline. The arbiter could not repeat them (the project environment does not have the framework yet), so the first build task repeats each as a test. Facts marked **not verified** are open question Q-1.
- Arbiter (Sonnet, 2026-12-16; suite 991 passed): D-1, D-5, D-6, D-7, D-9, D-16, D-18 inside; D-8, D-11, D-12, D-13, D-14 edge; D-2, D-3, D-4, D-10, D-15, D-17 outside, meaning the user decides.

## MVP Scope

| In the MVP | Deferred |
|---|---|
| `ask` and `eval` through PydanticAI, all profiles in `harness.toml` | `pydantic-evals`, streaming, multi-turn |
| Same six tools, prompt, gate, limits, five outcomes, scorecard | Typed result models in place of the two finishing tools |
| Retries of 429 and 5xx on the harness's schedule, counted in the scorecard | The framework's own HTTP retry transport (needs another package) |
| Trace file with the first version's event kinds | Logfire or OpenTelemetry tracing |
| New dependency: `pydantic-ai-slim[openai,anthropic]==2.81.0` (R-001; 11 packages, listed in D-17) | The full `pydantic-ai` package (94 packages) |

## Decision Log

| # | Decision | Chosen | Rejected alternative | Why |
|---|---|---|---|---|
| D-1 | Modules of `pydantic_agent/` | `__init__.py` (switches, D-13), `__main__.py`, `app.py` (`ask`), `run.py` (stepping and endings), `tools.py` (run state, six tools, validator), `models.py` (profile to model, retrying wrapper) | One file | Each stays under 300 lines and has one concept |
| D-2 | Answer gate (O-1) | Move the gate's rules from `harness/loop.py` to a new `harness/answer_gate.py` as three functions: `form_problem(answer, queries)` (form, headline, text, citations; returns the problem text), `evidence_problem(answer, results)` and `decline_problem(answer, queries)` (each returns `(problem, figures)`). The moved text is unchanged. `loop.py` keeps `AgentRun._cited_results`, called once per well-formed submit between the first two, and keeps `NUDGE`, `SYSTEM_PROMPT`, its docstring, counters, trace events and the "Answer rejected:" wrapping. | Copy about 110 lines into the new package | A second caller now exists; one gate cannot drift. Three tests reach into the loop and fix the shape: `tests/test_loop.py:236-243` patches `AgentRun._cited_results` and counts one call per submit, `tests/test_loop.py:247` reads the module docstring, `tests/test_cannot_answer.py:312` reads `loop.NUDGE` (found by the arbiter; the first draft missed them). All three stay as they are, so no test changes. **Edits `harness/`: N-5.** |
| D-3 | Which version runs (O-2) | `harness/app.py` gains `AgentVersion(name, ask)` and `HARNESS`. `run_evals(..., version=HARNESS)` (a sixth parameter, keyword-only; its existing `limit:` comment is updated to say why) and `main(version=HARNESS)` take it. `pydantic_agent/__main__.py` is `sys.exit(main(PYDANTIC_AGENT))`. `grade_one` and `_run_all` take the bound `ask` in place of `config` (they use `config` for nothing else, `harness/evals.py:142-200`). The parser's program name and the `error:` prefix use `version.name`. | A second eval run and a second command line in the new package (about 140 lines copied) | Same grading, printing and exit codes by construction (R-001, R-011, R-012). No test calls `grade_one` or `_run_all` (checked by search). **Edits `harness/`: N-5.** |
| D-4 | Scorecard mark (O-3) | `run_evals` (not `setup_record`, which `tests/test_scorecard.py:196` pins) writes `setup.agent` = `version.name` for both versions. A scorecard without the key is from the first version. `schema_version` stays 1. `compare` adds one notice when the two differ and still compares. File names are unchanged. | A new schema version; a version in the file name | Follows `data_source` (`harness/scorecard.py:85-88`): a new key with a stated default. The two tests that compare a whole setup build it without `run_evals` (`tests/test_scorecard.py:62`, `:83`). **Edits `harness/`: N-5.** |
| D-5 | Data tools | Four `Tool.from_schema(...)` built from `harness.tools.TOOL_SPECS` (name, description, `input_schema`), each an `async` function with `sequential=True` that calls `Toolbox.call(name, arguments)`. Arguments that are valid JSON but not an object never reach our code. For a data tool the framework raises its own error out of the run; for a finishing tool it sends the model its own validation message and asks again without calling our validator, so our counters would not see it (probed 2026-12-16; corrected after T-002's first attempt, user 2026-12-16: "Yes"). `None` and the empty string are not such a case: the framework reads them as no arguments (`{}`), and they pass through unmarked to the tool or the gate, which refuses them by its own form check. So `RetryingModel` (D-12) replaces such arguments in the model's reply with the marker `{"_arguments_were_not_an_object": true}`; the data tool function sees the marker and raises `ToolFailed("Arguments must be a JSON object.")`, and for a finishing tool the gate's form check rejects the marker object as a rejected finish (amendment A-1, user 2026-12-16: "Approved"); any `Exception` from `Toolbox.call` becomes `ToolFailed(f"{name} failed: {type name}: {clean(text, 80)}")` and is traced. Both count as failed tool calls (security F-3; wording per the arbiter). | Decorated functions with typed arguments | **Probed:** the scripted model is given name, description and schema equal to `TOOL_SPECS` for all six tools. `async` and sequential keep every DuckDB call on one thread, in the order the model gave. |
| D-6 | A failed data tool call | Raise `ToolFailed(outcome.content)` | `ModelRetry`; returning the error as a normal result | **Probed:** the text reaches the model unchanged, marked failed, and uses none of the framework's retry budget. |
| D-7 | Finishing tools | `output_type=[ToolOutput(StructuredDict(schema), name=..., description=...)]` for `submit_answer` and `cannot_answer`; one output validator reads `ctx.tool_name`, checks the arguments are an object, and calls the gate (D-2). A gate-accepted answer is held as pending in `RunState`; `run.py` sets the run's status and answer only from the framework's final result. If the framework drops a pending answer, the trace gets `answer_superseded` and nothing is counted. After an accepted `cannot_answer`, a data tool returns `harness.loop.ALREADY_ACCEPTED` without calling `Toolbox` and without counting (security F-2). | Pydantic models as output types | Keeps the schemas the model sees today. **Probed:** arguments arrive unvalidated, as in the first version, so the gate's own form checks still run; the first finishing call in a turn wins. |
| D-8 | Limits (O-4) | Our counters in a `RunState`: failed tool calls, finish attempts, nudges. `UsageLimits(request_limit=max_steps)`. The framework's own budgets are set to `max_steps` (`retries={'tools': n, 'output': n}`) so they never end a run before ours. | The framework's budgets as the limits | **Probed:** the framework counts failures per tool, and its output counter mixes text-only replies with rejected finishes in a way that fits neither `max_tool_errors` nor `max_submit_attempts`. |
| D-9 | Ending a run early | One exception, `RunStopped(reason)`, raised from a tool, the validator or the stepping loop | Cancelling the run | **Probed:** it leaves the run unchanged from all three places. |
| D-10 | Model stops without a tool call (O-4) | The framework sends its fixed text, "Please include your response in a tool call." (the stepping loop sees exactly this; the model receives it wrapped in `<system>` tags in a user turn, which the README notes); we count it, allow two and fail the third with the first version's reason | Ending the run on text and starting a second run with the harness's nudge text | **Probed:** the text cannot be set. The rejected alternative rebuilds part of the loop by hand. **Differs from the first version: the user decides.** |
| D-11 | Stepping and trace | `asyncio.run` around `agent.iter(...)`; each node writes a trace event of the first version's kind (`model_turn`, `tool_result`, `answer_rejected`, ...). Framework-made failures (unknown tool, arguments that are not JSON) are seen here and counted as failed tool calls. | `run_sync` and reading the messages afterwards | **Probed:** each model reply and each request to the model is visible while stepping, with usage so far; raising in the loop body stops the run. |
| D-12 | Temporary model errors (O-5) | `RetryingModel(WrapperModel)` in `models.py`: on `ModelHTTPError` with a status in `harness.model_retry.TEMPORARY_STATUSES` it waits by `limits.model_retry_waits` (respecting `retry_after` up to `RETRY_AFTER_CAP`), writes the `model_retry` notice and adds to `Waited`. The SDK's own retries are turned off on the clients we build (D-14). The same wrapper normalises each reply: a tool call whose arguments are valid JSON but not an object gets the marker of D-5 (A-1). Text that is not JSON is left to the framework (D-11). | The framework's tenacity transport; the SDK's built-in two retries | **Probed:** the scripted model can raise a 503, the wrapper catches it and reads `retry_after`; both SDK clients default to 2 retries. Retries made below the framework would not appear in the trace or the scorecard's `model_retries`. |
| D-13 | Nothing leaves the machine but model calls | `pydantic_agent/__init__.py` sets `PYDANTIC_AI_NO_VERSION_CHECK` and `pydantic_ai.BANNER_ENABLED = False` before any run. No instrumentation is configured. | Leaving the defaults | **Probed:** on a first run the framework prints a banner and writes `~/.cache/pydantic-ai/version-check.json`; from the next run it would contact `info.pydantic.dev` once a day. With the switch set, neither happens. |
| D-14 | Profiles to models | `openai_compatible`: `OpenAIChatModel(model, provider=OpenAIProvider(openai_client=AsyncOpenAI(base_url=profile.base_url or None, api_key=profile.api_key, max_retries=0)))`. `anthropic`: `AnthropicModel(model, provider=AnthropicProvider(anthropic_client=AsyncAnthropic(max_retries=0)))`, so `ANTHROPIC_API_KEY` or `ant auth login` work as in the first version (security F-4). Settings: `max_tokens`; for Anthropic also `anthropic_effort` and the framework's cache settings. | Model name strings such as `"openai:..."` | The key is passed explicitly, so no other provider's key can be sent (the rule in `harness/config.py:138`). **Probed:** both build with no request. |
| D-15 | What is not carried over | `recover_text_tool_calls` (tool calls a local model writes as text are not recovered; `recovered_tool_calls` is 0). Strict tool schemas and the `fallbacks` setting on Anthropic profiles: see Q-1. A turn that holds an accepted finishing call and a tool call with malformed JSON: the framework drops the answer and asks again, where the first version lets it stand (security F-2). Each is named in the README. | Rebuilding them on top of the framework | They belong to the hand-written adapters. A profile that sets `recover_text_tool_calls = true` or `fallbacks` still loads; the run writes one `setting_ignored` trace event naming the setting, which shows in `ask` and is silent in an eval (plan P-7, user 2026-12-16: "Approved"). **Differs from the first version: the user decides.** |
| D-16 | Failure reasons | See the table under Backend | Passing the framework's messages through | `compare` groups failures by reason text, so both versions must use the same words. |
| D-17 | Dependency | `pydantic-ai-slim[openai,anthropic]==2.81.0`, added to the README's install line (`README.md:13`). Adds `pydantic-ai-slim`, `pydantic-graph`, `genai-prices`, `griffelib`, `logfire-api`, `tiktoken`, `regex`, `requests`, `urllib3`, `certifi`, `charset-normalizer`; changes none of the 23 installed (dry run, 2026-12-16). The install step records the exact installed version of each of the 11 in the README beside the install line and runs `uv pip check --python .venv/bin/python` (security F-5). | The full `pydantic-ai`; an unpinned version | Smallest set that covers both providers. The repo has no requirements file; the README line is where dependencies are recorded today. |
| D-18 | Tests | `tests/test_pydantic_*.py` with `FunctionModel`; `models.ALLOW_MODEL_REQUESTS = False` for the whole suite; the scripted model is injected by replacing `pydantic_agent.app.open_model`; retry waits go through one replaceable name, as `harness.model_retry.wait` does. The parity test turns one list of scripted turns into a `ScriptedSession` and a `FunctionModel`. | A fake HTTP server | Mirrors how the first version's tests inject a session (`tests/test_trace.py:57`). |

**Open questions**

| # | Question | Owner | Blocks |
|---|---|---|---|
| Q-1 | **Not verified:** what the framework sends to a real provider for (a) a rejected finish or failed tool (the source suggests an `{"error": ...}` wrapper where the provider has no error flag), (b) strict tool schemas on Anthropic, (c) the `fallbacks` setting, (d) a model refusal (`ContentFilterError`?), (e) any text the framework adds to the prompt or to user turns, so that what is sent can be compared with `system_prompt()` (R-004), (f) that no native tool or capability is sent beside the six tools (security review F-8; arbiter: edge). If (e) shows added text, that goes to the user. Settled offline in the build by capturing the request at the HTTP client with a mock transport; results go in the README and to the user. | builder, then user | The README task only |

## How It Works

`ask` builds what the first version builds (curated file, metrics, trace, connection, `Toolbox`), then a PydanticAI agent whose tools call the `Toolbox` and whose output validator calls the gate. The run is stepped; our code counts, traces and decides when to stop.

```mermaid
flowchart LR
    CLI[harness.__main__.main with a version] --> ASK[pydantic_agent.app.ask - new]
    ASK --> RUN[pydantic_agent.run - new]
    RUN --> PA[PydanticAI agent]
    PA --> M[RetryingModel - new] --> P[(model provider)]
    PA --> T[pydantic_agent.tools - new] --> TB[harness.tools.Toolbox]
    T --> G[harness.answer_gate - moved]
    RUN --> TR[harness.trace.Trace]
```

*Caption: new pieces are marked; everything else is existing harness code.*

```mermaid
sequenceDiagram
    participant Run as run.py
    participant Agent as PydanticAI
    participant Model
    participant Tools as tools.py
    Run->>Agent: iter(question, limits)
    loop each node
        Agent->>Model: request (retried by RetryingModel)
        Model-->>Agent: tool calls
        Agent->>Tools: data tool
        Tools-->>Agent: result, or ToolFailed, or RunStopped
        Agent->>Tools: validator(submit_answer)
        Tools-->>Agent: accepted, or ModelRetry("Answer rejected: ..."), or RunStopped
        Run->>Run: trace the node, count, stop if a limit is reached
    end
    Agent-->>Run: accepted answer
```

*Caption: the main path and the three ways back (failed tool, rejected finish, stop).*

## Changes by Layer

### Data model

No stored data changes shape except one key: scorecard `setup.agent` (text, `"harness"` or `"pydantic_agent"`, absent means `"harness"`).

`RunState` (in memory, one per run): `toolbox`, `limits`, `trace`, `profile: harness.config.ModelProfile` (for the wording and key removal of D-16; plan P-6, user 2026-12-16: "Approved"), `result: harness.loop.RunResult`, `finish_attempts: int = 0`, `nudges: int = 0`.

`RunResult` is filled as the first version fills it: `steps` = the requests the run asked for, counted in `RetryingModel` so that one ending in an error counts as in the first version (review finding 4, the user's decision of 2026-12-17), `usage` = `{"input_tokens", "output_tokens"}` from its run usage, `tool_calls` = every tool call the model made, finishing calls included (our count, since the framework counts only successful data tools), `recovered_tool_calls` = 0, `model_retries` and `retry_wait_seconds` from `Waited`.

### Backend

| File | Change |
|---|---|
| `harness/answer_gate.py` (new) | The gate's rules and their helper functions and constants, moved from `loop.py` unchanged in text and order. |
| `harness/loop.py` | `_submit` and `_decline` call the gate; the moved private functions are removed. |
| `harness/app.py` | `AgentVersion`, `HARNESS`. |
| `harness/evals.py` | `run_evals(..., version=HARNESS)`; `grade_one` and `_run_all` take the bound `ask`; `setup["agent"]`. |
| `harness/__main__.py` | `main(version=HARNESS)`; `_ask` and `_eval` take the version. |
| `harness/compare.py` | One notice in `_notices` for a differing `agent`. |
| `pydantic_agent/app.py` (new) | `ask(config, question, echo, trace_label, as_of)` with the first version's signature and return; stamps the answer with `harness.app.stamped` and `stamped_decline`. `PYDANTIC_AGENT = AgentVersion("pydantic_agent", ask)`. |
| `pydantic_agent/tools.py` (new) | `RunState`; `build_agent(system_prompt)`; the data tool function; the output validator. |
| `pydantic_agent/run.py` (new) | `run_agent(agent, model, state, question) -> RunResult`: steps the nodes, writes trace events, counts nudges and framework-made tool failures, maps endings. |
| `pydantic_agent/models.py` (new) | `open_model(profile, limits, trace, waited)`; `RetryingModel`. |
| `README.md` | Install line; a section on the second version and the differences (R-015). |

**Failure reasons (D-16)**

| Ending | Reason text |
|---|---|
| `max_tool_errors` reached | `"{n} failed tool calls; stopping."` (as `harness/loop.py:158`) |
| `max_submit_attempts` reached | `"Answer rejected {n} times. Last reason: {problem}"` (as `:211`) |
| Third reply with no tool call | `"The model kept stopping without submitting an answer."` (as `:116`) |
| `UsageLimitExceeded` | `"Step budget of {max_steps} used up without an accepted answer."` (as `:99`) |
| Model status error, after retries or not temporary | `"Model server error {status}: {detail}"` for `openai_compatible`, `"Anthropic API error {status}: {detail}"` for `anthropic`, plus `" (after {n} retries)"` as `harness/model_retry.py:36-37`; `detail` through `harness.models.safe_error_text` with the profile's key |
| Connection error | `"Can't reach {address}. Is the local server running?"` (address through `without_credentials`) or `"Can't reach the Anthropic API: {detail}"` |
| Anthropic authentication error | `"No Anthropic credentials. Run `ant auth login` or set ANTHROPIC_API_KEY."` |
| `ContentFilterError` | `"The model declined the request."` (as `:88`) |
| Any other `UnexpectedModelBehavior`, and any other `ModelAPIError` (for example a request deadline; row widened at T-004, see `progress.yaml`) | `"PydanticAI stopped the run: "` plus the cleaned error text |

Every text taken from a framework or SDK error, whatever attribute it came from, goes through `harness.models.safe_error_text(text, profile.api_key)` and then `harness.compare_read.clean(text, 300)` before it reaches a reason, a trace, a scorecard or the terminal. `str(error)`, `repr(error)`, `.headers` and `__cause__` are never used: `str()` appends the response body, and for `ModelHTTPError` even `.message` carries it (probed). Model-written values in a trace echo line go through `clean(value, 80)` (security F-1, F-6).

### Frontend

None.

## Architecture Changes

`docs/architecture.md` gains rows for `harness/answer_gate.py` and `pydantic_agent/` (may depend on: harness app, tools, answer_gate, loop for `RunResult` and `system_prompt`, trace, config, lake, metrics, model_retry constants). The rule is one-way: nothing in `harness/` imports `pydantic_agent`.

ADR to add after approval: **0004 A second agent version shares the gate, tools and evals** (D-2, D-3, D-4). Neither file is named in a contract goal; the arbiter rated touching them edge, so they are part of what the user approves here.

## Security, Reliability, Performance

- **SC-001 dependencies:** pinned version, 11 packages named in D-17, installed from PyPI only, as one build step.
- **SC-002 secrets:** the key is passed explicitly (D-14); every error text goes through `safe_error_text` and `clean` before a trace, scorecard or terminal (D-16); a test puts a made-up key in a provider error body and looks for it in all three.
- **Security review (2026-12-16, verdict Approve):** findings F-1 to F-6 are folded into D-5, D-7, D-14, D-15, D-16 and D-17; its tests TC-SEC-01 to TC-SEC-07 go into the test plan. Approved by the user on 2026-12-16 ("Approved").
- **SC-003 network:** banner and version check off (D-13); no instrumentation; a test asserts both switches after import.
- **SC-004 excessive agency:** every data tool goes through `Toolbox` (D-5); the package opens no DuckDB connection of its own except through `harness.sql_runner.connect`.
- **Reliability:** every framework exception is mapped to a failed run with a reason (D-16); none is swallowed. The connection is closed in a `finally`, as in `harness/app.py`.
- **Performance:** not a concern at this size; the framework adds no model call.

## Testing Approach

Offline, with the scripted model (D-18). Groups: tools seen by the model equal `TOOL_SPECS`; each limit; the gate through the validator; retries; endings and reasons; trace events; `ask` and `eval` from the command line; the scorecard mark and the `compare` notice; parity for the five outcomes (R-013); key never in output. The existing 991 tests are not edited.

## Rollout

Nothing to roll out. `python -m harness` behaves as before. Turning the second version off means not running it; removing it means deleting `pydantic_agent/` and its tests.

## Source Control

| Field | Value |
|---|---|
| **Branch** | `feature/pydantic-agent` |
| **Base** | `main` |
| **Pre-Implement Action** | branch and worktree created from `main` at `92522b2` |
| **Created At** | 2026-12-16 |

| Repository | Why |
|---|---|
| `data-agent-harness` | the new package, the five harness edits, tests, README |

## Stacks in Scope

| Stack | Role | Language / framework | Why |
|---|---|---|---|
| backend | the agent and its command line | Python 3.12, PydanticAI 2.81.0 | every change lands in `pydantic_agent/`, `harness/` or `tests/` |

No frontend stack is configured.
