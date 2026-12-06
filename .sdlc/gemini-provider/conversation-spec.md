# Conversation log: spec

## 2026-12-06 — phase_start
- user (verbatim): "U can use the hydrogen models. I am not on free tier. Use Bob to make the changes to the spec and design"
- DoD: "Waive for all phases"; scope: "Full pipeline".

## 2026-12-06 — spec sandbox (bob-spec, headless; no user interview)
- Read: bob-spec skill, manifest and references; `harness.toml`, `harness/config.py`, `harness/models/__init__.py`, `harness/models/openai_compatible_model.py`, `harness/app.py`, `harness/evals.py`, `harness/scorecard.py`, `harness/__main__.py`, `harness/loop.py`, `harness/tools.py`, `README.md`, `tests/test_config_and_evals.py`, `tests/test_trace.py`, eval-baseline `review-code.md`, `progress.yaml` (open items) and `feature-spec.md` (house style).
- Work type: Enhancement. AI-driven: yes (provider change only; prompt and golden data unchanged, pointer files written).
- Checked offline against the installed `openai` 3.65.0 (no network, no API call): a missing key raises `OpenAIError` when the session opens, after the trace file and the scorecard claim; with `OPENAI_API_KEY` set the SDK uses it silently; unknown tool-call fields (`extra_content`) survive `model_dump(exclude_none=True)`; default `max_retries` is 2; a timeout is an `APIConnectionError`.
- Wrote `feature-spec.md` (R-001..R-007, SC-001..SC-005, assumptions A1..A8), `prompt.md`, `golden-data.md`, `golden-data.json`.
- Decided under moderate autonomy (spec §12 Resolved, Q1..Q10): variable name `GEMINI_API_KEY`; empty counts as unset; both keys in one profile refused; error text gap closed with key removal and a 300-character cut (R-004); `api_key_env` not recorded; no tool-schema change before a smoke run.
- Left for the user: Q-A (default model id `gemini-4-hydrogen`), Q-B (refuse `openai_compatible` profiles with no key so `OPENAI_API_KEY` is never sent silently).
- Not done: no production code, no tests, no git, no network.

## 2026-12-06 — approval
- Asked Q-A (default model id) and Q-B (refuse keyless openai_compatible profiles), both with recommendation yes; goal contract proposed.
- user (verbatim): "Approve"
