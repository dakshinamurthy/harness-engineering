# Review phase log: compare

## 2026-12-07, independent review (Opus 5.5 sandbox)

- **Read:** feature-spec, technical-design (D1-D6 and A1), user-flows (P-1 to P-7), test-plan, tasks, goal-contract, definition-of-done, verify run 1 and progress, plus the diff `main...feature/compare` (28d8ed9) for `harness`, `tests` and `README.md`. There is no security review: you skipped it.
- **Ran:** `pytest -q` (211 passed; 86 of them are compare tests), an AST pass for the code limits, and `harness compare` on about 20 scorecards built under `$TMPDIR` (with the real writer, then edited by hand where a case needed it) and on the eval-baseline scorecard. There was no model call, no server, no environment read and no `evals/results/` or `runs/`. No code or tests were changed.
- **Verdict:** Approve with comments. Critical 0 · Major 0 · Minor 4 · Nit 3.
  - F1: exact equality on `expected` (P-3) refuses `399970.56` against `399970.5600000001`, and the baseline already stores the second value.
  - F2: rounding prints `1.1 1.1 +0.1` and `8,654 8,656 +1`.
  - F3: token averages over different numbers of runs, with no count shown.
  - F4: hostile files (huge integers, deep nesting, NaN or Infinity, passed > total) give tracebacks or meaningless figures.
  - Nits: failure-reason counts with unequal repeats, the wording when a question has no runs and duplicate ids, and stale docstrings.
- **Definition of done, `features.compare`:** all three items are met. `phases.review` is waiting for your decision on F1 to F4.
- **Report:** `.sdlc/compare/review-code.md`.

## 2026-12-07 — review checkpoint
- Arbiter: fixes b, d, e, g inside; f edge; h inside (listed); a (P-3) and c (D3) outside.
- Asked Q1 (isclose), Q2 (usage count), Q3 (leave summary-vs-runs), each with a recommendation.
- user (verbatim): "Agree". Design amendments A2 and A3 recorded.
