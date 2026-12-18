# Verify run 2: dashboard-tile

> Run by the orchestrator on 2026-12-18 on commit `e6ca94a`, after the code review's fix round, on the user's "continue". No model was called and no key was set.

## TL;DR

The same gates as run 1, on the final code. All that the orchestrator can check are green. The user's two checks (M-10, M-11) are still open.

| Gate | Result | Evidence |
|---|---|---|
| CI | Not applicable: the project has no CI. In its place, the whole suite: **1594 passed**, run by the orchestrator on the fix round's code | `progress.yaml` |
| The command works with no key | **Green.** `python -m pydantic_agent dashboard` for 2026-05-14 and 2026-04-30 each wrote a page and exited 0; `python -m harness dashboard` exits 0 | this report |
| The page in a real browser | **Green for what changed since run 1**; the run 1 checks were not all repeated | the table below |
| The user names the biggest mover in under a minute | **Not done: the user's check (M-11)** | |

Both real pages: 11 tiles, none failed, policy hashes recompute to the ones in the policy, no `/Users/` path.

## Checked in the browser after the fix round

On a scratch project's page as of 2026-04-30, built with a month-to-date and a quarter-to-date tile:

| What | Seen |
|---|---|
| RA-2, month end | "Completed orders, month to date": 1 to 30 April 2026 against "1 to 31 March 2026" |
| RA-2, not a quarter end | "Active customers, quarter to date": 1 to 30 April against "1 to 30 January 2026" |
| V-1 | That tile's pop-up labels each query and each result table "The period: 1 to 30 April 2026" and "The comparison: 1 to 30 January 2026"; the request shows the comparison's dates |
| V-2 | The definition line sits just above its card and covers nothing |
| Console | Empty |

## Still open

- M-10 (a second browser) and M-11 (the reading test): the user's.
- Copy query on a two-query tile also copies the two label lines; asked once, not decided, left as built.
- The full keyboard path from a fresh page, greyscale, and review suspicion S-2 were not run.

## Merging

The committed trees of `main` and `feature/dashboard-tile` merge without conflict (`git merge-tree`, exit 0). The main checkout has an uncommitted one-line change to `README.md`, which the branch also changes, so git will refuse to merge there until that change is committed or set aside.
