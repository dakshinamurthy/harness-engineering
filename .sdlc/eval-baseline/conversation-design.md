# Conversation log: design

Feature: eval-baseline. Append-only record of this phase.

---

## 2026-12-06T00:05:00Z · Orchestrator · definition_of_done

User waived the definition of done for every phase:

> Waive DoD for all phases

---

## 2026-12-06 — phase_start
- user (verbatim): "Start design"
- Inputs read: feature-spec.md, prompt.md, golden-data.md, harness/{loop,evals,app,trace,__main__}.py. No docs/architecture.md or ADRs exist.

## 2026-12-06 — grill round 1 (asked)
Decided by orchestrator (moderate, clear from code), `autonomy_decision`:
- D1 RunResult gains seconds, rejected_answers, tool_errors, recovered_tool_calls; AgentRun counts on the result; run_agent times with time.monotonic (loop.py:31-51).
- D2 Trace name gains `-r<N>` via an optional label passed through ask (trace.py:16, app.py:11); `harness ask` names unchanged.
- D3 base_url is recorded without userinfo or query string (urllib.parse).
- D4 `--repeat` validated in __main__ before load of any model; exit code unchanged (R-010).
- D5 Scorecard carries schema_version 1 and started_at.
Asked the user: Q1 scorecard module, Q2 test seam, Q3 dirty flag with git commit, Q4 when a name clash is detected, Q5 remove api_key from traces now.

## 2026-12-06 — grill round 1 (answered)
- user (verbatim): "Accept all five"
- Q1 new harness/scorecard.py; Q2 monkeypatch harness.app.open_session; Q3 record commit and dirty; Q4 claim file name before the first run; Q5 remove api_key from traces via the shared public_profile function.
- technical-design.md written (decisions D1-D10), presented for approval.

## 2026-12-06 — approval
- user (verbatim): "Approve design"
- ADR 0001 written. Drift noted: D10 goes beyond spec §7a #9 / SC-001 (approved by user in Q5). Security skipped (exposure personal).
