# Gemini provider — technical design

Status: Ready for approval · Spec: [feature-spec.md](feature-spec.md) · Date: 2026-12-06

## TL;DR

A model profile can name an environment variable for its API key. `load_config` reads the key, and refuses a profile whose key settings are wrong, before anything else runs. A new `gemini` profile points the existing `openai_compatible` adapter at Google's endpoint. Server error text is cleaned before it can reach a scorecard or trace. No new adapter, no new dependency; about 40 lines of code and 12 tests.

## MVP scope

In: R-001 to R-007, plus Q-B (refuse `openai_compatible` profiles with no key source). Out: a native Gemini adapter, retry or backoff, a compare command, any change to the prompt, golden questions, loop or checks.

## Decision log

| # | Decision | Why | Arbiter |
|---|---|---|---|
| D1 | `load_config` resolves the key. `ModelProfile` gains `api_key_env`. For the selected profile: both `api_key` and `api_key_env` set → refused (R-005); `openai_compatible` with neither → refused (Q-B); `api_key_env` set → the key is read from `os.environ`, and unset or empty is refused naming the variable and the profile (R-001). The key lives only in memory, on the returned profile's `api_key`. | R-002's acceptance test calls `load_config` and expects the key; one place for every key rule. | edge: resolved the ambiguity it raised by choosing `load_config` |
| D2 | Because `main()` calls `load_config` first, the check runs before any trace or scorecard for `ask` and `eval`. `init-data` is also checked: `harness --model gemini init-data` without the variable stops with the same message. `init-data` with the default profile is unaffected. | The spec left `init-data` to design (Q7). One code path is simpler than a second, key-free loader. | edge |
| D3 | The three key errors raise `ConfigError`, a subclass of `ValueError`, so R-005's "a `ValueError` names the profile" holds. `main()` catches `ConfigError` only, prints `harness: error: <message>` to stderr and returns 2. Unknown-profile and unknown-provider errors keep today's behaviour. | A missing key is the error every new user will hit; it should read as a message, not a traceback. Other errors are left alone to stay inside the spec. | edge: narrowed to the key errors, as it advised |
| D4 | One function, `safe_error_text(text, key)`, in `harness/models/__init__.py`: every occurrence of a non-empty key becomes `[key removed]`, then the text is cut to 300 characters. Used at the three places an adapter copies server or SDK text into `ModelUnavailable` (`openai_compatible_model.py:80`, `anthropic_model.py:43` and `:47`). The Anthropic adapter passes an empty key, so only the cut applies there. | R-004; second and third callers justify the shared function. | edge: **changes the `claude` profile's failure text**: an Anthropic error longer than 300 characters is now cut |
| D5 | The tool schemas are not changed in advance. Fallback, applied only if Google rejects the first real run: in `_function_spec` (`openai_compatible_model.py`), drop `additionalProperties` and send `{"type": "object", "properties": {}}` unchanged otherwise; Claude's strict schemas in `harness/tools.py` stay as they are. | Spec §5: fix on evidence, not on a guess. | inside |
| D6 | Tests set and clear the variable with pytest's `monkeypatch`, using the fake value `sk-test-SECRET`. No real key in any file. | R-006, contract I-6. | inside |
| D7 | `[models.gemini]`: `provider = "openai_compatible"`, `base_url = "https://generativelanguage.googleapis.com/v1beta/openai/"`, `model = "gemini-4-hydrogen"`, `api_key_env = "GEMINI_API_KEY"`, `max_tokens = 16000`, `recover_text_tool_calls = false`. | R-002, Q-A. | inside |

## How it works

```mermaid
flowchart TD
    A[harness --model gemini eval] --> B[load_config]
    B --> C{key settings}
    C -- both set --> E[ConfigError]
    C -- openai_compatible, neither --> E
    C -- api_key_env, variable unset or empty --> E
    C -- api_key_env, variable set --> D[profile.api_key = value, in memory only]
    C -- api_key only, or anthropic --> D2[profile unchanged]
    E --> F["main: 'harness: error: ...', exit 2, no file written"]
    D --> G[ask / run_evals as today]
    D2 --> G
    G --> H[adapter error text → safe_error_text → failure reason]
```

*Caption: every key rule is settled in `load_config`, before any trace or scorecard exists.*

Messages (no key value is ever printed):

- `Profile 'gemini' reads its API key from GEMINI_API_KEY, which is not set. Export it in your shell; do not put the key in harness.toml.`
- `Profile 'x' sets both api_key and api_key_env; keep one.`
- `Profile 'x' (openai_compatible) has no api_key or api_key_env; set one so no other provider's key is sent to its base_url.`

## Changes by layer

| File | Change |
|---|---|
| `harness/config.py` | `ConfigError(ValueError)`. `ModelProfile.api_key_env: str = ""`. New `_with_api_key(profile) -> ModelProfile` holding the three rules, called by `load_config` after the `--model-id` override. `public_profile` is unchanged: it lists its fields, so neither `api_key` nor `api_key_env` is recorded and the scorecard stays `schema_version` 1. |
| `harness/__main__.py` | `main()` wraps `load_config` in `try/except ConfigError` → one line on stderr, return 2. |
| `harness/models/__init__.py` | `safe_error_text(text, key)`. |
| `harness/models/openai_compatible_model.py` | Line 80 uses `safe_error_text(error.message, self.profile.api_key)`. |
| `harness/models/anthropic_model.py` | Lines 43 and 47 use `safe_error_text(..., "")`. |
| `harness.toml` | `[models.gemini]` per D7. |
| `README.md` | Gemini section: `export GEMINI_API_KEY=...` in the shell, one-question run first, then the full eval; `--model-id` if AI Studio shows another model name. |

All files stay under the code limits (`config.py` about 115 lines).

## Security, reliability, performance

- **Key at rest**: never. Not in `harness.toml`, tests, `.sdlc/` or scorecards (SC-001, I-6).
- **Key in output**: `public_profile` excludes it; `safe_error_text` removes it from server text; the three error messages name the variable, never the value (R-003, R-004).
- **Wrong-host leak**: closed by the "neither" rule (SC-003, Q-B).
- **Not covered**: a key echoed by a server in a transformed form (encoded, partial) is not caught by exact replacement; the 300-character cut limits it. A8 assumes Google does not echo keys.
- **Cost**: unchanged per run. `--repeat` multiplies paid calls; the run-count line already states the size first (SC-004).

## Testing

| Test | Covers |
|---|---|
| `load_config` with the variable set returns the key in memory; `--model-id` still overrides | R-001, R-002 |
| Variable unset, and empty: `ConfigError` naming variable and profile, key value absent from the message | R-001 |
| `main()` with the variable unset: exit 2, one line on stderr, no `runs/` or `evals/results/` file created | R-001, D3 |
| Both set → `ConfigError`; `openai_compatible` with neither → `ConfigError`; `local` and `claude` load as today | R-005, Q-B |
| The shipped `harness.toml` `gemini` profile has the D7 values and no `api_key` | R-002 |
| `safe_error_text`: key replaced everywhere, cut to 300, empty key leaves text alone | R-004 |
| Real adapter, client patched to raise `APIStatusError` whose text holds the key: scorecard, trace and captured console hold no key | R-003, R-004 |
| Passing scripted run with the variable set: scorecard and trace hold no key; `public_profile` fields unchanged | R-003 |

All offline. The first real check is the user's one-question run, which confirms assumptions A1–A8.

## Rollout

Local tool; no migration. Existing profiles are unaffected except D4's 300-character cut on Anthropic error text.

## Source control

| Repo | Branch | Base | Created at |
|---|---|---|---|
| data-agent-harness | feature/gemini-provider | main | 2026-12-06 |

## Stacks in scope

backend (Python, pytest).
