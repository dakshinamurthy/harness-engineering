# sql-lints: verify run-1

> 2026-12-15, on `feature/sql-lints` at `8d79545` (T-001 and T-002 done, tree clean before the run). `main` is `a72fbc7`. No model was called and no key was read.

## TL;DR

| Gate | Result | Evidence |
|---|---|---|
| CI green on the pushed commit | Not applicable: the project has no CI (`conventions.ci: none`) and nothing may be pushed. In its place the whole suite ran once on the commit: **983 passed** | [suite.txt](suite.txt) |
| App starts with the user's command | **Green**: `.venv/bin/python -m harness --help` exits 0 and lists `init-data`, `init-lake`, `ask`, `eval`, `compare` | [launch.log](launch.log) |
| Smoke flow | **Green**: 5 of 5 steps held | [smoke-output.txt](smoke-output.txt), steps in [smoke.sh](smoke.sh), helper [smoke_driver.py](smoke_driver.py) |

Not covered: a real-model run. It is the user's, and whether it is a merge condition is the user's decision at the merge (goal contract `verified_means`, Q-E).

## How it was run

- The app is a local command line, not a server, so "up" means the launch command answers `--help`. The venv is the main checkout's, called by its absolute path from this worktree.
- The smoke flow follows plan decision P-5: a short script calls the real `checks.lint_sql`, `metric_query.build_sql` and `Toolbox.run_sql` and prints what they return. Nothing test-only was added to the product.
- No step opens a model session. `init-lake` needs a config file to find the lake folder, so the script writes its own in a scratch folder outside the repo: one `local` profile pointing at `127.0.0.1:9` (nothing listens there) and a placeholder key. The project's `harness.toml` was not read or copied.
- The lake was built under the scratch folder only. `git status` after the run shows only this `verify/` folder.

## Smoke steps

| # | What is run | Check | Result |
|---|---|---|---|
| 1 | `lint_sql` on C-1, C-2, C-3, C-5, C-6, C-7 with the curated table names | Each equals the spec's "Required" column: none, none, none, status, status, fan-out | Held, 6 of 6 |
| 2 | `lint_sql` on the SQL `build_sql` builds for each of the 11 metrics in `metrics.toml`: plain, `every`, `compare`, `slice_by`, `where` (55 queries; each request first passed `check_request`) | No warning, except `all_orders`, which gives exactly the one status warning in all five forms (R-004) | Held, 11 of 11 |
| 3 | `lint_sql` on three pieces of broken SQL (`SELEC 1`, `SELECT FROM WHERE`, `SELECT (1`) | Exactly one `SQL lints were skipped: ...` warning each, no exception (F-3) | Held |
| 4 | `harness --model local init-lake --as-of 2026-05-14` into the scratch folder, then a `Toolbox` on that curated file as `tests/test_agent_as_of.py` builds it, then `toolbox.call("run_sql", ...)` with C-5, C-1 and C-7 | The JSON the model reads carries the status warning for C-5, no warning for C-1, the fan-out warning for C-7 (F-1, F-2) | Held |
| 5 | `git diff main -- harness/tools.py`; both sentences produced by this branch's `lint_sql` and by `main`'s (`git archive main harness` unpacked in the scratch folder), compared byte for byte | The diff is 0 bytes; the sentences are the same 415 bytes; no line of `harness/checks.py` holding sentence text differs from `main` | Held |

## What this run does and does not show

- `verified_means` 1 (suite green on the commit): shown, 983 passed on `8d79545`.
- `verified_means` 2 (`lint_sql` from the command line on the six cases and on each metric's built SQL gives the required result): shown by steps 1 and 2.
- `verified_means` 3 (the real-model run): **not run; it is the user's**, as is the decision whether it is a merge condition.
- The run shows which queries get which warning. It says nothing about how often a real model writes such queries, or what it does after reading a warning.
- Step 2 uses `region` as the slice for every metric (each metric allows it) and one date range, March to April 2026.
- Step 5 compares the sentences as the code returns them on the two queries of TC-015; `main`'s code was run from an unpacked copy in the scratch folder, not in the main checkout.

## Notes

- **Text with no statement.** A first run of step 3 also held an empty string as a fourth probe and marked it wrong: `lint_sql("")` returns `[]`, not a skip warning, because DuckDB parses empty text (and text holding only a comment) to a tree with no statements, without an error. That was the probe's mistake, not a failed gate: empty text is not broken SQL, R-007 speaks of a tree that "cannot be produced or read", and `run_sql` refuses such text before the lints run (`Send exactly one statement; got 0.`), so the model can never meet this. The probe was moved to "observed, not judged" lines in steps 3 and 4 and the flow was run again; [smoke-output.txt](smoke-output.txt) is the second run. No product code was changed. Left for review to weigh.
- `.sdlc/config.yaml` has no `verify:` section. The launch command and the ready check came from the user through the session that started this run; nothing was added to the config.
- The smoke test lives in this folder, as in `cant-tell-answers`, not under `tests/`: the task forbids changing tests, and the six cases and the metric SQL are already tests there (TC-006 to TC-014, TC-017).
- No production code and no test was changed. The only new files are this folder's.
- Arbiter (Sonnet): edge. The records match the evidence (it re-ran the six cases and the `tools.py` diff, and relied on `suite.txt` for the suite). SA-1 does not name a verify run, so the commit rests on the task brief relayed by the parent session. It judged the empty-text note honest and not a hidden red gate.
