# Security review: pydantic-agent

> Reviewed 2026-12-16, before any code. Reviewer: Claude Opus 5.5. The spec and design were written by Fable 5.2, so this is a different model. Exposure: personal (local repo, no remote, synthetic data).
> Inputs: `feature-spec.md` (approved), `technical-design.md` (approved, D-1 to D-18, Q-1), `goal-contract.yaml`, ADR 0004, `docs/architecture.md`. Evidence: the harness code, and the PydanticAI 2.81.0 source in a scratch environment outside the project. Read offline only. No agent was run, no model was called, nothing was installed.

## TL;DR

- Verdict **Approve**. Nothing is Critical or High. The design keeps the two controls that matter: every data tool goes through `Toolbox` (SC-004), and the version check and banner are switched off (SC-003). I checked both against the framework source and they hold.
- The finding that matters most is **F-1**. D-16 sends one class of framework error into the failure reason as raw text. It skips `safe_error_text`, and `str()` of that error includes the provider's response body. That reason is written to the trace, the scorecard and the terminal, so N-4 has a gap. The fix is one line in D-16.
- **F-2** is the other Medium. The framework keeps running data tools after a finish was accepted in the same turn. It can also drop an accepted answer when another tool call in that turn has bad JSON. Neither matches the rule the first version got from cant-tell-answers F-6.
- Findings: 0 Critical, 0 High, 2 Medium (F-1, F-2), 4 Low (F-3 to F-6), 4 Info (F-7 to F-10).
- Before the plan phase, the user rules on five design edits (diffs 1 to 5 below) and one behaviour difference (F-2). They change decision text but not the shape of the flows or the test plan.

```mermaid
flowchart LR
  subgraph User["Local user (CLI, trusted)"]
    Q["question, --as-of, --model"]
    ENV["environment: profile key variable, ANTHROPIC_*, OPENAI_BASE_URL"]
  end
  subgraph PA["pydantic_agent process (new)"]
    RUN["run.py: stepping, counters, trace"]
    TL["tools.py: 4 data tools + validator"]
    MOD["models.py: RetryingModel, providers"]
  end
  subgraph FW["PydanticAI 2.81 (third party)"]
    AG["agent graph, tool execution"]
  end
  subgraph H["harness (shared, unchanged rules)"]
    TB["Toolbox, sql_runner (read-only, confined)"]
    GATE["answer_gate"]
  end
  subgraph Prov["Model provider (untrusted output)"]
    M["LLM"]
  end
  subgraph Out["Local outputs"]
    T["terminal"]
    TR["trace (runs/)"]
    SC["scorecard (evals/results/)"]
  end
  Q --> RUN
  ENV -->|"F-4 key and credentials"| MOD
  MOD -->|"F-4 SDK retries; F-9 base URL"| M
  M -->|"F-3 any JSON; F-2 calls after a finish"| AG --> TL
  TL -->|"Pass: only via Toolbox (SC-004)"| TB
  TL --> GATE
  AG -.->|"F-7 Pass: version check off"| NET["info.pydantic.dev"]
  M -->|"F-1 error text and body"| RUN
  RUN -->|"F-1 reason"| SC
  RUN -->|"F-6 echo summary"| T
  RUN -->|"Pass: JSON-escaped"| TR
```

*Caption: each arrow that crosses a zone carries its finding, or "Pass". The dotted arrow is the call the design switches off.*

## Verdict: Approve

## Executive Summary

The review covered the spec, the design and the code the design leans on: `harness/tools.py`, `sql_runner.py`, `loop.py`, `app.py`, `evals.py`, `trace.py`, `config.py`, `models/`. It also covered the framework source for each claim the design makes. This is an AI feature. The model's tool arguments and text are untrusted. The new risk is not the agent's reach, which stays read-only and confined. The risk is the framework's own behaviour around errors, retries and calls that come after an accepted finish, and how the design maps those back to the harness's rules. Mitigations are small edits to D-5, D-7, D-14, D-16 and D-17, plus offline tests.

## Attack Surface

| Surface | Entry point | Who can reach it | What it can affect |
|---|---|---|---|
| Tool calls | 4 data tools through `Tool.from_schema` (D-5) | model agent | read-only queries on the confined curated file; crash if types are wrong (F-3) |
| Finishing tools | `submit_answer`, `cannot_answer` via output validator (D-7) | model agent | run status and answer; acceptance can be undone or followed by more calls (F-2) |
| Framework-made failures | unknown tool name, bad JSON (D-11) | model agent | counters, trace summary printed to the terminal (F-6) |
| Model errors | `ModelHTTPError`, `UnexpectedModelBehavior` and others (D-12, D-16) | provider or gateway | failure reason in the trace, scorecard and terminal (F-1) |
| Provider setup | `OpenAIProvider`, `AnthropicProvider` (D-14) | local user's environment | which key goes to which host; hidden SDK retries (F-4, F-9) |
| Framework side channels | banner, version check, price updates, tokenizer downloads, instrumentation (D-13) | none, if switched off | network and `~/.cache/pydantic-ai` (F-7) |
| Dependencies | 11 new packages (D-17) | PyPI publishers | code in the process (F-5) |
| CLI | `python -m pydantic_agent ask/eval` | local user | same as the first version |

## Asset & Trust-Boundary Inventory

| Data | Classification | Crosses a boundary | Stored | Logged | Sent to a model or used for training |
|---|---|---|---|---|---|
| API key (openai_compatible profiles) | restricted | env → provider client → `base_url` host only | memory | No; error text is stripped of it (F-1 closes a gap) | No |
| Anthropic credentials | restricted | SDK credential chain → Anthropic | SDK's own store | No | No |
| System prompt, tool specs | internal | app → provider | code | Trace (`run_start` has no prompt) | Yes, as today; no secret in them |
| Curated rows (synthetic) | internal | lake → Toolbox → model | lake | previews in trace | Yes, as today |
| Model tool arguments and text | untrusted | model → framework → tools, gate, trace | trace | Yes (JSON-escaped); echo summary (F-6) | Sent back in history, in memory only |
| Provider error bodies | untrusted | provider → exception → reason | trace, scorecard (F-1) | Yes | No |
| Message history | internal | framework memory; attached to exceptions (`exceptions.py:354-372`) | not persisted (no `ConversationStore` used) | No | Re-sent each turn |
| Version-check cache | internal | would be `~/.cache/pydantic-ai` | not written with D-13 | — | — |

## Findings

| # | Severity | Category | Reference | Where | Finding | Mitigation |
|---|---|---|---|---|---|---|
| F-1 | Medium | Secrets in error text | CWE-532, CWE-209, LLM02; spec N-4, SC-002 | D-16 last row; Security bullet SC-002 | The row "Any other `UnexpectedModelBehavior`" builds the reason from the framework's message, cut to 300 characters, without `safe_error_text`. `UnexpectedModelBehavior.__str__` appends the response body (`pydantic_ai/exceptions.py:633-637`). `ModelHTTPError`'s message embeds the body too (`:1171`). The reason reaches the trace, the scorecard's `failure_reason` and `summary.failure_reasons` (`harness/evals.py:159-167`), and `ask`'s "No answer:" line. A gateway that echoes the request can put the key there. Any body can also put control characters there. This contradicts the design's own SC-002 line ("every model error text goes through `safe_error_text`"). | Diff 1 (D-16): every reason built from a framework exception uses `error.message`, never `str(error)`, `repr`, `.body`, `.headers` or `__cause__`. It goes through `safe_error_text(text, profile.api_key)` and then `compare_read.clean(text, limit=300)`. Proved by TC-SEC-01. |
| F-2 | Medium | Which finish counts | CWE-841, LLM05; cant-tell-answers F-6 | D-7, D-9, D-11 | 1. In the default `'graceful'` strategy, function tools that come after a successful output tool still run (`_tool_execution.py:1934-1950`). After an accepted `cannot_answer`, a later `run_sql` still reaches `Toolbox`. If it fails at `max_tool_errors`, `RunStopped` turns an accepted decline into a failed run. The first version skips every later call (`harness/loop.py:143-148`). That rule was a security fix the user accepted. 2. Under "retry-wins" (`_tool_execution.py:571-575`, `:1500-1530`), a function tool in the same turn that ends `retried` drops the accepted output and asks the model again. Malformed JSON on a data tool does this: `validate_json` raises `ValidationError`, which is a retry (`tool_manager.py:736-739`, `:835`). If the validator has already written "accepted" to `RunState` and the trace, the record says one answer was accepted while the run goes on to another. | Diff 2 (D-7, D-11): (a) the validator keeps the gate-accepted answer as pending. `run.py` sets `RunResult.status` and the answer only from the framework's final result. A dropped answer is traced as `answer_superseded` and is not counted as a rejection. (b) The data tool function reads `RunState`. Once a `cannot_answer` was accepted in this turn, it returns `ALREADY_ACCEPTED` without calling `Toolbox` and without counting. This mirrors `_already_accepted`. (c) Retry-wins on malformed JSON differs from the first version. It goes in the README with the D-10 and D-15 differences, and the user decides. Proved by TC-SEC-02. |
| F-3 | Low | Validation of model-sent JSON | CWE-20, CWE-248, LLM05 | D-5, D-6 | `Tool.from_schema` validates nothing (`tools.py:596-607`, `any_schema`). Arguments reach the function as `**kwargs` (`_function_schema.py:219-245`). A JSON array, string or `null` breaks the call with a `TypeError`. A wrong-typed field passes `argument_problem` (keys only, `harness/tools.py:92-100`) and raises in the tool. `duckdb.extract_statements` raises `TypeError` on a non-string (checked here), and `run_sql` catches only `QueryRejected` (`harness/tools.py:183-187`). `describe_table` with a list raises `unhashable`. Anthropic profiles lose `strict` here (Q-1b), so Claude can now send these too. Result: a traceback from `ask`, or an eval that stops with an incomplete scorecard after paid runs (`harness/evals.py:196`). | Diff 3 (D-5): the data tool function (a) gives arguments that are not a dict `ToolFailed("Arguments must be a JSON object: …")`, as the first version does (`openai_compatible_model.py:31`), and (b) turns any exception from `Toolbox.call` into `ToolFailed(f"{name} failed: {type}: {text[:200]}")`, as `Toolbox.query_metric` does (`harness/tools.py:175-176`). Both count as failed tool calls. The output validator gets the same "not a dict" guard before the gate reads anything. Proved by TC-SEC-03. |
| F-4 | Low | Provider setup: credentials and hidden retries | CWE-770, LLM10; spec SC-002, R-008 | D-12, D-14 | 1. `AnthropicProvider()` with no arguments demands `ANTHROPIC_API_KEY` and raises `UserError` without it (`providers/anthropic.py:311-314`; seen here offline). The `ant auth login` sign-in that the first version supports (`harness/models/anthropic_model.py:18-20`) fails with a traceback, so "credentials as in the first version" is not true. 2. The providers build SDK clients with the default `max_retries=2` (`providers/_openai_compatible.py:55-60`; `openai/_constants.py:8`, `anthropic/_constants.py:11`; seen here: `client.max_retries == 2`). D-12 says SDK retries are off but not how. Left as built, each request can be resent twice. Those retries are unseen by the trace and `model_retries`, which is D-12's own reason for the wrapper. | Diff 4 (D-14): `openai_compatible` uses `OpenAIProvider(openai_client=AsyncOpenAI(base_url=profile.base_url or None, api_key=profile.api_key, max_retries=0))`. `anthropic` uses `AnthropicProvider(anthropic_client=AsyncAnthropic(max_retries=0))`, which keeps the SDK credential chain. `open_model` refuses an empty key for `openai_compatible`; config already does (`harness/config.py:139-147`). Never pass a model name string, which would run `infer_model` and the gateway variables. Proved by TC-SEC-04. |
| F-5 | Low | Dependencies: unpinned transitive versions | CWE-1357, OWASP A06, LLM03; spec SC-001 | D-17 | The 11 packages are real and from the expected publishers. I checked each METADATA: Pydantic team for `pydantic-ai-slim`, `pydantic-graph`, `genai-prices`, `logfire-api`; mkdocstrings for `griffelib`; OpenAI for `tiktoken`; known maintainers for `requests`, `urllib3`, `certifi`, `charset-normalizer`, `regex`. Licenses are MIT, Apache-2.0, ISC and MPL-2.0 (certifi), all fine here. But only the top package is pinned. `genai-prices>=0.3.0` and `logfire-api>=3.14.1` are floors, so a reinstall silently pulls newer code. The repo has no lockfile. No vulnerability scan was possible offline. | Diff 5 (D-17): the install step records all 11 packages at their exact installed versions, as a constraints line in the README next to the install line. The build runs `pip check`. A vulnerability scan (for example `pip-audit`) is the user's to run online. Proved by the install step's record. |
| F-6 | Low | Model text on the terminal | CWE-150, LLM05 | D-11 | `run.py` writes new trace events for framework-made failures. Their summaries can name model-written tool names or framework text that quotes them. `Trace.event` prints the summary raw when echo is on (`harness/trace.py:28-29`). An escape sequence can rewrite the screen. The JSON line is safe. | In `run.py`, any model-written value in a summary goes through `compare_read.clean(value, 80)`. The event data keeps the full text. No design edit; this is a build constraint under D-11. Proved by TC-SEC-05. |
| F-7 | Info | Network and disk side channels | LLM03, CWE-359; spec SC-003 | D-13 | D-13 holds. The version check runs only after a banner is shown (`_display.py:440-459`), and the banner is off when `pydantic_ai.BANNER_ENABLED` is False (`:305-319`). `PYDANTIC_AI_NO_VERSION_CHECK` also stops `read_cache` and `claim_due_check` (`_version_check.py:47-52`). Both switches are read at call time, so import order does not matter. Nothing else on this path calls out. `genai_prices.UpdatePrices` runs only if `pydantic_ai.prices.update_in_background()` is called. `tiktoken` is used only by embeddings and realtime. `logfire_api` is a no-op shim (logfire is not installed). Instrumentation defaults to off (`agent/__init__.py:964`, `:4279-4282`). No `ConversationStore` is used. Entry-point plugins load only through `Agent.from_spec` and the CLI. One catch for the test: pytest sets `PYTEST_VERSION`, which hides the banner anyway (`_display.py:318`), so a test that only looks at output proves nothing. `~/.cache/pydantic-ai` did not exist at the end of this review. | Test the switches, not the output (TC-SEC-06). Never call `instrument_all`, `prices.update_in_background` or `logfire.configure`. |
| F-8 | Info | What the framework adds to the prompt | LLM01, LLM07 | R-004, Q-1 | The framework can add its own text: a framing announcement in the system prompt, and `<system>` blocks or "lookalike" notes in user turns when a tool result looks like one of its tags (`_framing.py:1-25`, `:392-400`). This slightly helps against injection through data rows. But the prompt actually sent may not equal `system_prompt()` byte for byte, which R-004 asserts. | Add to Q-1: (e) whether any framework text is added to the instructions or the user turns, and (f) that the captured request has exactly the six tools and no native tools. Compare R-004 on the captured request. |
| F-9 | Info | Base URL from the environment | CWE-15 | D-14 | With an empty `base_url`, the OpenAI client uses `OPENAI_BASE_URL` (`providers/openai.py:279`). The Anthropic client uses `ANTHROPIC_BASE_URL` (`anthropic/_client.py:217-219`). The key then goes to that host. This is the same as the first version, which builds the same SDK clients. Not new. | None. |
| F-10 | Info | First-version twin of F-3 | CWE-248 | `harness/tools.py:161-163`, `:183-187` | Already true before this feature: with a non-strict provider (local, Gemini), `run_sql` with a non-text `sql`, or `describe_table` with a list, raises past `Toolbox.call` and crashes the run. I-4 and I-6 keep `harness/tools.py` out of this feature. | Proposed as a ticket, for the user to accept or drop. |

## Spec Callout Resolution

| Callout | Area | Severity hint (spec) | Resolution | Finding | Reason |
|---|---|---|:-:|:-:|---|
| SC-001 | Dependencies | Medium | Resolved | F-5 | Pinned top package, listed and approved (D-17, I-5); all 11 checked as real and from the expected publishers. Recording the exact transitive versions closes the rest. The vulnerability scan is carried to the user (online). |
| SC-002 | Secrets | Medium | Resolved | F-1, F-4, F-9 | The key is passed explicitly and the client never falls back to `OPENAI_API_KEY`, because config always sets one (`harness/config.py:139`). One error path skipped key removal (F-1, diff 1). Anthropic credentials and SDK retries need the client built by us (F-4, diff 4). Base URL from the environment is as today (F-9). |
| SC-003 | Network / telemetry | Low | Resolved | F-7 | Checked in source: with D-13, the framework makes no call but the model request. No instrumentation, price update, tokenizer download or plugin load is on this path. |
| SC-004 | Excessive agency | Low | Resolved | F-3 | Every data tool goes through `Toolbox` (D-5, I-7), so the guardrail, the read-only connection and its confinement (`harness/sql_runner.py:32-56`) apply. `sequential=True` keeps one DuckDB connection to one call at a time (`_tool_execution.py:567-569`). F-3 makes sure a bad argument cannot crash past `Toolbox`. |

## AI / LLM Risk Assessment

| Entry | Status | Evidence |
|---|---|---|
| LLM01 Prompt injection | Risk, accepted | Same prompt, tools and data as the first version. A data row can still steer the model; impact is a wrong or missing answer, which the gate and grading catch (metric-layer F-4, cant-tell F-5). The framework's lookalike notes are a small extra (F-8). |
| LLM02 Sensitive information disclosure | Gap → F-1 | Data is synthetic; history is not persisted. One error path can carry provider text, or an echoed key, into the scorecard. |
| LLM03 Supply chain | Gap → F-5 | 11 real packages, top one pinned; transitive versions float. |
| LLM04 Data and model poisoning | N/A | No training, no retrieval index. |
| LLM05 Improper output handling | Gap → F-2, F-3, F-6 | Calls after an accepted finish; arguments of any JSON type; model text in echo lines. |
| LLM06 Excessive agency | Pass | Four read-only data tools through `Toolbox`, two finishing tools. No native tools, MCP or capabilities (to be confirmed in Q-1 (f), F-8). The framework downloads URLs only for media in the user prompt, and the prompt here is plain text. |
| LLM07 System prompt leakage | Pass | The prompt holds no secret (reused, reviewed before). |
| LLM08 Vector and embedding weaknesses | N/A | No embeddings. |
| LLM09 Misinformation / overreliance | Pass | The same gate decides (D-2), with F-2 so that only the gate-accepted answer counts. |
| LLM10 Unbounded consumption | Gap → F-4 | Steps, tool errors, finish attempts and nudges are counted by our code (D-8); `request_limit` = `max_steps`. Hidden SDK retries are closed by F-4. No whole-run time limit, as today; the HTTP timeout is 600 s per request, as the SDK default today. |

Traditional categories: signing in, permissions, browser protections, cryptography N/A (single local user, no web surface). Injection Pass (SQL only through `Toolbox` and the confined connection; no shell; no paths from the model). Output Gap → F-6. Sensitive data Gap → F-1. Configuration Pass (no debug mode; D-13 switches). Dependencies Gap → F-5. Logging Gap → F-1, F-6. Abuse and exhaustion Gap → F-4 (F-3 for crash on bad input). Business logic Gap → F-2.

## Mitigation Plan

1. `pydantic_agent/run.py` reason mapping (D-16): `error.message` → `safe_error_text` → `clean(…, 300)`. Diff 1. TC-SEC-01.
2. `pydantic_agent/tools.py` validator and `run.py` endings (D-7, D-11): pending acceptance; ending only from the framework's final result; `ALREADY_ACCEPTED` after an accepted `cannot_answer`; `answer_superseded` trace event. Diff 2. TC-SEC-02.
3. `pydantic_agent/tools.py` data tool function (D-5): not-a-dict guard; any exception from `Toolbox.call` → counted `ToolFailed`. Diff 3. TC-SEC-03.
4. `pydantic_agent/models.py` `open_model` (D-14): build the SDK clients with `max_retries=0`; Anthropic through the SDK credential chain. Diff 4. TC-SEC-04.
5. README install line (D-17): the exact versions of all 11 packages; `pip check`. Diff 5.
6. `pydantic_agent/run.py` echo summaries (D-11): `clean(…, 80)` on model-written values. Build constraint. TC-SEC-05.
7. Q-1 gains items (e) and (f) (F-8). No decision changes.

### Design diffs (proposed; the user decides)

Diff 1, D-16 table, last row and the "Model status error" row (F-1):

```diff
-| Any other `UnexpectedModelBehavior` | `"PydanticAI stopped the run: "` plus its message cut to 300 characters |
+| Any other `UnexpectedModelBehavior` | `"PydanticAI stopped the run: "` plus `error.message` (never `str(error)`, which appends the response body) through `safe_error_text(…, profile.api_key)` and `compare_read.clean(…, limit=300)` (security F-1) |
```
and in the status-error row: "`detail` is built from `error.message`, never from `.body`, `.headers` or `__cause__`, then through `safe_error_text` with the profile's key".

Diff 2, D-7 "Chosen", appended (F-2):

```diff
+The validator keeps the gate-accepted answer as pending; `run.py` sets the run's status and answer only from the framework's final result. If the framework drops it (retry-wins), the trace gets `answer_superseded` and nothing is counted. After an accepted `cannot_answer`, the data tool function returns `ALREADY_ACCEPTED` without calling `Toolbox` and without counting, as `harness/loop.py` `_already_accepted` does. Retry-wins on malformed JSON in the same turn differs from the first version and is listed in the README (security F-2).
```

Diff 3, D-5 "Chosen", appended (F-3):

```diff
+The function refuses arguments that are not a JSON object with `ToolFailed("Arguments must be a JSON object: …")`, and turns any exception from `Toolbox.call` into `ToolFailed(f"{name} failed: {type}: {text[:200]}")`; both count as failed tool calls. The output validator checks for an object before the gate reads it (security F-3).
```

Diff 4, D-14 "Chosen" (F-4):

```diff
-`openai_compatible`: `OpenAIChatModel(model, provider=OpenAIProvider(base_url=..., api_key=profile.api_key))`. `anthropic`: `AnthropicModel(model, provider=AnthropicProvider())`, credentials as in the first version.
+`openai_compatible`: `OpenAIChatModel(model, provider=OpenAIProvider(openai_client=AsyncOpenAI(base_url=profile.base_url or None, api_key=profile.api_key, max_retries=0)))`. `anthropic`: `AnthropicModel(model, provider=AnthropicProvider(anthropic_client=AsyncAnthropic(max_retries=0)))`, so `ANTHROPIC_API_KEY` or `ant auth login` work as in the first version. No model name strings (security F-4).
```

Diff 5, D-17 "Chosen", appended (F-5):

```diff
+The install step records the exact installed version of each of the 11 packages in the README beside the install line, and runs `pip check` (security F-5).
```

## Hand-Off Notes

- **User Flows**: an abuse flow where a turn holds `cannot_answer` then a failing `run_sql`, and the run ends as a decline. A failure flow where a tool call arrives as a JSON array: one failed call, and the run goes on. A failure flow where the provider's error body holds the key: the reason shows `[key removed]`. A failure flow for a Claude profile signed in with `ant auth login` and no `ANTHROPIC_API_KEY`: the model builds, with no traceback.
- **Test Plan (TC-SEC-…)**, all offline with `FunctionModel` and `ALLOW_MODEL_REQUESTS = False`:
  - TC-SEC-01 (F-1): the scripted model raises `UnexpectedModelBehavior("bad", body=…)` and `ModelHTTPError(500, …, body=…)`, each body holding a test key value and `\x1b[2J`. The trace, the scorecard row, `summary.failure_reasons` and stdout hold neither; the reason is at most 300 characters after its prefix.
  - TC-SEC-02 (F-2): (a) at `max_tool_errors - 1`, a turn of `cannot_answer` (valid) then `run_sql` (failing) ends `cannot_answer`, and a `Toolbox` stub records no call. (b) A turn of `run_sql` with arguments `'{bad'` then a valid `submit_answer`: the trace never says "accepted" for an answer the run did not end with; the outcome is the one the user picks for the README.
  - TC-SEC-03 (F-3): table-driven, for each data tool and each finishing tool: arguments `'[]'`, `'"x"'`, `'1'`, `'null'`; `run_sql` with `sql` as a list, number or null; `describe_table` with `table` as a list. Each gives one counted failed call and no exception. An `eval` that meets one writes a complete scorecard.
  - TC-SEC-04 (F-4): `open_model` for every profile in `harness.toml`: the SDK client's `max_retries == 0`. The openai client's key and base URL are the profile's. An anthropic profile with `ANTHROPIC_API_KEY` unset raises no `UserError` (no request is made).
  - TC-SEC-05 (F-6): a scripted call to tool `"x\x1b[2J"` with echo on: stdout has no ESC byte; the trace JSON keeps the name.
  - TC-SEC-06 (F-7): after `import pydantic_agent`, `pydantic_ai._version_check.version_check_enabled()` is False and `pydantic_ai.BANNER_ENABLED` is False. A scripted run with `XDG_CACHE_HOME` and `HOME` set to `tmp_path` creates no `pydantic-ai` folder. The agent's `instrument` resolves to off.
  - TC-SEC-07 (SC-004): no module in `pydantic_agent/` imports `duckdb` (AST check). Two `run_sql` calls in one turn never overlap: a `Toolbox` stub fails on re-entry.
  - The N-4 test in the design covers all three outputs for the status-error, connection-error and F-1 paths.
- **TDD fixtures**: a test key value made up in the test (never read from the environment); `FunctionModel` turns that raise the framework's exception types; a re-entry-checking `Toolbox` stub; `tmp_path` for `runs/`, `evals/results/` and the cache folder.
- **Implementation constraints**: no `str(error)`, `repr(error)`, `.body`, `.headers` or `__cause__` of a framework or SDK exception reaches a reason, trace or print. Never write `repr(node)`, the message list or a `ModelResponse` to the trace; only the first version's event fields. Data tools are `async`, `sequential=True`, and `end_strategy` stays `'graceful'`. No `parallel_execution_mode`, `capabilities`, `toolsets`, MCP, `instrument`, `prices.update_in_background`, or model name strings. Tool functions return plain `str`. `pydantic_agent/__init__.py` sets both D-13 switches before it imports anything that could run an agent.
- **Code Review additions**: check each `except` in `run.py` and `models.py` against the D-16 table. No exception type from the framework should be able to leave `ask` except a real bug. `open_model` builds its own SDK clients. The validator never sets `RunResult.status`.
- **Prompt edits (`prompt.md`)**: none. The feature has no `prompt.md`. The prompt is `harness.loop.SYSTEM_PROMPT`, unchanged (I-4).
- **Golden Dataset**: no `golden-data.{md,json}` for this feature, and `evals/golden.toml` is a hard stop. No `GD-NNN` cases are added. The adversarial cases above are offline tests (TC-SEC-01 to 07) instead. Coverage risk: none of them runs against a real model. That stays the user's run.

## What I could not verify

- **Runtime behaviour.** No agent was run, so these are read from source and not observed: retry-wins dropping an output on malformed JSON (F-2), the `TypeError` path for non-object arguments and what the framework does with it (F-3), and the design's "probed" facts. The build's first task repeats them as tests.
- **What is sent to a real provider.** This is Q-1, plus items (e) and (f) from F-8.
- **Anthropic SDK credential lookup.** Whether `AsyncAnthropic()` with no key and no sign-in raises at build time or at the first request. TC-SEC-04 settles it.
- **Known vulnerabilities in the 11 packages.** This needs network (F-5).

## Decisions for the user

1. Accept diffs 1 to 5. Each edits an approved decision (D-16, D-7, D-5, D-14, D-17), which the contract makes a hard stop for the agent. Recommended: accept all five.
2. F-2 (c): retry-wins after malformed JSON. Either list it as a fifth behaviour difference in the README, or rebuild that part by hand. Recommended: list it.
3. F-10: a ticket for the first version's crash on non-text `run_sql` and `describe_table` arguments. Recommended: create it.
4. F-5: run a vulnerability scan of the 11 packages online, after the install. Recommended: yes, once.

## Verdict Rationale

Nothing is Critical or High. The agent stays read-only and confined to the curated file. No secret is sent anywhere new. The only network call besides the model, the daily version check, is switched off by a decision I checked in source. The two Mediums come down to error text and bookkeeping. They add test cases and clarify decision text, but do not change the shape of the user flows or the test plan, so the verdict is Approve. The five diffs go to the user because they edit approved design text, not because of their severity.
