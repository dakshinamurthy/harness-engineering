# Gemini provider

## TL;DR

- Add a `gemini` profile so `harness --model gemini eval` runs the golden questions against Google AI Studio (the Gemini API) through its OpenAI-compatible endpoint, using the existing `openai_compatible` adapter. No native Gemini adapter.
- A profile can name an environment variable (`api_key_env`). The harness reads the key from it at start-up and stops with a clear message, before any trace or scorecard file, if it is unset. The key is never written to `harness.toml`, a scorecard, a trace or the console.
- The gap left open by the eval-baseline review (server error text copied into `failure_reason`) is closed in a bounded way: the key value is removed and the text is cut to a fixed length (R-004).
- Three facts about Google's endpoint cannot be checked offline and are written as assumptions (§9a). The most likely break is the tool schema (`additionalProperties`, an empty `properties` object). One smoke run confirms them (R-007).
- Size: about 20-40 lines of production code, plus tests and README lines. 2 open questions for the user (§12).

## Feature Specification

| Field | Value |
|:------|:------|
| **Author** | BoB spec (bob-spec), from the user's words and the design note in `progress.yaml` |
| **Date** | 2026-12-06 |
| **Status** | Ready for approval |
| **Work Type** | Enhancement: extends model profiles (`harness/config.py`) and the OpenAI-compatible adapter (`harness/models/openai_compatible_model.py`) |
| **Issue** | N/A |
| **Feature Flag(s)** | N/A (a new profile; `default_model` stays `claude`) |
| **AI-Driven** | Yes |
| **AI Surface** | agent (the existing tool-calling agent, on one more provider) |
| **Security Callouts** | 5 total: 4 traditional, 1 AI/LLM. See §11. |

## 1. Problem Statement

The user wants eval scorecards from a second hosted model family to compare with the Claude baseline, and has a paid Google AI Studio key. Today the only way to give an `openai_compatible` profile a key is to write it in `harness.toml` (`harness.toml:36`), which is committed to git. The user's rule is that a real key never reaches a committed file, a scorecard or a trace.

### User journey (MVP)

```mermaid
flowchart TD
    A[export GEMINI_API_KEY in the shell] --> B["harness --model gemini eval --only <id>  (smoke run)"]
    B --> C{key variable set?}
    C -- no --> D[Stop: message names the variable and the profile; no trace, no scorecard]
    C -- yes --> E[Run through the OpenAI-compatible adapter]
    E --> F{endpoint accepts the request?}
    F -- no --> G[Failed row; failure_reason has status and server text, key removed, cut short]
    F -- yes --> H[Scorecard written; then full eval with --repeat]
```

## 2. Business Justification

### Verdict: Adequate

| Criterion | Evidence |
|-----------|----------|
| **Problem validity** | The harness exists to compare models on the same evals; the scorecard format already records the profile. A second hosted provider is the first real comparison. |
| **Why now** | The eval baseline just landed; the user has the key and is on the paid tier. |
| **Alternatives considered** | (a) Key in `harness.toml`: breaks the user's rule. (b) Native Gemini adapter (`google-genai`): a new dependency and about 100 lines for no eval benefit while the compatible endpoint works; out of scope unless A2-A4 fail. (c) **Not raised by the user:** rely on the OpenAI SDK's own `OPENAI_API_KEY` fallback and add no code. Rejected: it names the wrong provider, fails late (§7a #2) and risks sending one provider's key to another (SC-003). |
| **Measurable outcome** | One complete Gemini scorecard committed (§6). |

### Challenges raised

| # | Claim | Challenge | Outcome |
|---|-------|-----------|---------|
| C1 | "The existing adapter will just work." | It was written for local servers. The tool schema and the tool-call history are where Google's endpoint differs. | **Checked in code** (§7a #5-#8); what cannot be checked offline is an assumption with a confirming smoke run (§9a, R-007). |
| C2 | "The model id is `gemini-4-hydrogen`." | Not confirmed from Google's own docs; released after the spec author's training data. | **Acknowledged.** Default in the profile, overridable with `--model-id` (R-002), open question Q-A. |
| C3 | "A key in an environment variable is safe." | It still lands in shell history if typed inline, and error text can echo credentials. | **Answered** by R-003, R-004 and SC-002, SC-005. |

## 3. Target Users

| Persona | Need | Frequency |
|---------|------|-----------|
| Harness learner (the user) | Run the same evals on Gemini and compare scorecards, without a key in git | A few eval runs per increment |

## 4. Requirements

### P0 - Must Have

| ID | Requirement | Acceptance Criteria |
|----|-------------|---------------------|
| R-001 | A profile may set `api_key_env`, the name of an environment variable holding its API key. At start-up the harness reads the key for the selected profile from that variable. If the variable is unset, empty or only whitespace, `ask` and `eval` stop with a non-zero exit and one message naming the variable and the profile, before any model call, trace file or scorecard file. Profiles that are not selected are not checked. | **Given** profile `gemini` with `api_key_env = "GEMINI_API_KEY"` and the variable unset, **when** `harness --model gemini eval` runs, **then** it exits non-zero, the message contains `GEMINI_API_KEY` and `gemini`, and `runs/` and `evals/results/` gain no file. **Given** the variable is set, **then** the OpenAI client is built with that value as its key. **Given** `--model claude` and the variable unset, **then** nothing changes. |
| R-002 | `harness.toml` has a `gemini` profile: `provider = "openai_compatible"`, Google's OpenAI-compatible `base_url` (A1), `model = "gemini-4-hydrogen"` (A5, Q-A), `api_key_env = "GEMINI_API_KEY"`, `max_tokens = 16000` (A6), `recover_text_tool_calls = false`, and no `api_key` line. `--model-id` overrides the model as for any profile and keeps `api_key_env`. `default_model` stays `claude`. | **Given** the committed `harness.toml`, **when** `load_config(path, "gemini", "other-id")` runs with the variable set, **then** provider is `openai_compatible`, model is `other-id` and the key is the variable's value. **Given** the file's text, **then** the `gemini` section has no `api_key =` line. |
| R-003 | The key read from the environment is never written to a trace, a scorecard or the console, on a passing run and on a failed one. `public_profile` output keeps today's field set (the scorecard stays `schema_version` 1). | **Given** `GEMINI_API_KEY=sk-test-SECRET` and a scripted run that passes, and one where the model server returns an error, **when** the trace and scorecard are written, **then** neither file nor the captured console output contains `sk-test-SECRET`, and `set(public_profile(...))` equals today's `PUBLIC_FIELDS` (`tests/test_trace.py:13-14`). |
| R-004 | A model-server error's text, before it becomes a failure reason: every occurrence of the profile's key is replaced with a fixed marker, and the text is cut to 300 characters. The status code stays. (Closes the eval-baseline open item "server error text echoed into failure_reason".) | **Given** a server error whose message contains the key and is 2,000 characters long, **when** the run fails, **then** `failure_reason`, `summary.failure_reasons` and the trace's `run_failed` event contain the status code, do not contain the key, and the reason is at most about 300 characters plus its fixed prefix. |
| R-005 | A profile that sets both `api_key` and `api_key_env` is refused at start-up with a message naming the profile. The `local` profile (`api_key = "ollama"`) keeps working unchanged. | **Given** a profile with both keys, **when** the config loads, **then** a `ValueError` names the profile and neither value is printed. **Given** `--model local`, **then** behaviour is as today. |
| R-006 | All new tests run offline: no network, no real key, environment set through the test's own patching. | **Given** no network and no `GEMINI_API_KEY` in the real environment, **when** `pytest` runs, **then** all tests pass, including the existing 89. |
| R-007 | The README gains a short Gemini section: export the variable in the shell (never in a file in the repository), run a one-question smoke eval first (`--model gemini eval --only <id>`), then the full eval, and how to try another model id. It keeps the sentence that scorecards hold no API key true. | **Given** the README, **then** it shows the three commands and names `GEMINI_API_KEY`; it contains no key value. |

### P1 - Should Have

None.

### 4a. Terms

Uses the eval-baseline terms unchanged (profile, run, eval run, scorecard, failure reason, trace). New: **key variable**: the environment variable a profile names in `api_key_env`.

## 5. Scope

### In-Scope

- `api_key_env` on a profile, the start-up check, the `gemini` profile, redaction and length limit of server error text, offline tests, README lines.
- Contingency, only if the smoke run shows it is needed: the smallest change to the tool definitions sent by the OpenAI-compatible adapter so Google's endpoint accepts them (A3).

### Out-of-Scope

- A native Gemini adapter. Retry or backoff beyond what the OpenAI SDK already does (2 retries by default, checked in the installed SDK 3.65.0). A compare command.

### Deferred

- "Can't reach <url>. Is the local server running?" (`openai_compatible_model.py:78`) is also shown for a timeout against a hosted endpoint; wording only.
- Reasoning tokens in the scorecard (A7). Dollar cost.
- A response with no `choices` (a blocked prompt) or a null token count would raise instead of failing the run (`openai_compatible_model.py:81`, `harness/loop.py:79-80`). Unlikely with synthetic data; fix if the smoke run shows it.
- Adding `api_key_env` to the recorded profile.

## 6. Success Metrics

| Metric | Target | Timeframe | How Measured |
|--------|--------|-----------|--------------|
| Gemini scorecard | 1 complete scorecard, 5 golden questions x 3 repeats, profile `gemini` | Within 7 days of the build | File in `evals/results/`, `"status": "complete"` |
| Key leaks | 0 occurrences of the key in the repository, `runs/` and `evals/results/` | After the first real eval | `grep -r` for the key value by the user (not by an agent) |
| Offline tests | All pass with no network | At build and verify | `pytest` |

## 7. Impact Analysis

### 7a. Existing Behavior Changes

| # | Existing Behavior | Proposed Change | Intentional? |
|---|-------------------|-----------------|:------------:|
| 1 | `api_key` is a literal in the profile (`harness/config.py:28`, `harness.toml:36`) and goes straight into the client: `openai.OpenAI(base_url=profile.base_url or None, api_key=profile.api_key or None)` (`openai_compatible_model.py:64`). | A profile may instead name a key variable; the value read from it reaches the client the same way. | Yes (R-001) |
| 2 | A profile with no `api_key`: the SDK silently uses `OPENAI_API_KEY` from the environment and sends it to the profile's `base_url`. With neither, `openai.OpenAIError("Missing credentials…")` is raised when the session opens (checked offline, SDK 3.65.0). That is after the trace file exists (`harness/app.py:13-18`) and, in an eval, after the scorecard is claimed (`harness/evals.py:93`); it is not a `ModelUnavailable`, so the eval stops with a traceback and an `incomplete` scorecard. | Unchanged for profiles without `api_key_env` unless the user accepts Q-B. With `api_key_env` the check happens before any file (R-001). | Yes; see SC-003, Q-B |
| 3 | Any unknown key in a profile fails with a `TypeError` from `ModelProfile(name=name, **profiles[name])` (`config.py:55`). | `api_key_env` becomes a known field. `--model-id` rebuilds the profile from all its fields (`config.py:58-59`), so the new field is carried. | Yes |
| 4 | `public_profile` names its fields one by one and omits `api_key` (`config.py:68-80`); a test pins the exact set (`tests/test_trace.py:13-14`, `:46-51`). | Field set unchanged (R-003). | Yes (unchanged) |
| 5 | A server error becomes `ModelUnavailable(f"Model server error {status}: {error.message}")` (`openai_compatible_model.py:79-80`), then `result.reason` (`harness/loop.py:63-64`), the row's `failure_reason`, a key of `summary.failure_reasons` (`harness/scorecard.py:95`) and a trace line. The server's text is copied whole. | The key is removed and the text is cut (R-004). | Yes |
| 6 | The request sends `model`, `messages`, `tools` and `max_tokens` only (`openai_compatible_model.py:71-73`). No `tool_choice`, no `strict`, no streaming. The system prompt is one `{"role": "system", "content": <string>}` message (`:67`). Tool results go back as `{"role": "tool", "tool_call_id", "content": <string>}` (`:96-99`). | Unchanged. These are the plain OpenAI shapes (A2). | Yes (unchanged) |
| 7 | Tool parameters are sent as the harness's JSON Schema, with `"additionalProperties": false` on every tool (`harness/tools.py:22`) and an empty `properties` object for `list_tables` (`tools.py:27`). | Unchanged unless the smoke run fails (A3, contingency in §5). | Yes |
| 8 | The assistant turn is put back into history as `choice.message.model_dump(exclude_none=True)` (`openai_compatible_model.py:89`). Checked offline: fields the SDK does not know (for example `tool_calls[].extra_content`) survive this round trip. | Unchanged (A4). | Yes (unchanged) |
| 9 | Usage is read as `response.usage.prompt_tokens` and `.completion_tokens` when `usage` is present (`:90-92`). | Unchanged (A7). | Yes (unchanged) |
| 10 | Nothing in `harness/` logs requests or headers; there is no `logging`, `os.environ` or `httpx` use in the package. The trace records only `public_profile` (`app.py:14-15`). The SDK logs only when `OPENAI_LOG` is set. | Unchanged. The new code is the first to read the environment. | Yes |

### 7e. Contract Impact

| Surface | Change | Backward Compatible? |
|---------|--------|:--------------------:|
| `harness.toml` profile keys | New optional `api_key_env`; new `gemini` profile | Yes |
| Scorecard JSON | None (`schema_version` 1); `failure_reason` text may be shorter | Yes |
| CLI | None | Yes |

7b, 7c, 7d, 7f, 7g: not applicable (local single-user command line, no flags).

## 8. Dependencies

| Dependency | Type | Risk |
|------------|------|------|
| Google AI Studio OpenAI-compatible endpoint and a paid key | External | Medium: needed only for the real eval, never for build or tests |
| `openai` SDK (installed: 3.65.0) | Technical | Low: no new package |

## 9. Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| Endpoint rejects the tool schema (A3) | Medium | High: every run fails | Smoke run first (R-007); contingency in scope (§5). |
| Wrong model id (A5) | Medium | Low | Fails fast with the server's text; `--model-id`. |
| A full eval of failures costs time and leaves a misleading 0% scorecard | Medium | Low | Smoke run first; `failure_reasons` in the summary. |
| Rate limit (429) on the paid tier | Low | Low | SDK retries twice; the run becomes a failed row. Backoff is out of scope. |

### 9a. Assumptions about Google's endpoint (not verifiable offline)

| # | Assumption | How the first real run confirms it |
|---|------------|-------------------------------------|
| A1 | The base URL is `https://generativelanguage.googleapis.com/v1beta/openai/` and the key is sent as a Bearer token, which the OpenAI client does. (From Google's documentation as of the spec author's training data, mid-2026.) | The smoke run gets a model turn rather than a 404 or 401. |
| A2 | The endpoint accepts `max_tokens`, a string system message, and `role: "tool"` results with `tool_call_id`. | The smoke run's trace shows a tool call followed by a second model turn. |
| A3 | The endpoint accepts `additionalProperties: false` and an object with empty `properties` in tool parameters. Older Gemini function declarations rejected both. **Most likely break.** | The first request returns a turn, not a 400 naming the schema. If it fails, `failure_reason` shows Google's message. |
| A4 | Models that require a thought signature on tool calls send it inside the tool call (`extra_content`), so replaying the message unchanged is enough. | The second turn of a run is not a 400 about a missing signature. |
| A5 | The model id is `gemini-4-hydrogen`. | The smoke run does not return 404 "model not found"; otherwise the user reads the id in AI Studio and passes `--model-id`. |
| A6 | Reasoning tokens count against `max_tokens`, so a small limit could end turns early; hence 16000. | No run fails with stop `max_tokens` on a short answer. |
| A7 | `usage` carries `prompt_tokens` and `completion_tokens`. `completion_tokens` may leave out reasoning tokens, so output-token averages may understate cost. | The scorecard's token columns are numbers, not null; compare with AI Studio's usage page. |
| A8 | Google's error text for a bad key does not contain the key. R-004 does not depend on this. | Run once with a deliberately wrong key in the variable and read the failure reason. |

## 10. AI-Driven Feature Profile

### Verdict: Yes

The feature calls an LLM provider through an agent loop. It changes which provider is called, not what the model is asked.

| Field | Value |
|-------|-------|
| **AI Surface Kind** | agent |
| **Provider** | google (Gemini API through its OpenAI-compatible endpoint) |
| **Model (planned)** | `gemini-4-hydrogen` (unconfirmed id, A5); overridable with `--model-id` |
| **Mode** | batch, single-shot calls, no streaming |
| **Token / cost class** | As eval-baseline: thousands to tens of thousands of input tokens per run; price per token for this model not known to the spec |
| **Untrusted-content sources** | tool output over the local synthetic warehouse only |
| **Tool calling** | Yes: the five existing tools (`harness/tools.py`) |
| **Destructive actions allowed** | No |
| **Data classification in prompts** | internal, synthetic; no PII or secrets. The key travels in a request header, never in a prompt |

**Prompt and golden data: unchanged by this feature.** `prompt.md` and `golden-data.md` / `.json` in this folder only point at `.sdlc/eval-baseline/prompt.md` and `.sdlc/eval-baseline/golden-data.*`; the same system prompt, tools and five golden questions run on the new provider.

## 11. Security Challenge & Callouts

### 11a. Traditional

| Category | Status | Notes |
|----------|--------|-------|
| Sensitive data | Callout | SC-001, SC-002, SC-003, SC-005 |
| New attack surface | No Concern | No new endpoint or file path; the scorecard name still comes from profile and model through `_safe` (`scorecard.py:42-53`). |
| AuthN / AuthZ | N/A | Local single-user command line. |
| External dependencies | No Concern | New outbound host `generativelanguage.googleapis.com`; no new package. |
| Compliance | N/A | Synthetic data. |
| Operational / abuse | Callout | SC-004 |

### 11b. AI / LLM

LLM01a, LLM01b, LLM02, LLM07, LLM08, LLM09, LLM10: No Concern, unchanged from eval-baseline §11b (same prompt, tools, data). LLM05: No Concern, no new package or weights. LLM06: No Concern: synthetic data goes to Google under paid-tier terms. LLM04: Callout SC-004.

### 11c. Callouts Table

| # | Category | Severity Hint | Concern | Why | Suggested Direction | For `security` |
|---|----------|---------------|---------|-----|---------------------|:--------------:|
| SC-001 | Sensitive data | High | A real, billable key is now in the process. It must not reach `harness.toml`, a scorecard, a trace or the console. | `harness.toml` and scorecards are committed. | R-001, R-002, R-003: key only from the environment; `public_profile` unchanged; tests cover a failed run as well as a passing one. | Yes |
| SC-002 | Sensitive data (CWE-532) | Medium | Server error text is copied whole into `failure_reason` and the trace (`openai_compatible_model.py:79-80`); a server or gateway may echo credentials. | Open item from the eval-baseline review; a dummy key made it harmless until now. | R-004: replace the key value, cut to 300 characters. A masked suffix (last 4 characters) is accepted, as in the earlier review. | Yes |
| SC-003 | Sensitive data | Medium | A profile with no key makes the SDK send `OPENAI_API_KEY` from the environment to whatever `base_url` the profile names, without saying so. | One provider's key would be sent to another provider's host. Does not affect the `gemini` profile once R-001 holds. | Q-B: refuse an `openai_compatible` profile with neither `api_key` nor `api_key_env` at start-up. | Yes |
| SC-004 | LLM04 / Operational | Low | `--repeat` multiplies paid calls on a model whose price the spec does not know; a wrong schema or id makes every run fail. | Money and a misleading scorecard. | Existing run-count line (`evals.py:95-96`); smoke run first (R-007). | Yes |
| SC-005 | Sensitive data | Low | The key can leak outside the harness: shell history from an inline `export`, or a `.env` file added to the repository (`.gitignore` has no `.env` entry). | The harness cannot prevent it. | README wording (R-007); design may add `.env` to `.gitignore`. Agents never read, print or grep for the key. | No (Info) |

Spec does not block on these. Exposure is personal, but `progress.yaml` notes the security review is offered for this feature because it handles a real key.

## 12. Open Questions

### Blocking

None.

### Non-blocking (the user's call)

| # | Question | Recommended |
|---|----------|-------------|
| Q-A | Keep `gemini-4-hydrogen` as the profile's default model id, to be corrected with `--model-id` if AI Studio shows a different id? | Yes |
| Q-B | Also refuse, at start-up, any `openai_compatible` profile that sets neither `api_key` nor `api_key_env`, so the SDK never silently sends `OPENAI_API_KEY` to another host (SC-003)? This changes behaviour for such profiles; none exists in `harness.toml` today. | Yes |

### Resolved (moderate autonomy)

| # | Question | Answer | Lands in |
|---|----------|--------|----------|
| Q1 | Name of the key variable | `GEMINI_API_KEY` (Google's own convention) | R-002 |
| Q2 | Empty or whitespace-only variable | Treated as unset | R-001 |
| Q3 | Both `api_key` and `api_key_env` in one profile | Refused; no silent precedence | R-005 |
| Q4 | Must this feature close "server error text echoed into failure_reason"? | Yes, bounded: remove the key value, cut to 300 characters; no general secret scanner | R-004, SC-002 |
| Q5 | Record `api_key_env` in traces and scorecards? | No; keeps `public_profile` and `schema_version` 1 unchanged | R-003 |
| Q6 | `recover_text_tool_calls` for `gemini` | `false`: a hosted model should be measured on real tool calls | R-002 |
| Q7 | Does the unset-key check also stop `init-data`? | Not required either way; `init-data` makes no model call. Design picks the simpler place for the check | R-001 |
| Q8 | Native adapter, retry/backoff, compare command | Not required by anything found in the code; stay out of scope | §5 |
| Q9 | Change the tool schema up front for Gemini? | No; only if the smoke run fails (A3) | §5 |
| Q10 | Copy prompt and golden data into this folder? | No; pointer files to eval-baseline | §10 |
