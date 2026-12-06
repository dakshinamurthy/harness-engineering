# Gemini provider - Test Plan

Date: 2026-12-06 · Inputs: [feature-spec.md](feature-spec.md), [technical-design.md](technical-design.md), [user-flows.md](user-flows.md)

## TL;DR

- **What the tests prove**: the key comes only from the environment, a wrong key setup stops the command before any file, and the key never reaches a scorecard, trace or the console, on passing and failed runs. All without a network.
- **14 cases**: 3 end-to-end (command line), 2 integration, 8 unit, 1 manual. 13 automated with pytest. By priority: 11 P0, 3 P1.
- **End-to-end means `main()` in-process** with `sys.argv` patched and a scripted or patched model. No UI, so no Playwright cases.
- **Highest risks**: a real key in a committed file (TC-010, TC-012); another provider's key sent to the wrong host (TC-004); Google rejecting the tool schema, which no offline test can show (TC-M01, contingency C-1).
- **Not tested offline**: anything about Google's real endpoint (assumptions A1–A8). The user's one-question run is the only check.

## Overview

| Field | Value |
|:------|:------|
| **Stack** | backend (Python, pytest). Every case is on this stack. |
| **Suite today** | 89 passing; must stay green after every task |
| **Records involved** | None, so the access and content-policy matrix does not apply |
| **Security review** | Skipped. Spec callouts SC-001 to SC-005 are covered below. |
| **Golden data** | Unchanged; no `GD-` case is added or assigned. TC-012 reuses the golden question `emea-march`. |

### How the tests reach the code

- **Environment**: `monkeypatch.setenv("GEMINI_API_KEY", "sk-test-SECRET")` or `monkeypatch.delenv("GEMINI_API_KEY", raising=False)`. No other key value anywhere (D6, I-6).
- **Config**: a small `harness.toml` in `tmp_path` (so traces and scorecards land there), or the shipped `harness.toml` for the profile's own values.
- **Scripted model**: `harness.app.open_session` patched to a `ScriptedSession`, as in `tests/test_eval_cli.py`.
- **Real adapter, patched client**: `openai.resources.chat.completions.Completions.create` patched to raise, as in `tests/test_eval_scorecard.py:183-197`. Checked offline: `openai.APIStatusError(message, response=httpx2.Response(...), body=None)` and `anthropic.APIStatusError` take the same arguments, both SDKs use `httpx2`, and `anthropic.Anthropic()` builds without credentials.

## Test Summary

| Priority | Unit | Integration | E2E (CLI) | Manual | Total |
|----------|------|-------------|-----------|--------|-------|
| P0 | 6 | 2 | 2 | 1 | 11 |
| P1 | 2 | 0 | 1 | 0 | 3 |
| **Total** | **8** | **2** | **3** | **1** | **14** |

## Test cases

| ID | Level | Pri | Case | Expected | Covers | Task |
|----|-------|-----|------|----------|--------|------|
| TC-001 | Unit | P0 | `load_config(shipped harness.toml, "gemini", "other-id")` with the variable set; then build `OpenAICompatibleSession` from the profile | provider `openai_compatible`, model `other-id`, `api_key == "sk-test-SECRET"`, `api_key_env` kept; `session.client.api_key` is the value (no request is made) | R-001, R-002, D1 | T-001 |
| TC-002 | Unit | P0 | Variable unset, `""`, `"   "` (parametrized) | `ConfigError` (a `ValueError`); message has `GEMINI_API_KEY` and `gemini`; no key value | R-001, R-006, D1, D3, P-1 | T-001 |
| TC-003 | Unit | P0 | Temp profile with both `api_key` and `api_key_env`, variable set | `ConfigError` names the profile; neither value in the message | R-005, D1 | T-001 |
| TC-004 | Unit | P0 | Temp `openai_compatible` profile with neither, `OPENAI_API_KEY` set to the fake key | `ConfigError` names the profile; an `anthropic` profile with neither loads | Q-B, D1, SC-003 | T-001 |
| TC-005 | Unit | P1 | Shipped file, variable unset: load `claude` and `local` | Both load; `local.api_key == "ollama"`; unselected `gemini` is not checked | R-001, R-005, R-006, D2, I-4 | T-001 |
| TC-006 | Unit | P0 | Shipped `harness.toml` text and parsed `[models.gemini]` | The six D7 values; no `api_key =` line in the section; `default_model == "claude"` | R-002, D7 | T-001 |
| TC-007 | E2E | P0 | `main()` with `--model gemini` and the variable unset, for `eval`, `ask "q"` and `init-data` (parametrized) | Returns 2; stderr is one line starting `harness: error: ` with `GEMINI_API_KEY` and `gemini`; no session opened; `runs/`, `evals/` and the warehouse file do not exist | R-001, D2, D3, UF-002 | T-001 |
| TC-008 | E2E | P1 | `main()` with `--model gpt` (unknown profile) | `ValueError` "No model profile 'gpt'" is raised, not caught | D3, UF-005 | T-001 |
| TC-012 | E2E | P0 | `main()` `--model gemini eval --only emea-march`, variable set, scripted passing run | Returns 0; scorecard `complete` with profile name `gemini`; scorecard text, trace text, stdout and stderr hold no `sk-test-SECRET`, `api_key` or `GEMINI_API_KEY`; `setup.profile` keys equal `PROFILE_FIELDS` | R-003, D1, D6, SC-001, UF-001 | T-001 |
| TC-009 | Unit | P0 | `safe_error_text` (parametrized): key twice in the text; 2,000-character text; empty key; key lying across character 300 | Each key → `[key removed]`; result ≤ 300 characters; empty key leaves a short text unchanged; no fragment of the key survives the cut | R-004, D4 | T-002 |
| TC-010 | Integration | P0 | `run_evals` with a config from `load_config` (variable set), real OpenAI adapter, client patched to raise `APIStatusError` 400 with a 2,000-character message holding the key twice | `failure_reason` starts `Model server error 400: `, is at most that prefix + 300 characters, has `[key removed]`; no key in the scorecard (row and `summary.failure_reasons`), the trace's `run_failed` line, or captured stdout and stderr; scorecard `complete` | R-003, R-004, D4, D6, SC-002, UF-004 | T-002 |
| TC-011 | Integration | P0 | `AnthropicSession.step()` with `Messages.create` patched to raise `APIStatusError` 500 (2,000 characters), then `APIConnectionError` | `ModelUnavailable`: `Anthropic API error 500: ` + at most 300 characters; the connection message is cut the same way; a short message is unchanged | D4, I-4 | T-002 |
| TC-013 | Unit | P1 | README text | Names `GEMINI_API_KEY`; shows `--model gemini eval --only`, `--model gemini eval` and `--model-id`; says to export in the shell; no key-like value (`sk-`, `AIza`); still says scorecards hold no API key | R-007, SC-005 | T-003 |
| TC-M01 | Manual | P0 | The user's one-question run against Gemini (below) | Assumptions A1–A8 confirmed or the contingency triggered | R-007, G-2, D5, SC-004 | T-003 (hand-off) |

R-006 (offline) is also covered by the rule that every case above runs with no network and the full suite passes with `GEMINI_API_KEY` absent from the real environment.

### Existing tests touched (P-2)

The Q-B rule fails 6 existing test items that run `main()` over a keyless `openai_compatible` profile: 3 in `tests/test_eval_cli.py` (lines 76, 118, 127) and 3 in `tests/test_eval_scorecard.py` (lines 241, 255 ×2). Fix in T-001: add `api_key = "sk-test-SECRET"` to the two `command_line` helpers. No assertion changes. No existing test asserts Anthropic or server error text at all, so D4's cut breaks none.

## Manual case TC-M01: one question against Gemini

**Who:** the user only. It is a paid call and needs the real key; no agent runs it, reads the key or greps for it. **When:** after T-003.

```bash
export GEMINI_API_KEY=...        # typed in the shell, never in a file
.venv/bin/python -m harness --model gemini eval --only emea-march
```

| Assumption | Confirmed when | If not |
|---|---|---|
| A1 base URL, Bearer key | The run line is not `Model server error 401` / `404` and not `Can't reach …` | Check the URL in AI Studio's docs |
| A2 `max_tokens`, system message, tool results | The trace has a `tool_result` line followed by a second `model_turn` | Report the 400 text |
| A3 tool schema | The first `model_turn` exists; no `Model server error 400` naming `additionalProperties` or `properties` | **Contingency C-1** |
| A4 thought signature replay | The second turn is not a 400 about a missing signature | Report the 400 text |
| A5 model id | No 404 "model not found" | Rerun with `--model-id <id from AI Studio>` |
| A6 `max_tokens` 16000 | The failure reason is not a `max_tokens` stop | Raise `max_tokens` in the profile |
| A7 usage | The scorecard row's `input_tokens` and `output_tokens` are numbers, not `null` | Note it; token averages are then empty |
| A8 key not echoed | Optional second run with `GEMINI_API_KEY=wrong-on-purpose`: the failure reason shows the status code and not that value | R-004 already removes it; tell the agent what you saw, not the key |

**Pass:** `PASS emea-march` and a `complete` scorecard, then run the full eval. A wrong answer with clean turns still confirms A1–A7.

### Contingency C-1 (D5, not a task)

Only if TC-M01 fails on the tool schema: in `_function_spec` (`openai_compatible_model.py`), drop `additionalProperties` from the parameters sent; Claude's schemas in `harness/tools.py` stay as they are. Built test-first as a follow-up (one unit test on `_function_spec`), then the user reruns TC-M01.

## Traceability

| Item | Cases |
|---|---|
| R-001 | TC-001, TC-002, TC-005, TC-007 |
| R-002 | TC-001, TC-006 |
| R-003 | TC-010, TC-012 |
| R-004 | TC-009, TC-010 |
| R-005 | TC-003, TC-005 |
| R-006 | TC-002, TC-005, whole suite offline |
| R-007 | TC-013, TC-M01 |
| Q-B | TC-004 |
| D1 | TC-001 to TC-004 · D2: TC-005, TC-007 · D3: TC-002, TC-007, TC-008 · D4: TC-009 to TC-011 · D5: TC-M01, C-1 · D6: TC-002, TC-010, TC-012 · D7: TC-006 |
| SC-001 | TC-012 · SC-002: TC-010 · SC-003: TC-004 · SC-004: TC-M01 · SC-005: TC-013 |
