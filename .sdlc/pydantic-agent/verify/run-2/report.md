# Verify run 2: pydantic-agent

> Run by the orchestrator on 2026-12-17 after the review fix round, on the code of commit `7f862e6` plus the README-only change for review finding 4. Asked for by the user ("Merge it after the fixes are committed").

## TL;DR

All gates are green, as in run 1. No model was called.

| Gate | Result | Evidence |
|---|---|---|
| CI | Not applicable: the project has no CI. In its place, the whole suite: **1270 passed**, run by the orchestrator | `progress.yaml` |
| App up | **Green.** `python -m pydantic_agent --help` exits 0 | `help.txt` |
| Smoke flow | **Green, 7 of 7 steps**, the same steps as run 1 | the files in this folder |

## Smoke flow

Run in a fresh scratch project folder with the `local` profile pointed at `http://127.0.0.1:9/v1`, a port nothing listens on. Nothing was written to the repo's `runs/` or `evals/results/`.

| # | Step | Result |
|---|---|---|
| 1 | `init-lake`, then with `--as-of 2026-04-30` | Exit 0 twice (`init-lake.txt`) |
| 2 | `python -m pydantic_agent --model local eval --repeat 2` | Exit 1; 16 rows, all failed, `setup.agent` `pydantic_agent`, reason `Can't reach http://127.0.0.1:9/v1. Is the local server running?` (`eval-pydantic.txt`) |
| 3 | `python -m harness --model local eval --repeat 2` | Exit 1; 16 failed rows, the same reason (`eval-harness.txt`) |
| 4 | `python -m harness compare` on the two scorecards | Exit 0, `agent differs: harness → pydantic_agent` (`compare.txt`) |
| 5 | `python -m pydantic_agent --model local ask "..."` | Exit 1, a failed run, no traceback (`ask.txt`) |
| 6 | Tracebacks and escape characters in the captured output | None |
| 7 | `~/.cache/pydantic-ai` afterwards | Does not exist |

## Not covered

- A real model: that run is the user's.
- The connection may have been refused by the command sandbox before the closed port; either way the agent saw a connection error.
