# Code Review: Gemini provider

Date: 2026-12-06 · Branch: `feature/gemini-provider` (636b60f) vs `main` · Reviewer model: Opus 5.5 (independent sandbox; the build ran on another model) · Stack: backend (Python, pytest)

## TL;DR

- **Approve with comments.** I found no path by which the key reaches a file, the console, a trace or a scorecard today. The finding that matters most is a hardening one: a key with a trailing space or newline is kept "as given". Every run then fails with a misleading "Can't reach … Is the local server running?" message, and the exception chain carries the full key in an h11 error. Today that chain is always caught (F2).
- Counts: Critical 0 · Major 0 · Minor 3 · Nit 2.
- Nothing must change before the next phase. Recommended: F1 (`repr=False` on `api_key`) and F2 (refuse or strip a key with surrounding whitespace or non-ASCII characters) are one-line fixes, and each needs one test.

## Verdict: Approve with comments

## Summary

The diff is small and matches the design. `_with_api_key` holds all three key rules in one place (D1). `main()` catches `ConfigError` only (D3). `safe_error_text` replaces the key before it cuts the text and is used at the three places named in D4. The shipped `gemini` profile has exactly the D7 values. The tests are strong. They check the real adapter on a failed run (TC-010), check every output on a passing run (TC-012), and assert exact messages. All 114 tests pass offline. The findings are edge cases of the key rules, not breaks of R-001 to R-007.

## Findings

| # | Severity | Category | File | Line | Finding | Suggestion |
|---|----------|----------|------|------|---------|------------|
| 1 | Minor | Security hardening (SC-001, CWE-532) · Stack: backend | `harness/config.py` | 33 | `ModelProfile` uses the default dataclass `repr`, so `repr(profile)` and `repr(config)` now contain the real key. **Checked:** `ModelProfile(..., api_key='sk-…')` prints the key in full. No code path prints them today (see "Key paths" below). Scenario: someone later adds a `print(config)` while debugging, passes the profile to `trace.event(...)` (which serialises with `default=str`), or writes a pytest assert comparing two profiles. The key then goes to the console or a trace. | `api_key: str = field(default="", repr=False)`. Add one test: `FAKE_KEY not in repr(load_config(SHIPPED, "gemini"))`. |
| 2 | Minor | Correctness / robustness (R-001) · Stack: backend | `harness/config.py`; `tests/test_api_key_env.py` | 90-91; 50-52 | The key is kept "as given", and a test pins `" sk-test-SECRET\n"`. The comment's reason does not hold: an HTTP header value cannot end in whitespace. **Checked offline:** h11 refuses `Bearer k ` and `Bearer k\n` with `LocalProtocolError`, and its message contains the full header value. The SDK wraps that in `APIConnectionError` with the h11 error as its cause. The adapter then reports `Can't reach https://generativelanguage.googleapis.com/v1beta/openai/. Is the local server running?` for every run. Scenario: `export GEMINI_API_KEY="AIza… "` (a key pasted with a trailing space) turns the whole eval into failed rows that blame the network. The key also sits in the chained cause of `ModelUnavailable`. That chain is always caught in `loop.py:63`, but one `logging.exception` or uncaught re-raise would print it. A non-ASCII character in the key (for example a pasted smart quote) raises `UnicodeEncodeError` from the SDK's `_build_request`, which is outside both the SDK's and the adapter's handlers. The result is a traceback and an `incomplete` scorecard. The message gives only the character position, not the key (checked). | In `_with_api_key`, refuse a key that has surrounding whitespace or is not ASCII. Use a `ConfigError` that names the variable, never the value, for example "`GEMINI_API_KEY` has spaces or line breaks around it, or characters a key cannot have". Stripping is the other option. Replace the "as given" test with one for the refusal. |
| 3 | Minor | Correctness (D1 edge) · Stack: backend | `harness/config.py`; `harness/models/anthropic_model.py` | 86-91; 18, 44, 48 | `api_key_env` on an `anthropic` profile is enforced and read, then ignored. `AnthropicSession` builds `anthropic.Anthropic()` from `ANTHROPIC_API_KEY` or `ant auth`, and it passes `""` to `safe_error_text`. Scenario: `[models.sonnet] api_key_env = "CLAUDE_WORK_KEY"`. The harness refuses to start until that variable is set, then calls the API with whatever account `ANTHROPIC_API_KEY` belongs to, without saying so. The design's flowchart ("anthropic → profile unchanged") reads as if this case should not happen. A literal `api_key` on an anthropic profile was ignored before this feature too. | Refuse both `api_key` and `api_key_env` on `anthropic` profiles with a `ConfigError` ("takes its key from ANTHROPIC_API_KEY or `ant auth login`"). Alternatively, pass `api_key=profile.api_key or None` to `anthropic.Anthropic` and the key to `safe_error_text`. Either way, add a test. |
| 4 | Nit | Correctness (R-004 side effect) · Stack: backend | `harness/models/__init__.py` | 30-32 | `safe_error_text` also removes a literal `api_key`, so with the `local` profile (`api_key = "ollama"`) every "ollama" in a server's error text becomes `[key removed]`. Scenario: a local server error that says "run ollama pull qwen2.5:14b" becomes "run [key removed] pull qwen2.5:14b". Harmless but confusing. | Redact only keys read from `api_key_env`, or only keys of 8 or more characters. |
| 5 | Nit | Input validation · Stack: backend | `harness/config.py` | 77-88 | Odd values get odd errors. `api_key_env = "  "` gives "reads its API key from   , which is not set". `api_key_env = 1` gives a `TypeError` traceback from `os.environ`. `api_key = "   "` on an `openai_compatible` profile passes the Q-B rule and sends a blank Bearer header, which h11 refuses, and the user sees the misleading "Can't reach" message. | Treat a blank `api_key` as unset, and refuse a non-string or blank `api_key_env` with a `ConfigError`. |

### Severity Definitions
- **Critical**: Must fix before merging. Security issue, data loss risk, or broken functionality.
- **Major**: Should fix. Significant quality concern, missing test coverage, or performance risk.
- **Minor**: Nice to fix. Style issue, minor improvement, or documentation gap.
- **Nit**: Optional. Cosmetic or preference-based suggestion.

### Key paths checked (the user's first priority)

| Path | Result |
|---|---|
| `repr` / `__dict__` of `ModelProfile`, `Config` | `repr` includes the key (F1). Nothing prints or serialises them. The `ModelProfile(**{**profile.__dict__, …})` copies (`config.py:65`, `:91`) stay in memory. |
| Trace `run_start` | `public_profile` (named fields) and `limits.__dict__` only (`app.py:14-15`). TC-012 checks the trace text. |
| Scorecard | `setup.profile` is `public_profile`, pinned to `PROFILE_FIELDS` (TC-012). `failure_reason` and `summary.failure_reasons` are cleaned (TC-010). |
| Console | `evals.py` prints the profile name and model only. `RunResult` holds no profile. `run_failed` echoes the cleaned reason. TC-010 and TC-012 capture stdout and stderr. |
| `ConfigError` messages | Name the variable and the profile, never a value. The "both" message holds neither value (TC-003). |
| argparse | Never sees the key. |
| pytest output | Only `sk-test-SECRET`. Every test that selects `gemini` sets or clears the variable with `monkeypatch`, so a key exported in the user's shell is never read by the suite. |
| Unhandled tracebacks | Python prints no locals. The only chained message that holds the key is h11's, for a key with trailing whitespace (F2), and `loop.py:63` always catches it. |
| OpenAI SDK 3.65.0 | Debug logs (only with `OPENAI_LOG`) record the method, exception type name, status and request id, never headers (`_base_client.py:606`, `:1184-1230`). `APIStatusError.message` is `Error code: N - <server text>` and is cleaned. Request headers live on `error.request` and are never formatted. |
| Server echo in a transformed form | Not caught. Known and accepted. |

### Checked and fine

- **R-001 to R-007, Q-B, D1 to D7:** each is implemented as designed. `--model-id` is applied before `_with_api_key`, so `api_key_env` is kept (TC-001). An empty or whitespace-only variable is refused. Unselected profiles are not checked (TC-005). `init-data` with `gemini` needs the key (D2, accepted).
- **Readable-code limits** (AST pass over the changed files): `_with_api_key` is 17 lines, complexity about 6, nesting 2. `main` is 17 lines. The `OpenAICompatibleSession.step` change adds no branch. `config.py` is 114 lines. `safe_error_text` has three callers, so it is not needless indirection. Comments explain why and cite D-, R- and Q- ids. `ConfigError` is surfaced, not swallowed.
- **I-1, I-2, I-5, I-6:** only the two `command_line` helper lines changed in existing tests. Everything runs offline, no dependency was added, and the fake key is the only key in the diff. As the user's rule asks, I did not grep for a real key.
- **Architecture:** there is no `docs/architecture.md`. The README layer table is unchanged and still accurate. ADR 0001 holds: every `ConfigError` fires before the claim.

### [META] Meta-review

- **False negatives:** my first pass on the leak paths stopped at the harness's own strings. I then probed what the SDK does with bad key characters, offline with a mock transport, and that led to F2. Whether the SDK logs headers was checked in the installed source, not assumed.
- **False positives:** I dropped "unknown profile keeps its traceback", "`init-data` needs the key", "no request timeout" and "transformed echo". The user accepted all four. I also dropped the R-004 wording "the trace's `run_failed` event contains the status code": the reason is on `run_end` and in the `run_failed` summary, the test asserts this (`test_error_text.py:67-70`), and no information is lost.
- **Gaps:** I could not check Google's real error text (A8) or a run from the clean commit. Both are already recorded as accepted gaps in verify run 1.

## Coverage Assessment

### Requirements Coverage
| Requirement | Covered by Tests | Covered by Code | Gap |
|-------------|:----------------:|:---------------:|-----|
| R-001 | Yes | Yes | Whitespace or non-ASCII around a set key (F2). |
| R-002 | Yes | Yes | — |
| R-003 | Yes | Yes | `repr` not pinned (F1). |
| R-004 | Yes | Yes | — |
| R-005 | Yes | Yes | Anthropic profiles with a key setting (F3). |
| R-006 | Yes | Yes | — |
| R-007 | Yes | Yes | — |
| Q-B | Yes | Yes | A blank literal `api_key` passes (F5). |

### Test Plan Coverage
| Test Case | Has Test | Test Passes | Notes |
|-----------|:--------:|:-----------:|-------|
| TC-001 to TC-008 | Yes | Yes | TC-007 covers `eval`, `ask` and `init-data`. |
| TC-009, TC-010, TC-011 | Yes | Yes | TC-010 patches `Completions.create`, so the SDK's own message format is not exercised. |
| TC-012 | Yes | Yes | Checks the scorecard, trace, stdout and stderr for the key, `api_key` and the variable name. |
| TC-013 | Yes | Yes | — |
| TC-M01 | Manual | Passed once | By the user, from uncommitted code (accepted). |

## Verdict Rationale

There are no Critical or Major findings. The security floor does not apply: no key reaches code, logs or error messages on any reachable path. F1 to F3 are cheap hardening of edge cases, so the verdict is Approve, with comments.

## Hand-off to PR Plan

### Suggested PR Groupings

| Suggested PR | Rationale | Files (representative) | Related Tasks | Notes for Reviewer |
|--------------|-----------|------------------------|---------------|--------------------|
| Group A: Gemini profile with the key from the environment | One small concern, about 360 lines including tests | `harness/config.py`, `harness/__main__.py`, `harness/models/*.py`, `harness.toml`, `README.md`, `.gitignore`, `tests/test_api_key_env.py`, `tests/test_error_text.py` | T-001, T-002, T-003 | One PR. Read `_with_api_key` and `safe_error_text` first. |

### Cross-PR Concerns

- None (one PR).

### Files Out of Scope for PRs

- `evals/results/` (untracked, the user's own run output): not reviewed and not part of the diff.
