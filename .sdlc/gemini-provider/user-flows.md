# Gemini provider - User Flows

Date: 2026-12-06 · Inputs: [feature-spec.md](feature-spec.md), [technical-design.md](technical-design.md) (D1–D7)

## TL;DR

- **Primary flow**: export `GEMINI_API_KEY`, run `harness --model gemini eval`, get a scorecard that holds no key.
- **5 flows**: 1 primary, 3 error, 1 edge. All are commands and what they print or write: there is no screen, browser or server.
- **Security review was skipped** (exposure `personal`). The spec's callouts SC-001 to SC-005 stand in for its abuse flows: SC-001 → UF-001, UF-002; SC-002 → UF-004; SC-003 → UF-003; SC-004 → UF-001 step 2 and TC-M01; SC-005 → README (R-007).
- **Three plan decisions** (P-1 to P-3) fill gaps. Nothing is open in the flows themselves.

One actor: the user at a terminal.

## Plan decisions that shape the flows

| # | Decision | Why |
|---|---|---|
| P-1 | A key variable holding only whitespace counts as unset. A valid value is passed to the client as it is (not trimmed). | Spec R-001 and Q2 say so; the design says "unset or empty" and does not disagree. Trimming is in neither document. |
| P-2 | The two test helpers that write a keyless `openai_compatible` profile (`tests/test_eval_cli.py:46-52`, `tests/test_eval_scorecard.py:226-231`) gain `api_key = "sk-test-SECRET"`. No assertion changes. | The Q-B rule would otherwise fail 6 existing test items. The design says no such profile exists; that is true of `harness.toml` but not of the tests. I-1 forbids deleting tests or weakening assertions, not changing a fixture's input. |
| P-3 | D5's tool-schema fallback is a contingency, not a task. It is built only if the user's own run (TC-M01) fails on the schema. | D5 and spec §5: fix on evidence. |

## Flow Index

| ID | Flow | Type | Requirements / decisions |
|----|------|------|--------------------------|
| UF-001 | Run an eval against Gemini with the key in the environment | Primary | R-001, R-002, R-003, R-007, D1, D7 |
| UF-002 | Key variable unset, empty or whitespace | Error | R-001, D1, D2, D3 |
| UF-003 | Profile's key settings are wrong (both set, or neither) | Error | R-005, Q-B, D1, D3 |
| UF-004 | The model server returns an error | Error | R-003, R-004, D4 |
| UF-005 | Other profiles and other config errors behave as today | Edge | R-001, R-005, D2, D3, D4 |

---

## UF-001: Run an eval against Gemini with the key in the environment

**Trigger:** `export GEMINI_API_KEY=<key>` then `harness --model gemini eval --only emea-march` (smoke), then `harness --model gemini eval --repeat 3`. **Preconditions:** warehouse built.

| # | Actor | Action | System response |
|---|-------|--------|-----------------|
| 1 | User | Exports the variable in the shell, runs the command | `load_config` picks `gemini`, reads the key from `GEMINI_API_KEY`; the key lives only in memory |
| 2 | System | Claims the scorecard, prints the run count, runs each question | Requests go to Google's endpoint with the key as a Bearer token |
| 3 | System | Writes traces and the scorecard | The recorded profile has today's eight fields; no key in any file or on the console |
| 4 | User | Adds `--model-id <id>` if AI Studio shows another model name | Model overridden; the key variable still applies |

```mermaid
flowchart TD
    A[harness --model gemini eval] --> B[load_config: key rules]
    B -- key found --> C[runs, traces, scorecard: no key]
    B -- rule broken --> E["'harness: error: ...' on stderr, exit 2, no file"]
    C -- server error --> F[failed row: status code, cleaned text of at most 300 characters]
```

**Success exit:** scorecard `status: "complete"`, exit 0 (or 1 if a run failed). **Failure exits:** UF-002, UF-003, UF-004.

## UF-002: Key variable unset, empty or whitespace

**Trigger:** `harness --model gemini eval` (or `ask`, or `init-data`) without the variable.

| # | Actor | Action | System response |
|---|-------|--------|-----------------|
| 1 | User | Runs the command | `load_config` raises `ConfigError` |
| 2 | System | `main()` catches it | stderr: `harness: error: Profile 'gemini' reads its API key from GEMINI_API_KEY, which is not set. Export it in your shell; do not put the key in harness.toml.` Exit 2 |

**Failure exit:** no model session, no file under `runs/` or `evals/results/`. `init-data` is stopped too (D2); the spec named only `ask` and `eval`.

## UF-003: Profile's key settings are wrong

**Trigger:** the selected profile sets both `api_key` and `api_key_env`, or is `openai_compatible` with neither.

| Case | Message (exit 2, no file, no value printed) |
|---|---|
| Both | `Profile 'x' sets both api_key and api_key_env; keep one.` |
| Neither | `Profile 'x' (openai_compatible) has no api_key or api_key_env; set one so no other provider's key is sent to its base_url.` |

## UF-004: The model server returns an error

**Trigger:** Google (or any server) answers a request with an error status, for example a rejected tool schema (A3) or a wrong model id (A5).

| # | System response |
|---|-----------------|
| 1 | The adapter cleans the server's text: every occurrence of the key becomes `[key removed]`, then the text is cut to 300 characters |
| 2 | The run is a failed row: `failure_reason` is `Model server error <status>: <cleaned text>`; the same text is in `summary.failure_reasons` and the trace's `run_failed` event |
| 3 | The eval carries on to the next run and finishes the scorecard |

**Exit:** scorecard `complete`, exit 1. The Anthropic adapter's error text gets the same 300-character cut (D4).

## UF-005: Other profiles and other config errors behave as today

- `--model claude` and `--model local` load and run as before whether or not `GEMINI_API_KEY` is set: only the selected profile is checked.
- An unknown profile or provider still raises `ValueError` with today's message (a traceback, not exit 2): D3 catches the key errors only.
- One visible change: an Anthropic error text longer than 300 characters is now cut (D4, disclosed in the design).
