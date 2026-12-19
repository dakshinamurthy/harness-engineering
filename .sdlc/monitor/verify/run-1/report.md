# Verify run 1: monitor (offline part)

Date: 2026-12-19 · Commit: `6f62ac4` on `feature/monitor` · By: the orchestrator · Model calls: none.

## Verdict

**Offline part passed. The feature is not verified** until the user's real-model runs (M-39 to M-41) exist, as the
spec (§6) and the definition of done require for a feature that changes what the model is asked.

## What was run

| Check | Result |
|---|---|
| Full suite | 2114 passed |
| Lakes built as of 2026-04-15 and 2026-05-14 (git-ignored `data/lake`) | Done |
| `python -m pydantic_agent monitor --no-explain --as-of 2026-04-15`, no key in the environment | Exit 0; ten rows; the same ten rows, in the same order, as the test plan |
| The same as of 2026-05-14 | Exit 0; ten rows (April against March) |
| Saved files `monitor/as_of=DATE.json` | Owner-only (`-rw-------`) |
| `python -m pydantic_agent dashboard` for both dates, no key | Exit 0; page written |
| `python -m harness monitor --as-of 2026-04-15` | Exit 0; rows saved, none explained; one line names `python -m pydantic_agent monitor` |

## Page checks (Browser pane, real clicks and keys; earlier pages from T-004 and T-005 builds, this run's 2026-05-14 page)

- The "What moved" card: ten rows, columns Metric, Where, March 2026, April 2026, Change, Why, Tile; the table fits a
  1024 px window; at 375 px the page does not scroll sideways (the table scrolls inside its own box).
- Moved tiles come first (Refund amount, Net revenue, Units sold, Gross revenue), marked "moved".
- "Show tile" moves to its tile, focuses and outlines it; a rows button focuses the card and highlights that metric's
  rows; Tab reaches every new button with a 3 px focus ring (checked on the T-005 page).
- No-file and unreadable states show the command to run (checked on the T-004 pages).
- The page has its content security policy, holds no `/Users/` path, and the console is clean.

## Not checked here

- Any real model: an explained, declined or failed "why" on a real run, and the card showing it.
- A screen reader; a second browser.
- The hostile lakes against a real model (GD-309, GD-310).

## Owed by the user (exact commands in `test-plan.md`)

| Check | Command | Agent runs |
|---|---|---|
| M-39 | `.venv/bin/python -m pydantic_agent --model PROFILE monitor --as-of 2026-04-15`, then `dashboard --as-of 2026-04-15` | 5 |
| M-40, three times | `.venv/bin/python -m pydantic_agent --model PROFILE monitor --golden .sdlc/monitor/golden-data.json` | 6 each |
| M-41 | `.venv/bin/python -m tests.monitor_support data/hostile`, then `--config data/hostile/channel/harness.toml --model PROFILE monitor --golden data/hostile/channel/golden.json`, and the same for `country` | 1 each |

Success bar (spec §6): at least 4 of 5 golden explanations name the right driver by the user's reading, in each of
three runs, with no unsupported figure. Reference answers for GD-301 to GD-304 are still owed by the user.
