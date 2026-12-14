# cant-tell-answers: verify run-1

> 2026-12-14, on `feature/cant-tell-answers` at `4e04e33` (T-001..T-004 done, tree clean before the run). No model was called and no key was read.

## TL;DR

| Gate | Result | Evidence |
|---|---|---|
| CI green on the pushed commit | Not applicable: the project has no CI (`conventions.ci: none`) and no remote. Nothing was pushed. In its place the whole suite ran once on the commit: **935 passed** | [suite.txt](suite.txt) |
| App starts with the user's command | **Green**: `.venv/bin/python -m harness --help` exits 0 and lists `init-data`, `init-lake`, `ask`, `eval`, `compare` | [launch.log](launch.log) |
| Smoke flow | **Green**: 8 of 8 steps held | [smoke-output.txt](smoke-output.txt), steps in [smoke.sh](smoke.sh) |

Not covered: the real-model eval at `--repeat 3`, which is the user's run (goal contract, `verified_means`).

## How it was run

- The app is a local command line, not a server, so "up" means the launch command answers `--help`. The venv is the main checkout's, called by its absolute path from this worktree.
- The smoke flow ran in a scratch folder outside the repo with its own `harness.toml`: one `local` profile pointing at `127.0.0.1:9` (nothing listens there), a placeholder key, and retries off. The project's `harness.toml` was not copied, so no key of the user's was touched. `metrics.toml` and `evals/golden.toml` were copied in unchanged.
- Steps that need a model finishing a run use the tests' own scripted model (`ScriptedSession`, `right_answer`, `wrong_answer`, `decline`, `cant_tell`) through [smoke_driver.py](smoke_driver.py), which swaps `harness.app.open_session` and then calls the real `harness` command line.
- Scorecards, traces and the lake were written under the scratch folder only. `git status` after the run shows only this `verify/` folder.

## Smoke steps

| # | The user does | Check | Result |
|---|---|---|---|
| 0 | `harness --model local init-lake --as-of 2026-04-30`, then `--as-of 2026-05-14` (setup) | Both curated files written, exit 0 | Held |
| 1 | Loads `evals/golden.toml` with no key set | 8 questions, 2 unanswerable (`emea-profit-march`, `revenue-dec-2025`); the six expected values equal the ones the main checkout (`899603d`) computes on the same lake | Held: "SAME six values" |
| 2 | `harness ask "What was profit in EMEA in March 2026?" --as-of 2026-05-14` (scripted model declines) | Prints `Can't tell (not_in_data): … As of 2026-05-14.`, exit 0 | Held |
| 3 | `harness --model local eval --only emea-profit-march` with no model server | A complete scorecard; the row is `failed` with "Can't reach …"; the counts line prints; exit 1 | Held |
| 4 | `harness eval` over the eight golden questions, scripted, twice | 8/8 passed; `Outcomes: correct 6, wrong_number 0, declined_rightly 2, declined_wrongly 0, failed 0`; exit 0 | Held, both times |
| 5 | `harness eval --repeat 3` over `emea-march` and `emea-profit-march`, scripted with one run of each kind | `Outcomes: correct 1, wrong_number 2, declined_rightly 1, declined_wrongly 1, failed 1`; exit 1 | Held |
| 6 | Opens the four scorecards | Each has `status: complete`, `schema_version: 1`, `graded_on: outcome`, all five counts overall and per question; `reason_category` is `not_in_data` or empty; the word `explanation` and the model's sentences are absent | Held |
| 7 | `harness compare A B` (two new), then `harness compare pre-feature.json A` | First: the table, 8/8 on both sides, exit 0. Second: `harness: error: the two scorecards were graded differently (graded_on: headline_value vs outcome)`, exit 2 | Held |
| 8 | `harness --model local eval --questions both.toml` (`emea-march` given `unanswerable = true` as well as its expected value) | One line on stderr naming the question, nothing on stdout, exit 1, scorecard count unchanged (4 before, 4 after) | Held |

## What this run does and does not show

- `verified_means` 1 (suite green on the commit): shown, 935 passed on `4e04e33`.
- `verified_means` 2 (eight questions load, two unanswerable, six expected values unchanged, no model): shown by step 1.
- `verified_means` 3 (a scripted eval writes a scorecard holding all five outcome counts): shown by steps 5 and 6.
- `verified_means` 4 (a real-model eval at `--repeat 3`): **not run; it is the user's**.
- The pre-feature scorecard in step 7 is hand-made from a new one, the way `tests/test_scorecard_outcomes.py` makes it. A real pre-feature scorecard from `evals/results/` was not used because that folder is not opened from a sandbox.
- The scripted model shows the harness's handling of each finish. It says nothing about how often a real model declines rightly or wrongly.
- Step 3 used a closed port in a scratch config, not the project's `local` profile, so that no local model server could be reached by accident.

## Notes

- `.sdlc/config.yaml` has no `verify:` section. The launch command and the ready check came from the user through the session that started this run; nothing was added to the config.
- Main has moved to `899603d` since the branch was cut from `b3ff929`. Step 1 compared expected values against main as it is now.
- Step 4's second run is piped through `tail`, so its printed `exit 0` is `tail`'s; that run's own lines say 8/8 passed with the same counts.
- Arbiter (Sonnet): edge. The records match the evidence; SA-1 does not name a verify run, so the commit rests on the task brief relayed by the parent session.
- No production code and no test was changed. The only new files are this folder's.
