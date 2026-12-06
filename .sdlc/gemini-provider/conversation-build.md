# Gemini provider - build log

## 2026-12-06 · T-001 (headless sandbox run)

- Seams: `load_config` (key rules, messages), `main()` in-process with `sys.argv` patched (exit code, stderr, files written), the shipped `harness.toml` text, `OpenAICompatibleSession.client.api_key` (no request made).
- Built test-first: `tests/test_api_key_env.py` (TC-001 to TC-008, TC-012, plus one test that a key is used untrimmed). Red: 12 failing before the rules existed (`DID NOT RAISE ConfigError`, `'' == 'sk-test-SECRET'`, `main()` returned 0 not 2); TC-005 and TC-008 were green from the start as guards on today's behaviour.
- Code: `ConfigError`, `ModelProfile.api_key_env`, `_with_api_key` in `harness/config.py`; `main()` catches `ConfigError` only; `[models.gemini]` in `harness.toml`; `.env` and `.env.*` in `.gitignore` (user-approved, not in tasks.md).
- P-2: `api_key = "sk-test-SECRET"` added to the `command_line` helpers in `tests/test_eval_cli.py` and `tests/test_eval_scorecard.py`; no assertion changed.
- Result: 103 passed. `tasks.md` status and ticks were left to the orchestrator (sandbox may only append here).
- Note: test-plan TC-012 says scorecard `complete`; the real field is `status == "complete"`, which the test asserts.
