# Design conversation: dashboard-tile

Grill of 2026-12-18. Questions were put in three rounds, each with a recommended answer; the user's answers are verbatim. Research was done by a read-only subagent and spot-checked by the orchestrator (the part-month refusal, the dispatch of `compare` before `load_config`, and three real requests against the lake as of 2026-05-14).

## Round 1

| # | Question | Recommended | The user's answer |
|---|---|---|---|
| Q1 | To-date tiles need two metric requests per tile, with the percent worked out by the dashboard. Do it that way? | Yes | "Yes, two requests (Recommended)" |
| Q2 | Should tiles switched off in `dashboard.toml` still be computed, hidden, so a switch shows them at once? | Yes | "Yes, compute and hide (Recommended)" |
| Q3 | Build the two tile amendments (rates in points, info icon) now or with the monitor? | Both now | "Both now (Recommended)" |
| Q4 | A `dashboard.toml` that is not valid TOML: follow the project's exit code 2 and correct the spec? | Yes | "Yes, exit 2 (Recommended)" |

## Round 2

| # | Question | Recommended | The user's answer |
|---|---|---|---|
| Q5 | Which day does the header's "data last arrived" show? | The orders' day | "The orders' day (Recommended)" |
| Q6 | What does a fixed-date tile compare with? | Only whole months or quarters | "Only whole months or quarters (Recommended)" |
| Q7 | Where do built pages go? | `dashboards/`, ignored by git | "dashboards/, ignored by git (Recommended)" |
| Q8 | How is a switch flipped on the page kept? | Paste the shown lines | "Paste the shown lines (Recommended)" |

## Round 3

| # | Question | Recommended | The user's answer |
|---|---|---|---|
| Q9 | At most 50 tiles; the pop-up shows the first 20 rows. Agreed? | Yes | "Yes, 50 tiles and 20 rows (Recommended)" |
| Q10 | May `sql_runner.py` and `metric_data.py` change, with `__main__.py`, `config.py`, `.gitignore` and `README.md`? | Yes, all six | "Yes, all six (Recommended)" |
| Q11 | The remaining decisions (plain Python with escaping and no new package; styles and script in two source files; a strict policy against outside loads; titles from metric names; a "no rows" state; file name only) are recorded as decided. Shared understanding? | Yes | "Yes, write the design (Recommended)" |

## Spec change approved in the grill

R-003: a `dashboard.toml` that is not valid TOML exits 2, not 1 (Q4).
