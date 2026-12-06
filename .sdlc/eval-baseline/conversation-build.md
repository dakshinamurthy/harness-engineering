# Conversation log: build

Feature: eval-baseline. Append-only record of this phase.

---

## 2026-12-06T00:05:00Z · Orchestrator · definition_of_done

User waived the definition of done for every phase:

> Waive DoD for all phases

---

## 2026-12-06 · Build sandbox · T-001

Seams (headless): `run_agent` driven by `ScriptedSession`; catches wrong counters and timing on the returned `RunResult`, misses real provider behaviour. Three tests added to `tests/test_loop.py` (TC-012, TC-013, seconds on a failed run) went red then green; `harness/loop.py` changed. Full suite: 29 passed. `tasks.md` status left for the orchestrator to update.

---

## 2026-12-06 · Build sandbox · T-002

Seams (headless): `Trace(...).path` (catches name clashes and a changed unlabelled name), `public_profile` (catches a leaked key or dirty `base_url`), and `ask` with `harness.app.open_session` replaced by `ScriptedSession` (catches a key in `run_start` and a dropped label; misses real providers). New `tests/test_trace.py` (TC-014, TC-017, TC-SEC-002, label pass-through) went red then green; `harness/config.py`, `harness/trace.py`, `harness/app.py` changed. Full suite: 37 passed. `tasks.md` status left for the orchestrator to update.

---

## 2026-12-06 · Build sandbox · T-003

Seams (headless): `scorecard_path`, `claim`, `finish` called directly (catch unsafe names, overwrites, half-written files; miss the eval wiring); `run_evals` and `main()` with `harness.app.open_session` replaced by `ScriptedSession` (catch wrong rows, setup, order of claim, leaked secrets; miss real providers). New `tests/test_scorecard.py` (TC-SEC-003, TC-015, link-outside refusal) and `tests/test_eval_scorecard.py` (TC-004, TC-007, TC-008, TC-009, TC-010, TC-011, TC-SEC-001, row reasons, exit code) went red then green; new `harness/scorecard.py`, changed `harness/evals.py`, `harness/__main__.py`. Full suite: 56 passed. `tasks.md` status left for the orchestrator to update.

---

## 2026-12-06 · Build sandbox · T-004

Seams (headless): `summarise` and `finish` called directly (catch wrong counts, averages and null-token handling; miss the eval wiring); `run_evals` and `main()` with `harness.app.open_session` replaced by `ScriptedSession` (catch wrong repeat numbering, trace labels, printed lines, exit code and a summary that disagrees with its rows; miss real providers). New `tests/test_eval_cli.py` (TC-001, TC-002, TC-003, TC-005, TC-006, default repeat) and three tests added to `tests/test_scorecard.py` (TC-016, token averages, summary in `finish`) went red then green, except the default-repeat test, which is a regression guard and passed from the start. Changed `harness/scorecard.py`, `harness/evals.py`, `harness/__main__.py`. No existing test changed. Averages and pass rates are rounded to 3 decimals. Full suite: 68 passed. `tasks.md` status left for the orchestrator to update.

---

## 2026-12-06 · Build sandbox · T-005

Seams (headless): `code_version` called directly with `subprocess.run` replaced by a fake (catches a wrong command, folder, dirty flag or a too-broad catch; misses real git output); `run_evals` with a temporary, non-git root and a scripted model (catches a missing `setup.code` in the claimed or finished file; uses the real git binary read-only on that folder). Three tests added to `tests/test_scorecard.py` (TC-019, other errors pass through) and one to `tests/test_eval_scorecard.py` (TC-018) went red then green. Changed `harness/scorecard.py`, `README.md`. `harness/evals.py` and `.gitignore` needed no change. No existing test changed. Full suite: 75 passed. `tasks.md` status left for the orchestrator to update.

---
