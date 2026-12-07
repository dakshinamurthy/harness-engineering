# Conversation log: spec

## 2026-12-07 — phase_start
- Feature 1 of 4 chosen by the user; order "Compare, explanation, lints, Claude Code (Recommended)".
- Definition of done: user asked the orchestrator to propose one, then approved it: "Yes, use it" (.sdlc/definition-of-done.yaml).

## 2026-12-07 — spec written (sandbox, moderate autonomy)
- Read: harness/scorecard.py, evals.py, __main__.py, config.py, README.md, docs/adr/0001, tests/test_scorecard.py, tests/test_eval_cli.py, the committed example scorecard in .sdlc/eval-baseline/verify/run-1/. Not opened: evals/results/, runs/. No environment variable read, no model call, no git.
- Work type: enhancement (new command over the existing scorecard format). AI-driven: no; no prompt.md or golden data.
- Wrote feature-spec.md: R-001..R-009, impact table with file:line citations, out-of-scope and deferred lists, 2 Low security callouts (SC-001 terminal escape characters in printed scorecard text, SC-002 malformed or wrong file).
- Finding: main() calls load_config before dispatch (harness/__main__.py:54), so today no command runs without a usable profile and key. R-006 requires compare to be dispatched before it.
- Finding: the setup does not record tolerance or question wording; rows do record `expected`. A differing `expected` is refused as "graded differently" (R-005 f); the rest is a stated limit.
- Finding: the summary has no per-question failure reasons; compare takes them from runs[] (R-008).
- Decided without the user (resolved table Q1-Q14): k/N on both sides plus percentage points; no verdict words; profile/model differences shown; limits, repeat, commit, dirty as notices; question_ids (as sets), graded_on, schema_version other than 1 refused with exit 2; null averages as n/a; paths only.
- Left for the user, non-blocking, with recommended answers: Q-A exit 0 whenever a comparison is printed (no gating yet); Q-B plain text only, no --json.
- BoB's shared templates/ folder is missing; followed the skill text and the gemini-provider spec's house style. Checkpoints were not asked (sandbox run; the orchestrator presents the spec for approval).

## 2026-12-07 — approval
- Asked Q-A (exit 0 on a printed comparison) and Q-B (plain text only), both recommended yes; goal contract with standing approvals proposed.
- user (verbatim): "Yes, approve both"
