# pydantic-agent - Task Breakdown

> Status: drafted 2026-12-16, waiting for the arbiter's verdicts on P-1 to P-13 and the user's approval. Built test-first, one task at a time, each in a fresh session, on branch `feature/pydantic-agent`, with one commit per task under SA-1 and a checkpoint report after each. No design decision is taken here: every choice comes from `technical-design.md` (D-1 to D-18, Q-1) and the security review (F-1 to F-10). Test IDs are in `test-plan.md`; flows in `user-flows.md`. Plan decisions are at the end.

## TL;DR

- Five tasks, built in order T-001 → T-002 → T-003 → T-004 → T-005. One more than the orchestrator suggested: its "the agent itself" task is split into "answers and declines" (T-003) and "stops by the harness's rules" (T-004). Why: the budget is 200,000 tokens and 2 attempts per task, and the unsplit task held eight design decisions, three new modules and 28 test cases (P-1).
- T-001 goes first and installs nothing. It is a refactor of `harness/` guarded by the 991 existing tests, with no existing test file edited.
- T-002 is the only task that installs anything, and it does so in one recorded command. It then repeats every "probed" framework fact as a test, before any agent code is written.
- Most risk: T-001 (moving the gate without changing a character of its text), T-002 (a probe may show a design fact is wrong: the build then stops) and T-004 (the failure reasons must match the first version's words).
- The whole suite runs after every task. Each task's count is 991 plus the new tests so far. No narrowing.

## Summary

| Metric | Value |
|--------|-------|
| **Total tasks** | 5 |
| **Complexity** | S: 0, M: 5 |
| **Starting frontier** | T-001 |
| **Waves** | 5 (one task each; built one after the other) |
| **Test cases** | 74 (T-001: 11, T-002: 18, T-003: 15, T-004: 13, T-005: 17) |

## Dependency Graph

```mermaid
graph LR
    T001[T-001 harness seams] --> T003[T-003 the agent answers and declines]
    T002[T-002 install, framework facts, models] --> T003
    T003 --> T004[T-004 the agent stops by the harness's rules]
    T004 --> T005[T-005 command line, evals, parity, README]
    T001 --> T005
```

*Caption: T-001 and T-002 do not block each other, but they are built in that order so the refactor is proven before a dependency arrives.*

## Task List

| ID | Title | Blocked by | Wave | Size | Status |
|----|-------|-----------|------|------|--------|
| T-001 | Both versions can share the gate, the eval run and the command line | None | 1 | M | done |
| T-002 | PydanticAI is installed, its facts are proven, and each profile opens a model | None (built after T-001) | 2 | M | done |
| T-003 | The second version answers and declines by the harness's gate | T-001, T-002 | 3 | M | done |
| T-004 | The second version stops and fails by the harness's rules | T-003 | 4 | M | done |
| T-005 | `python -m pydantic_agent` runs `ask` and `eval`; parity is proven; the README compares the two | T-001, T-004 | 5 | M | done |

## Files touched by more than one task

| File | Tasks | How they stay apart |
|---|---|---|
| `README.md` | T-002 (the install line and the 11 versions), T-005 (the section on the second version) | Different parts of the file. T-005 must not edit the install line |
| `pydantic_agent/run.py` | T-003 (stepping, trace, accepted endings), T-004 (limits, nudges, failed endings, reason texts) | T-004 adds; it changes T-003's code only where a stop must be raised |
| `pydantic_agent/tools.py` | T-003 (run state, tools, validator), T-004 (raising `RunStopped` at a limit) | Same rule |
| `tests/pydantic_support.py` | T-002 creates it; T-003, T-004 and T-005 add helpers | Additions only. It is a new file, so I-1 does not apply to it, but no helper another task's test uses is changed |
| `pydantic_agent/app.py` | T-003 only | T-005 imports `PYDANTIC_AGENT`; it does not edit the file |
| `harness/*` (six files) | T-001 only | CK-3 after every later task shows no further change |

Every other file belongs to one task.

---

## Task Details

### T-001: Both versions can share the gate, the eval run and the command line

| Field | Value |
|:------|:------|
| **Blocked by** | None |
| **Status** | done |
| **Size** | M |
| **Test cases (written first)** | TC-001, TC-002, TC-003, TC-004, TC-005, TC-006, TC-007, TC-008, TC-009, TC-010, TC-011 |
| **Requirements** | The harness side of R-001, R-005, R-006, R-011; N-2, N-5 |
| **Decisions** | D-2, D-3, D-4 |
| **Contract goal** | G-1, G-2 (their seams) |
| **Suite count** | 991 existing, all unedited and green, plus this task's new tests |

**Goal.** The answer gate can be imported. `run_evals` and `main` take the version to run. A scorecard says which version wrote it, and `compare` says so when two differ. `python -m harness` behaves exactly as before.

**Files.**

| File | Change |
|---|---|
| `harness/answer_gate.py` (new) | `form_problem(answer, queries)`, `evidence_problem(answer, results)`, `decline_problem(answer, queries)`, with the helper functions and the constants `FIGURES_NAMED`, `FIGURE_CHARACTERS`, moved from `loop.py` with their text and order unchanged |
| `harness/loop.py` | `_submit` and `_decline` call the gate. Keeps `AgentRun._cited_results` (called once per well-formed submit, between `form_problem` and `evidence_problem`), `NUDGE`, `SYSTEM_PROMPT`, `ALREADY_ACCEPTED`, the module docstring, the counters, the trace events and the "Answer rejected:" wrapping |
| `harness/app.py` | `AgentVersion(name, ask)` and `HARNESS` |
| `harness/evals.py` | `run_evals(..., *, version=HARNESS)` with its `limit:` comment updated; `grade_one` and `_run_all` take the bound `ask`; `setup["agent"] = version.name` set in `run_evals`, not in `setup_record` |
| `harness/__main__.py` | `main(version=HARNESS)`; `_ask` and `_eval` take the version; the parser's program name and every `error:` prefix use `version.name` |
| `harness/compare.py` | One more `_differing` line in `_notices` for `agent`, with `"harness"` as the default for a scorecard without the key |
| `tests/test_answer_gate.py` (new) | TC-001 to TC-005 |
| `tests/test_agent_version.py` (new) | TC-006 to TC-011 |

**Acceptance criteria.**
- [x] TC-001 to TC-011 were written first, seen failing, and pass.
- [x] The 991 existing tests pass. `git diff --name-only main -- tests/` lists no existing file (CK-2).
- [x] The three tests the design names still pass as they are: `tests/test_loop.py:236-243` (one `_cited_results` call per submit), `tests/test_loop.py:247` (the docstring), `tests/test_cannot_answer.py:312` (`loop.NUDGE`).
- [x] Every message the gate returns is character for character today's (I-4). The moved code is moved, not copied: `loop.py` no longer defines it (TC-004).
- [x] `git diff --name-only main -- harness/` lists exactly the six files above (CK-3, N-5, I-6).
- [x] `setup_record` is unchanged (`tests/test_scorecard.py:196` pins it). `schema_version` stays 1. Scorecard file names are unchanged.
- [x] `python -m harness --help` still starts `usage: harness`; every existing `harness: error:` line is unchanged.
- [x] Nothing in `harness/` imports `pydantic_agent` or `pydantic_ai` (TC-011).
- [x] Code limits hold (CK-5). `run_evals` has six parameters and a `limit:` comment saying why.

**Must not.** Install anything. Import `pydantic_ai`. Edit any existing test file. Touch any `harness/` file outside the six. Change the prompt, a tool description, a gate message or `setup_record`. Create `pydantic_agent/`.

**Verified by.**
```
.venv/bin/python -m pytest -q
git diff --name-only main -- harness/ tests/
.venv/bin/python -m harness --help
```

**Files changed:** `harness/answer_gate.py` (new), `harness/loop.py`, `harness/app.py`, `harness/evals.py`, `harness/__main__.py`, `harness/compare.py`, `tests/test_answer_gate.py` (new), `tests/test_agent_version.py` (new). Whole suite on 2026-12-16: 1026 passed (991 existing, unedited, plus 35 new). Arbiter (Sonnet): inside. Not run: BoB's guard script, which was not found on this machine. `_print_comparison` and `_init_lake` gained a `name` parameter so every `error:` line carries the version's name.

---

### T-002: PydanticAI is installed, its facts are proven, and each profile opens a model

| Field | Value |
|:------|:------|
| **Blocked by** | None (built after T-001 so the refactor lands on a clean environment) |
| **Status** | done |
| **Size** | M |
| **Test cases (written first)** | TC-020, TC-022, TC-023, TC-024, TC-025, TC-026, TC-027, TC-028, TC-029, TC-030, TC-031, TC-034, TC-035, TC-036, TC-037, TC-038, TC-SEC-04, TC-SEC-06 |
| **Requirements** | R-008, R-009 (at the model), R-014; N-1, N-4, N-6 |
| **Decisions** | D-12, D-13, D-14, D-17, D-18; the probed facts of D-5 to D-11 and D-15; security F-4, F-5, F-7 |
| **Contract goal** | G-1 |
| **Suite count** | 991 existing plus T-001's and this task's new tests |

**Goal.** The framework is in the project environment at the approved versions. Every fact the design marks "probed" is a passing test. `open_model` turns each profile in `harness.toml` into a PydanticAI model that we built ourselves, with retries done by our wrapper.

**Step order (the install is step 2, once).**
1. Write the tests. Run them: they fail because `pydantic_ai` cannot be imported. Record `uv pip list --python .venv/bin/python`.
2. Install, as one recorded command: `uv pip install --python .venv/bin/python "pydantic-ai-slim[openai,anthropic]==2.81.0"`. It needs network to `pypi.org` and `files.pythonhosted.org` only. Then `uv pip check --python .venv/bin/python` and a second `uv pip list` (CK-4).
3. Write the install line and the 11 exact versions into the README. Run the probes (TC-022 to TC-031): they need no code of ours.
4. Write `pydantic_agent/__init__.py` and `pydantic_agent/models.py` until the rest passes.

**Files.**

| File | Change |
|---|---|
| `README.md` | The install line (`README.md:13`) gains `"pydantic-ai-slim[openai,anthropic]==2.81.0"`; one line beside it lists the 11 packages as `name==version` |
| `pydantic_agent/__init__.py` (new) | Sets `PYDANTIC_AI_NO_VERSION_CHECK` and `pydantic_ai.BANNER_ENABLED = False` before anything that could run an agent is imported (D-13) |
| `pydantic_agent/models.py` (new) | `open_model(profile, limits, trace, waited)`; `RetryingModel(WrapperModel)`, which also replaces tool-call arguments that are valid JSON but not an object with the marker of design D-5 (amendment A-1). SDK clients are built here with `max_retries=0`, through the module-level names `AsyncOpenAI` and `AsyncAnthropic` (P-9). Waits go through `harness.model_retry.wait` (P-4) |
| `tests/pydantic_support.py` (new) | Sets `pydantic_ai.models.ALLOW_MODEL_REQUESTS = False`; `scripted_model(turns)`; helpers to make a turn of tool calls, a text turn, and a turn that raises (P-3) |
| `tests/test_pydantic_framework_facts.py` (new) | TC-022 to TC-031, TC-038 |
| `tests/test_pydantic_models.py` (new) | TC-020, TC-034 to TC-037, TC-SEC-04, TC-SEC-06 |

**Acceptance criteria.**
- [x] The install ran once, after the tests were written, with the exact command above. `uv pip list` before and after shows the 11 packages of D-17 added and none of the 23 others changed. `uv pip check` passes (CK-4, N-6, I-5).
- [x] The README lists all 11 at their installed versions, and TC-020 compares them with what is installed (F-5).
- [x] Each probe passes without any change to its assertion. If one fails after the install, the build stops and reports which design fact is wrong (P-5). *Attempt 1 stopped here on 2026-12-16: TC-027 and TC-031 stated two facts inexactly. The user approved the corrected wording in `test-plan.md` and design D-5 and D-10 ("Yes"); attempt 2 brings those two tests in line with the corrected rows and changes no other probe.*
- [x] TC-031 (amendment A-1): without the wrapper, the JSON texts `[]`, `"x"`, `1`, `null` make the framework raise out of the run for a data tool, and for a finishing tool make it send its own validation message without calling our validator (the fact, as corrected); through `RetryingModel` the same reply reaches a tool function as the marker object and raises nothing. Text that is not JSON is passed through unchanged. T-003 builds its guard on the marker.
- [x] `RetryingModel` retries only the statuses in `harness.model_retry.TEMPORARY_STATUSES`, waits by `limits.model_retry_waits`, respects `retry_after` up to `RETRY_AFTER_CAP`, writes the `model_retry` notice and adds to `Waited`, as `harness/model_retry.py` does (TC-034, TC-035).
- [x] No retry notice, trace line or printed line holds the key or a control character: every text from an error goes through `safe_error_text(text, profile.api_key)` and then `clean(...)`; `str(error)`, `repr(error)`, `.body`, `.headers` and `__cause__` are not used (TC-036, F-1).
- [x] `open_model` builds `AsyncOpenAI(base_url=profile.base_url or None, api_key=profile.api_key, max_retries=0)` and `AsyncAnthropic(max_retries=0)`; it never passes a model name string to the framework; it refuses an empty key for `openai_compatible` with `ConfigError` (TC-037, TC-SEC-04, P-11).
- [x] After `import pydantic_agent` the banner and the version check are off, and a scripted run writes nothing under the cache folder (TC-SEC-06).
- [x] No test makes a request: `ALLOW_MODEL_REQUESTS` is False for the suite (TC-038). No test reads a key from the environment.
- [x] Whole suite green offline. Code limits hold. `git diff --name-only main -- harness/` is unchanged from T-001.

**Files changed (2026-12-16, attempt 2; suite 1095 passed = 1026 + 69 new).** `README.md`, `pydantic_agent/__init__.py`, `pydantic_agent/models.py`, `tests/pydantic_support.py`, `tests/test_pydantic_framework_facts.py`, `tests/test_pydantic_models.py`. Notes: `RetryingModel(wrapped, api_key, limits, trace, waited)` keeps five parameters with a `limit:` comment; in TC-031 a Python list sent to a finishing tool gets the framework's wording "Input should be a valid dictionary" where JSON text gets "Input should be an object"; the Anthropic settings include `anthropic_cache_instructions` and `anthropic_cache_tool_definitions`.

**Must not.** Run any install command but the one above, or run it twice. Install with `pip`. Call a model. Read or print an environment variable whose name contains KEY, TOKEN or SECRET (tests may set or delete one with `monkeypatch`). Write `tools.py`, `run.py`, `app.py` or `__main__.py`. Edit `tests/conftest.py` or any `harness/` file. Call `instrument_all`, `prices.update_in_background` or `logfire.configure`. Change a probe's assertion to make it pass.

**Verified by.**
```
uv pip check --python .venv/bin/python
.venv/bin/python -m pytest -q
.venv/bin/python -c "import pydantic_agent, pydantic_ai; print(pydantic_ai.BANNER_ENABLED)"   # False
git diff --name-only main -- harness/ tests/
```

**Files changed:** *(filled in by the build)*

---

### T-003: The second version answers and declines by the harness's gate

| Field | Value |
|:------|:------|
| **Blocked by** | T-001 (the gate module, `AgentVersion`), T-002 (the package, the scripted model, `open_model`) |
| **Status** | done (2026-12-16; suite 1163 passed: 1095 + 68 new) |
| **Size** | M |
| **Test cases (written first)** | TC-040, TC-041, TC-042, TC-043, TC-044, TC-045, TC-046, TC-047, TC-048, TC-049, TC-050, TC-051, TC-SEC-02b, TC-SEC-03a, TC-SEC-07 |
| **Requirements** | R-002, R-003, R-004, R-005, R-006, R-010; N-3, N-4 |
| **Decisions** | D-5, D-6, D-7, D-11 (stepping and trace), D-15 (the ignored-setting line); security F-2, F-3 |
| **Contract goal** | G-1 |
| **Suite count** | 991 existing plus the new tests of T-001 to T-003 |

**Goal.** `pydantic_agent.app.ask(config, question, ...)` with a scripted model runs the six tools through `Toolbox`, sends the harness's prompt, accepts or sends back a finish by the harness's gate, writes the first version's trace events, and returns a `RunResult` filled as the first version fills it. This is the tracer bullet: one question, end to end, through every new module.

**Files.**

| File | Change |
|---|---|
| `pydantic_agent/tools.py` (new) | `RunState`; `build_agent(system_prompt)`; the one data tool function (async, sequential, through `Toolbox.call`); the output validator that calls `harness.answer_gate` |
| `pydantic_agent/run.py` (new) | `run_agent(agent, model, state, question) -> RunResult`: steps the nodes inside `asyncio.run`, writes trace events, counts tool calls and failures, sets status and answer from the framework's final result only |
| `pydantic_agent/app.py` (new) | `ask(config, question, echo, trace_label, as_of)` with the first version's signature and return; uses `harness.app.stamped` and `stamped_decline`; closes the connection in a `finally`; `PYDANTIC_AGENT = AgentVersion("pydantic_agent", ask)` |
| `tests/pydantic_support.py` | Adds `scripted_ask(...)`: replaces `pydantic_agent.app.open_model` and calls `ask` on a `tmp_path` project |
| `tests/test_pydantic_tools.py` (new) | TC-040, TC-041, TC-043, TC-051, TC-SEC-03a, TC-SEC-07 |
| `tests/test_pydantic_ask.py` (new) | TC-042, TC-044 to TC-050, TC-SEC-02b |

**Acceptance criteria.**
- [x] The model is offered exactly six tools whose names, descriptions and schemas equal `TOOL_SPECS` (TC-040). The system text equals `harness.loop.system_prompt(metrics, as_of)` (TC-042).
- [x] Every data tool call goes through `Toolbox.call`. No module in `pydantic_agent/` imports `duckdb`; the only connection comes from `harness.sql_runner.connect` (TC-043, TC-SEC-07, I-7).
- [x] A failed data call raises `ToolFailed(outcome.content)`: the harness's text, unchanged, and it counts as one failed tool call (D-6).
- [x] Arguments that arrive as the marker object (design D-5, A-1) give `ToolFailed("Arguments must be a JSON object.")`; any exception from `Toolbox.call` gives `ToolFailed(f"{name} failed: {type name}: {clean(text, 80)}")`; the validator checks for an object before the gate reads anything. Each counts once and raises nothing (TC-SEC-03a, F-3).
- [x] The validator calls `form_problem`, then `evidence_problem` (or `decline_problem`), and sends back `"Answer rejected: " + problem`. An unbacked headline is never accepted (TC-045, N-3).
- [x] A gate-accepted answer is pending in `RunState`. `run.py` sets `status` and `answer` only from the framework's final result. The validator never sets `RunResult.status`. A dropped answer is traced as `answer_superseded` and not counted (TC-SEC-02b, F-2).
- [x] After an accepted `cannot_answer`, a data tool in the same turn returns `harness.loop.ALREADY_ACCEPTED` without calling `Toolbox` and without counting (TC-051).
- [x] The trace holds the first version's event kinds and fields, in order. Nothing writes `repr(node)`, the message list or a `ModelResponse` to it. Model-written values in an echo summary go through `clean(value, 80)` (TC-047, F-6).
- [x] `RunResult` counts as the Data model section says: `tool_calls` includes finishing and failed calls; `recovered_tool_calls` is 0 (TC-048).
- [x] A profile that sets `recover_text_tool_calls = true` or `fallbacks` still runs; `ask` writes one `setting_ignored` trace event whose summary is echoed (TC-050, P-7).
- [x] The agent is built with `end_strategy` left at `'graceful'`, data tools `async` and `sequential=True`, tool functions returning plain `str`, and no `parallel_execution_mode`, `capabilities`, `toolsets`, MCP or `instrument` (TC-041).
- [x] N-3 and N-4 still hold. Whole suite green offline. Code limits hold; each new file under 300 lines. `harness/` unchanged since T-001.

**Must not.** Enforce a limit or map a failure reason beyond what these tests need (that is T-004): a run that would hit a limit may simply continue to the framework's own end in this task. Write `pydantic_agent/__main__.py` (T-005). Edit `models.py` except to fix a defect a test here exposes, which is reported. Copy any gate or tool code out of `harness/`. Edit any `harness/` file or existing test.

**Verified by.**
```
.venv/bin/python -m pytest -q
git diff --name-only main -- harness/ tests/
wc -l pydantic_agent/*.py
```

**Files changed:** `pydantic_agent/tools.py` (new, 136 lines), `pydantic_agent/run.py` (new, 105), `pydantic_agent/app.py` (new, 64), `tests/test_pydantic_tools.py` (new, 225), `tests/test_pydantic_ask.py` (new, 296), `tests/pydantic_support.py` (+25: `retried`, `scripted_ask`). Build notes: (1) TC-SEC-03a follows design D-5 (A-1) over the test-plan row: a finishing tool with non-object arguments is one rejected finish, not a failed tool call. (2) `RunState` also holds `pending` (D-7) and `handled_calls` (D-11). (3) The framework budgets of D-8 are passed to `agent.iter(retries=...)` in `run.py`. (4) Nudge counting, stops, failed endings and reason texts are left to T-004; until then a framework error leaves `ask` unmapped.

---

### T-004: The second version stops and fails by the harness's rules

| Field | Value |
|:------|:------|
| **Blocked by** | T-003 |
| **Status** | pending |
| **Size** | M |
| **Test cases (written first)** | TC-060, TC-061, TC-062, TC-063, TC-064, TC-065, TC-066, TC-067, TC-068, TC-069, TC-SEC-01a, TC-SEC-02a, TC-SEC-05 |
| **Requirements** | R-007, R-009 (through `ask`); N-3, N-4 |
| **Decisions** | D-8, D-9, D-10, D-11 (framework-made failures), D-16; security F-1, F-2 (a), F-6 |
| **Contract goal** | G-1 |
| **Suite count** | 991 existing plus the new tests of T-001 to T-004 |

**Goal.** A run of the second version ends as failed, with the first version's reason text, at each of the harness's limits and for every model or framework error. No framework exception leaves `ask`. No key or control character reaches a reason, a trace or the terminal.

**Files.**

| File | Change |
|---|---|
| `pydantic_agent/run.py` | The nudge count (`RunStopped(reason)` itself is defined in `tools.py`: `run.py` imports `tools.py`, so the reverse would be a circular import); framework-made tool failures counted; `UsageLimits(request_limit=max_steps)` and the framework budgets set to `max_steps`; one mapping from each framework error to a D-16 reason |
| `pydantic_agent/tools.py` | The data tool and the validator raise `RunStopped` when `max_tool_errors` or `max_submit_attempts` is reached; `RunState` gains the model profile so `run.py` can build the provider's wording and remove the key (P-6) |
| `tests/pydantic_support.py` | Adds turns that raise the framework's error types, and a `RetryingModel`-wrapped scripted model |
| `tests/test_pydantic_limits.py` (new) | TC-060 to TC-065, TC-SEC-02a |
| `tests/test_pydantic_failures.py` (new) | TC-066 to TC-069, TC-SEC-01a, TC-SEC-05 |

**Acceptance criteria.**
- [x] Each limit stops the run with the first version's words and no further model request: `"{n} failed tool calls; stopping."`, `"Answer rejected {n} times. Last reason: {problem}"`, `"The model kept stopping without submitting an answer."`, `"Step budget of {max_steps} used up without an accepted answer."` (TC-060 to TC-064).
- [x] Failed tool calls are counted across all tools, including an unknown tool name and arguments that are not JSON, which the framework handles itself (TC-061).
- [x] The three counters are independent and no framework budget ends a run first (TC-065).
- [x] Two replies with no tool call are tolerated, each traced as `nudge`; the third fails the run (TC-063, D-10).
- [x] Every row of the D-16 table gives its exact text, for both providers where the text differs, with `" (after {n} retries)"` when retries were used up (TC-066 to TC-068).
- [x] Every text taken from a framework or SDK error goes through `safe_error_text(text, profile.api_key)` and then `clean(text, 300)`. `str(error)`, `repr(error)`, `.body`, `.headers` and `__cause__` are never used (TC-SEC-01a, TC-069, F-1).
- [x] An accepted `cannot_answer` followed in the same turn by a failing `run_sql`, one short of `max_tool_errors`, ends `cannot_answer` (TC-SEC-02a).
- [x] A model-written tool name with an escape sequence is printed cleaned and kept whole in the trace (TC-SEC-05, F-6).
- [x] No framework exception type leaves `ask`; a plain bug (`RuntimeError`) still raises (TC-068).
- [x] Every test of T-003 still passes unedited. Whole suite green offline. Code limits hold; `run.py` and `tools.py` each under 300 lines. `harness/` unchanged since T-001. *One exception, ruled inside by the arbiter: `test_tc045_the_frameworks_budgets_do_not_end_a_run_of_several_rejections` now sets its own `max_submit_attempts=9`; its assertion is unchanged, and the default limit of 3 is TC-065's.*

**Must not.** Use the framework's retry budgets as the limits. Set a custom nudge text or end the run on text (D-10's rejected alternative). Pass a framework message through as a reason. Swallow an exception without a reason. Edit `models.py`, `app.py`, any `harness/` file or any existing test. If `run.py` would pass 295 lines, stop and ask: no module is split without the user's word.

**Verified by.**
```
.venv/bin/python -m pytest -q
git diff --name-only main -- harness/ tests/
wc -l pydantic_agent/*.py
```

**Files changed (2026-12-16; suite 1200 passed = 1163 + 37 new).** `pydantic_agent/run.py` (105 to 184 lines), `pydantic_agent/tools.py` (136 to 158), `tests/pydantic_support.py` (additions), `tests/test_pydantic_limits.py` (new), `tests/test_pydantic_failures.py` (new), `tests/test_pydantic_ask.py` (one test's setup), and the records. The builder stopped with the suite at 1198 passed, 1 failed; the orchestrator finished it: the setup edit above, and the D-16 last row widened to any other `ModelAPIError` (user, 2026-12-16: "Approved") with one test seen failing first. `RunStopped` is defined in `tools.py`. Differences from the first version found here, for the README in T-005: (1) a tool failure that reaches the limit followed by a valid finishing call in the same turn ends `failed`, where the first version ends with the finishing call's status and a reason also set; (2) the detail after `Model server error N:` and `Anthropic API error N:` is the framework's message (`status_code: N, model_name: ..., body: ...`), not the provider's own, so `compare` groups the same provider error differently for the two versions.

---

### T-005: `python -m pydantic_agent` runs `ask` and `eval`; parity is proven; the README compares the two

| Field | Value |
|:------|:------|
| **Blocked by** | T-001 (`main(version)`, `run_evals(version=)`, the compare notice), T-004 (a complete agent) |
| **Status** | done (2026-12-16) |
| **Size** | M |
| **Test cases (written first)** | E2E-001, E2E-002, E2E-003, E2E-004, E2E-005, E2E-006, E2E-007, E2E-008, TC-080, TC-081, TC-082, TC-083, TC-084, TC-085, TC-089, TC-SEC-01b, TC-SEC-03b |
| **Requirements** | R-001, R-008, R-011, R-012, R-013, R-015; R-004 on the wire (Q-1) |
| **Decisions** | D-1, D-3 and D-4 (the second version's side), D-10 and D-15 (named in the README), D-18 (the parity translation); Q-1 (a) to (f); security F-8 |
| **Contract goal** | G-2, G-3, G-4 |
| **Suite count** | 991 existing plus all 74 cases' tests |

**Goal.** The user can run `python -m pydantic_agent ask` and `eval`. A scorecard from each version compares. The same scripted replies give the same outcome in both versions for all five outcomes. What the framework really sends is captured offline. The README says how to run the second version and how the two differ.

**Files.**

| File | Change |
|---|---|
| `pydantic_agent/__main__.py` (new) | `sys.exit(main(PYDANTIC_AGENT))` under the main guard, and nothing else |
| `README.md` | A section on the second version: how to run it; lines of code for the loop, the sessions and the retries in each version; what the framework handles; what it hides; the differences (D-10 nudge text; D-15 text tool calls not recovered, strict schemas, `fallbacks`; F-2 retry-wins); the Q-1 results |
| `docs/architecture.md` | Rows for `harness/answer_gate.py` and `pydantic_agent/`; the one-way rule |
| `tests/pydantic_support.py` | Adds `as_session(turns)` and `as_function_model(turns)` for the parity test; `run_command(monkeypatch, *arguments)` built on `runpy.run_module` |
| `tests/test_pydantic_cli.py` (new) | E2E-001 to E2E-008, TC-080, TC-089, TC-SEC-01b, TC-SEC-03b |
| `tests/test_pydantic_parity.py` (new) | TC-081, TC-082 |
| `tests/test_pydantic_requests.py` (new) | TC-083, TC-084 |
| `tests/test_pydantic_readme.py` (new) | TC-085 |

**Acceptance criteria.**
- [x] `ask` prints the answer, the as-of date and the trace path with the first version's exit codes (E2E-001 to E2E-003). An unset key variable is one `pydantic_agent: error:` line, exit 2, with no model built (E2E-007).
- [x] `eval` writes a scorecard in the first version's format with `setup.agent == "pydantic_agent"`; `harness compare` accepts one scorecard from each version and prints the agent notice (E2E-004, E2E-006).
- [x] With the model unreachable, `eval --repeat 2` writes a complete scorecard of 16 failed rows and exits 1 (E2E-005, R-012).
- [x] TC-081 passes for `correct`, `wrong_number`, `declined_rightly`, `declined_wrongly` and `failed` (R-013, G-3). If a pair differs, the build stops and reports; the fix, if any, is in the module that owns the behaviour and is named in the checkpoint.
- [x] TC-083: the system text and the first user message sent to both provider kinds equal `system_prompt()` and the question, and exactly six tools are sent. **If the framework adds text, the build stops and the result goes to the user** (Q-1 (e), design).
- [x] TC-084 pins what was observed for Q-1 (a) to (d), and the README states the same.
- [x] The README section names all four things R-015 asks for and every difference (TC-085). Its line counts are taken with `wc -l` on this commit (P-10). The install line from T-002 is untouched.
- [x] `docs/architecture.md` has the two rows. Nothing in `harness/` imports `pydantic_agent` (TC-011 still green).
- [x] No scorecard row, summary key or printed line holds the key or an ESC byte (TC-SEC-01b). A run that meets non-object arguments still leaves a complete scorecard (TC-SEC-03b).
- [x] `pydantic_agent/` holds exactly the six modules of D-1, each under 300 lines (TC-089).
- [x] N-1 to N-6 hold: whole suite green with no key set and no network; no existing test edited; `harness/` diff is the six files of T-001.

**Must not.** Call a real model or open a real connection: requests are allowed only inside TC-083 and TC-084, against the mock transport. Open `evals/results/` or `runs/` in the repo (tests write to `tmp_path`). Edit `evals/golden.toml`, the prompt, any `harness/` file, any existing test, or the README's install line. Add a second eval run or command line to `pydantic_agent/` (D-3's rejected alternative). Add `pydantic-evals` or any other package.

**Verified by.**
```
.venv/bin/python -m pytest -q
.venv/bin/python -m pydantic_agent --help                      # exit 0, "usage: pydantic_agent"
git diff --name-only main -- harness/ tests/
wc -l harness/loop.py harness/model_retry.py harness/models/*.py pydantic_agent/*.py
```
Then, in the verify phase (CK-7): `.venv/bin/python -m pydantic_agent --model local eval --repeat 2` with no model server running writes a complete scorecard of 16 failed rows and exits 1.

**Files changed (2026-12-16; suite 1259 passed = 1200 + 59 new).** `pydantic_agent/__main__.py` (new, 9 lines), `README.md` (the section on the second version), `docs/architecture.md` (two rows and the one-way rule), `tests/pydantic_support.py` (additions: `as_session`, `as_function_model`, `model_by_question`, `run_command`), `tests/test_pydantic_cli.py`, `tests/test_pydantic_parity.py`, `tests/test_pydantic_requests.py`, `tests/test_pydantic_readme.py` (all new), and the records. No file under `harness/` and no other `pydantic_agent/` module changed. Seen failing first: the eight E2E cases and TC-089 (no entry point). Passed on their first run (P-12): TC-080, TC-081, TC-082, TC-SEC-01b, TC-SEC-03b. TC-083 and TC-084 pin what an exploratory capture showed; TC-085 was written after the README text. Q-1, captured with `httpx2.MockTransport` on the real SDK clients (P-9, no fallback needed): (e) no text is added to the system prompt or the question; (f) exactly six tools, no native tool; (a) Claude gets the harness's text with `is_error: true`, an OpenAI-compatible server gets `{"error":"<text>"}`; (b) no `strict` to Claude, `strict: true` on four tools to an OpenAI-compatible server; (c) `fallbacks` is not sent; (d) a refusal with no content ends the run as declined, a refusal with text is nudged. Found beyond Q-1, for the user: every request forces a tool call (`tool_choice` `"required"` or `{"type": "any"}`); an OpenAI-compatible server gets the nudge as a `system` message, not in `<system>` tags; `max_completion_tokens` replaces `max_tokens`. The task's stop rule ("if the framework adds text") was not triggered, since no text is added to the prompt or the question; the build went on and reports these.

---

## Where each case and requirement lands

| Task | Cases | Count |
|---|---|---|
| T-001 | TC-001 to TC-011 | 11 |
| T-002 | TC-020, TC-022 to TC-031, TC-034 to TC-038, TC-SEC-04, TC-SEC-06 | 18 |
| T-003 | TC-040 to TC-051, TC-SEC-02b, TC-SEC-03a, TC-SEC-07 | 15 |
| T-004 | TC-060 to TC-069, TC-SEC-01a, TC-SEC-02a, TC-SEC-05 | 13 |
| T-005 | E2E-001 to E2E-008, TC-080 to TC-085, TC-089, TC-SEC-01b, TC-SEC-03b | 17 |

All 74 cases belong to exactly one task. No golden cases are added: `evals/golden.toml` is unchanged and a hard stop.

| Item | Task |
|---|---|
| R-001 | T-005 (T-001 for the shared `main`) |
| R-002, R-003, R-004, R-005, R-006, R-010 | T-003 (R-004 on the wire: T-005) |
| R-007 | T-004 |
| R-008 | T-002 (the model), T-005 (the command line) |
| R-009 | T-002 (the wrapper), T-004 (through `ask`) |
| R-011, R-012, R-013, R-015 | T-005 (R-011's seams: T-001) |
| R-014 | Every task; TC-038 in T-002 |
| N-1, N-2, N-5 | Every task (CK-1, CK-2, CK-3) |
| N-3 | T-001, T-003, T-004, T-005 |
| N-4 | T-002, T-003, T-004, T-005 |
| N-6 | T-002 |
| D-1 | T-005 · D-2, D-3, D-4: T-001 · D-5, D-6, D-7: T-003 (facts: T-002) · D-8, D-9, D-10: T-004 (facts: T-002) · D-11: T-003, T-004 · D-12, D-13, D-14, D-17: T-002 · D-15: T-003, T-005 · D-16: T-004 · D-18: T-002, T-005 |
| F-1 | T-002, T-004, T-005 · F-2: T-003, T-004 · F-3: T-003, T-005 · F-4, F-5, F-7: T-002 · F-6: T-004 · F-8: T-005 · F-9: T-002 · F-10: none (ticket) |
| Q-1 | T-005 |

## Plan decisions

Each was taken without asking, as instructed, and waits for the arbiter and the user.

| # | Decision | Rejected alternative | Why |
|---|----------|----------------------|-----|
| P-1 | Five tasks. The suggested "agent itself" task is split into T-003 (answers and declines) and T-004 (stops and fails) | Four tasks | The unsplit task held D-5 to D-11 and D-16, three new modules and 28 cases. The budget is 200,000 tokens and 2 attempts per task. Five is the definition of done's upper bound |
| P-2 | `pydantic_agent/__main__.py` lands in T-005. The E2E cases run the real module in process with `runpy.run_module` | Writing it in T-003; calling `main(PYDANTIC_AGENT)` directly in tests; a subprocess | T-005 then has a true failing start (no entry point). `runpy` proves the package's own entry and still lets the scripted model be injected, which a subprocess cannot |
| P-3 | `ALLOW_MODEL_REQUESTS = False` is set in a new helper, `tests/pydantic_support.py`, that every second-version test imports | Editing `tests/conftest.py`; a new `conftest.py` at the repo root | Spec N-2's check is "existing files unchanged" under `tests/`. A root `conftest.py` is a new kind of file the design does not name |
| P-4 | `RetryingModel` waits by calling `harness.model_retry.wait` through the module | A second replaceable name in `pydantic_agent.models` | The existing autouse fixture already replaces that one name, so no test waits and `conftest.py` stays unedited. D-18 asks for "one replaceable name" |
| P-5 | The probes (TC-022 to TC-031) are tests of the framework. They fail first because the package is missing. After the install a failing probe stops the build | Loosening a probe; adapting our code silently | The design rests on these facts and the arbiter could not repeat them. A wrong fact is a design change, which is the user's |
| P-6 | `RunState` carries the model profile, one field more than the design lists | Mapping model errors inside `models.py`; a fifth parameter on `run_agent` | The D-16 texts need the provider, the key and the base URL, and neither `RunState` nor `run_agent(agent, model, state, question)` carries them. One mapping in one module matches the review's mitigation 1. **A gap in the design: the user decides** |
| P-7 | The "setting ignored" line (D-15) is a trace event `setting_ignored` with a summary, so it shows in `ask` and is silent in an eval | Printing it on every run | Three of the four profiles in `harness.toml` set one of these settings. An eval of 16 runs would print it 16 times between its rows |
| P-8 | TC-SEC-01, TC-SEC-02 and TC-SEC-03 are each split into an `a` and a `b` half in different tasks; the review's ids are kept | One case spanning two tasks | One case, one task. The halves are the `ask` half and the scorecard half (01, 03), and the two parts the review itself lists (02) |
| P-9 | For TC-083 and TC-084 the test replaces `pydantic_agent.models.AsyncOpenAI` and `AsyncAnthropic` with versions that add a mock HTTP transport, and allows requests only inside those tests with the framework's scoped override. If the SDK client cannot take a mock transport in this environment (the HTTP library installed is `httpx2` 2.18.0, not `httpx`), the fallback is to replace the SDK's async `create` methods, as existing tests do for the sync ones, and to say so in the README | A fifth parameter on `open_model` for an HTTP client | No product seam for tests only; `open_model` stays at four parameters |
| P-10 | The README's line counts are taken with `wc -l` at T-005 and checked at the checkpoint and in review. TC-085 pins the section's parts and the named differences, not the numbers | A test that recomputes the counts | It would fail on every later edit of either version |
| P-11 | `open_model` refuses an empty `openai_compatible` key by raising `harness.config.ConfigError` | A new exception type | `main` already prints `ConfigError` as one line with exit code 2 |
| P-12 | In T-005, TC-080, TC-081 and TC-082 may pass on their first real run, because T-001, T-003 and T-004 built the behaviour. The checkpoint says which passed at once. Their failing start is the missing entry point or helper | Forcing a red by breaking product code | These are proofs (R-013), not drivers of new code. A false red proves nothing |
| P-13 | Each finished task is committed under SA-1 after the arbiter's ruling and a green suite, then reported. These three plan files stay uncommitted until the user says so | Committing the plan with T-001 | SA-1 covers a finished task, not the plan records |

## For the user

Found while planning. Nothing here was changed in the spec or the design.

1. **The design does not say how `run.py` gets the profile** (`technical-design.md:105` lists `RunState`'s fields; `:121` gives `run_agent(agent, model, state, question)`; the reasons at `:129-137` need the provider, the key and the base URL). P-6 adds one field to `RunState`.
2. **The second version's command line also offers `init-data`, `init-lake` and `compare`**, because D-3 (`technical-design.md:38`) reuses the whole `main`. R-001 (`feature-spec.md:55`) names only `ask` and `eval`. Harmless: they do the same thing under either name. T-005's README says so.
3. **D-18 and Q-1 pull against each other** (`technical-design.md:53`, `:59`). With `ALLOW_MODEL_REQUESTS = False` for the whole suite, a real model class refuses to run, so the Q-1 capture needs the scoped override (P-9). D-18 also does not say where the suite-wide switch lives; `tests/conftest.py` cannot be edited under N-2 (`feature-spec.md:76`). See P-3.
4. **D-15's "one line"** (`technical-design.md:50`) would print on nearly every run, since `claude`, `sonnet` and `local` each set one of the two settings. See P-7.
5. **Two wordings of the same reply.** The security review's diff 3 has `"Arguments must be a JSON object: …"` and `text[:200]` (`security-review.md:93`, `:157`); the approved design has `"Arguments must be a JSON object."` and `clean(text, 80)` (`technical-design.md:40`). The plan follows the design.
6. **How arguments that are not an object reach our code** (`security-review.md:193`). Settled before the build: the orchestrator ran it offline on 2026-12-16 and neither the tool function nor an argument validator sees them; the framework raises out of the run. Amendment A-1 (user: "Approved") moves the guard to `RetryingModel` in T-002; see design D-5 and D-12.
7. **D-12 does not say the `model_retry` notice's `reason` is cleaned** (`technical-design.md:47`); the first version relies on its adapter having cleaned it. The plan applies D-16's rule to it (TC-036).
