# Verify run 1 — eval-baseline

Date: 2026-12-06 · Commit: 178a4de plus an uncommitted fix to `harness/checks.py` (Decimal evidence) · Verified: **no** (see gates)

## TL;DR

The smoke flow passed on the "model unavailable" path. There is no CI, and no run against a real model, so the build is not verified in BoB's sense until the user accepts those two gaps.

| Gate | Result | Evidence |
|---|---|---|
| CI green | None exists (`conventions.ci: none`, no remote). Local suite: 76 passed. | pytest output in the session |
| App starts | Not applicable: a command-line tool with no server. Command used: `.venv/bin/python -m harness`, from README.md, not supplied by the user for this run. | smoke-output.txt |
| Smoke flow | Passed, 6 of 6 checks | smoke-output.txt, scorecard.json |

## Smoke flow

Command: `.venv/bin/python -m harness --model local eval --repeat 2`, with no model server running. No paid API was called.

| # | Check | Result |
|---|---|---|
| 1 | First line states the run count, profile and model | `10 runs (5 questions x 2) with local (qwen2.5:14b)` |
| 2 | Every failed run becomes a row and the eval finishes | 10 FAIL lines, each with its repeat number and reason; exit code 1 |
| 3 | A complete scorecard is written and its path printed | `status: complete`, `schema_version: 1`, 10 rows, summary 0/10, failure reason counted 10 times, null token averages |
| 4 | Setup record | public profile, limits, repeat 2, 5 question ids, `graded_on`, commit `178a4de…`, `dirty: true` (correct: the Decimal fix was uncommitted) |
| 5 | No secret | no `api_key` field or value in the scorecard or in a trace's `run_start` |
| 6 | Traces don't collide | 10 trace files, names ending `-r1` / `-r2` |

Also checked: `--repeat 0` is refused by the parser (exit 2, nothing run); `--only nope` stops with "No question with id 'nope' … nothing was run" and writes no file.

## Not covered

- No run against a real model: answered runs, token counts and pass rates above 0 are covered only by scripted tests.
- `--only nope` ends in a Python traceback, not a one-line error.
- `expected` is stored unrounded (e.g. `399970.5600000001`).

The smoke scorecard was moved from `evals/results/` to this folder so the results folder holds only real baselines.
