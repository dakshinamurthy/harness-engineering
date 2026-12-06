# Gemini provider - build log

## 2026-12-06 · T-001 (headless sandbox run)

- Seams: `load_config` (key rules, messages), `main()` in-process with `sys.argv` patched (exit code, stderr, files written), the shipped `harness.toml` text, `OpenAICompatibleSession.client.api_key` (no request made).
- Built test-first: `tests/test_api_key_env.py` (TC-001 to TC-008, TC-012, plus one test that a key is used untrimmed). Red: 12 failing before the rules existed (`DID NOT RAISE ConfigError`, `'' == 'sk-test-SECRET'`, `main()` returned 0 not 2); TC-005 and TC-008 were green from the start as guards on today's behaviour.
- Code: `ConfigError`, `ModelProfile.api_key_env`, `_with_api_key` in `harness/config.py`; `main()` catches `ConfigError` only; `[models.gemini]` in `harness.toml`; `.env` and `.env.*` in `.gitignore` (user-approved, not in tasks.md).
- P-2: `api_key = "sk-test-SECRET"` added to the `command_line` helpers in `tests/test_eval_cli.py` and `tests/test_eval_scorecard.py`; no assertion changed.
- Result: 103 passed. `tasks.md` status and ticks were left to the orchestrator (sandbox may only append here).
- Note: test-plan TC-012 says scorecard `complete`; the real field is `status == "complete"`, which the test asserts.

## 2026-12-06 · T-002 (headless sandbox run)

- Seams: `safe_error_text` (pure function), `main()` in-process over the real OpenAI-compatible adapter with `Completions.create` patched to raise `openai.APIStatusError` (scorecard, trace, console), `AnthropicSession.step()` with `Messages.create` patched (message text).
- Built test-first: `tests/test_error_text.py` (TC-009, TC-010, TC-011). Red: 8 failing before the function existed (the unit cases on the missing `safe_error_text`; TC-010 on the key in `failure_reason`; TC-011 on a 2,000-character Anthropic message kept whole). The short-message and "No Anthropic credentials" cases were green from the start as guards.
- Code: `safe_error_text` in `harness/models/__init__.py` (replace, then cut to 300); used once in `openai_compatible_model.py` and twice in `anthropic_model.py` (empty key).
- No existing test line changed. `tasks.md` status and ticks left to the orchestrator.
- Result: 113 passed.
- Note: test-plan TC-010 says the trace's `run_failed` line holds the reason; in the code the reason is on the `run_end` line (`run_failed` passes it only as the console summary), so the test checks `run_end` and the whole trace file for the key. The second key in TC-010's message lies across character 300, so its marker is cut short; the test asserts the exact text instead of "two markers".

## 2026-12-06 · T-003 (headless sandbox run)

- Seam: the `README.md` text, read by one test.
- Built test-first: TC-013 `test_readme_shows_how_to_run_gemini_and_holds_no_key` in `tests/test_api_key_env.py` (plus `import re`). Red: failed on the missing `read -s GEMINI_API_KEY && export GEMINI_API_KEY` line.
- README: intro names Gemini as a third option and lists the profiles (`claude`, `sonnet`, `local`, `gemini`); a Gemini block between the local-model and evals blocks with the key line, the one-question run, the full eval (15 paid runs), `--model-id <name>`, the missing-key line and the facts from the user's first run. No price or rate limit.
- Differs from tasks.md: the key is set with `read -s ... && export` (not `export GEMINI_API_KEY=...`), as the orchestrator instructed, so it stays out of shell history. The key-shape check is three patterns (`AIza…`, `AQ.…`, `sk-` + 10 characters).
- No production code or existing assertion changed. TC-M01 was already run by the user; nothing was run against a model. `tasks.md` status and ticks left to the orchestrator.
- Result: 114 passed.
