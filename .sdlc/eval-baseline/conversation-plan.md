# Conversation log: plan

Feature: eval-baseline. Append-only record of this phase.

---

## 2026-12-06T00:05:00Z · Orchestrator · definition_of_done

User waived the definition of done for every phase:

> Waive DoD for all phases

---

## 2026-12-06 — phase_start (plan sandbox)
- Inputs read: feature-spec.md, technical-design.md (D1-D10), prompt.md, golden-data.md/json, .sdlc/config.yaml, progress.yaml, harness/{loop,evals,app,trace,config,__main__}.py, tests/. No security-review.md (security skipped, exposure personal); spec callouts SC-001..SC-004 used instead. BoB's shared templates/ folder is missing; the skill's own text was followed.
- No user interaction in the sandbox: the TL;DR check-ins and the breakdown approval go back to the orchestrator.

## 2026-12-06 — user-flows.md written
- 7 command-line flows (1 primary, 1 alternative, 3 error, 2 edge). Backend-only: no UI or Figma validation. Every R-001..R-012 has a flow.

## 2026-12-06 — autonomy_decision (moderate; gaps the design left open)
- P-1 An eval that selects no question (unknown --only id) stops with an error before the claim; no scorecard.
- P-2 Expected values for all selected questions are computed before the claim (the design diagram computes them inside the loop), so a missing warehouse leaves no claimed file.
- P-3 One line before the first run prints runs = questions x repeats, profile and model (SC-003; spec left it to design, design silent).
- E2E level = in-process harness.__main__.main() with a scripted model; no Playwright (no UI).
- Clash, bad path and unknown-id errors raise with a clear message, as config errors do today; no new handler in main.

## 2026-12-06 — test-plan.md written
- 23 cases: 4 E2E (CLI), 10 integration, 8 unit, 1 manual (real Claude baseline, after merge). 13 P0, 10 P1. Every R, D1-D10 and GD-001..005 cited.

## 2026-12-06 — tasks.md written
- 5 tasks: T-001 run measurements; T-002 trace label + public profile; T-003 eval writes a scorecard (tracer bullet, blocked by T-001, T-002); T-004 --repeat, summary, exit code (blocked by T-003); T-005 code version + README (blocked by T-003). 22 automated cases, each in exactly one task.

## 2026-12-06 — drift and open questions returned to the orchestrator
- Drift: design lists a .gitignore change but evals/ is already not ignored; design does not decide SC-003 (run-count print, upper bound) or SC-004 (note that only the headline number is graded); HHMM names plus claim-first mean a same-minute rerun, or a rerun after a crash, is refused until the minute passes or the file is removed.
- Open for the user: upper bound on --repeat; a "graded on headline number only" note in the scorecard; accept the same-minute refusal or add seconds to the name; confirm P-1..P-3.

## 2026-12-06 — approval
- Orchestrator asked Q1 seconds in file name, Q2 graded_on field, Q3 no --repeat bound; presented P-1..P-3.
- user (verbatim): "Accept and approve"
- Amendments A1-A5 appended to technical-design.md, tasks.md and test-plan.md.
