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
