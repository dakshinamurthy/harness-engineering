# Verify run 1: pydantic-agent

> Run by the orchestrator on 2026-12-17 at commit `2e3d23b` (branch `feature/pydantic-agent`, clean tree). Asked for by the user ("Yes").

## TL;DR

All gates are green. The suite passes, the second version's command starts, and with no model reachable it fails every run cleanly: a complete scorecard, exit code 1, no traceback. No model was called.

| Gate | Result | Evidence |
|---|---|---|
| CI | Not applicable: the project has no CI and nothing is pushed. In its place, the whole suite: **1259 passed**, run by the orchestrator on `2e3d23b` | the T-005 checkpoint; `progress.yaml` |
| App up | **Green.** `python -m pydantic_agent --help` exits 0 and prints `usage: pydantic_agent` | `help.txt` |
| Smoke flow | **Green, 7 of 7 steps** | below |

## Smoke flow

Run in a scratch project folder, with the worktree on `PYTHONPATH`. The folder held copies of `harness.toml`, `metrics.toml` and `evals/golden.toml`. One line of the copied `harness.toml` was changed: the `local` profile's address, from Ollama's port to `http://127.0.0.1:9/v1`, a port nothing listens on. That made sure no model server could answer, whatever runs on this machine. Nothing was written to the repo's `runs/` or `evals/results/`.

| # | Step | Expected | Result |
|---|---|---|---|
| 1 | `python -m pydantic_agent --model local init-lake`, then with `--as-of 2026-04-30` | Two curated files, exit 0, no model call | Held (`init-lake.txt`) |
| 2 | `python -m pydantic_agent --model local eval --repeat 2` | Exit 1; a complete scorecard of 16 failed rows; `setup.agent` is `pydantic_agent` | Held: 16 rows, 16 failed, each with the reason `Can't reach http://127.0.0.1:9/v1. Is the local server running?` (`eval-pydantic.txt`) |
| 3 | `python -m harness --model local eval --repeat 2` | The same, with `setup.agent` `harness` | Held: 16 failed rows, the same reason text (`eval-harness.txt`) |
| 4 | `python -m harness compare <harness scorecard> <pydantic_agent scorecard>` | A comparison, with a notice that the agent differs | Held: exit 0, `agent differs: harness → pydantic_agent` (`compare.txt`). `compare` refuses an incomplete scorecard, so both are complete |
| 5 | `python -m pydantic_agent --model local ask "What was total net revenue in EMEA in March 2026?"` | Exit 1, a failed run with a reason, no traceback | Held; it also printed the `setting_ignored` line for `recover_text_tool_calls` (`ask.txt`) |
| 6 | No traceback and no escape character in any captured output | None | Held |
| 7 | `~/.cache/pydantic-ai` after these command-line runs (the first runs of the framework outside pytest in this project) | Does not exist | Held: the banner and version check stayed off |

## Not covered

- **A real model.** Nothing here shows that Gemini's endpoint or a local server accepts what the framework sends (forced tool call, `strict` on four tools, `max_completion_tokens`). That run is the user's.
- **Why the connection failed.** The command sandbox may have refused the connection before the closed port did. Either way the agent saw a connection error, which is what the step tests.
- **The unchanged `harness.toml`.** The repo's own file, with Ollama's port, was not used, so that a running Ollama could not be called by accident.
