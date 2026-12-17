# 0004: cannot_answer has no reason category for data that has not arrived yet

- **Status:** fixed on branch `fix/sample-run-issues` (2026-12-17): option 1: the three categories stay; step 7 of the system prompt and the `cannot_answer` description now say `outside_dates` covers dates for which no data has arrived yet.
- **Found:** 2026-12-16, sample-question run with a Claude subagent as the model (trace `runs/20261216-162931-what-was-net-revenue-in-emea-in-may-2026-q5.jsonl`).
- **Severity:** Low. The answer was right; only the label is imprecise. Reason categories are recorded in scorecards but not graded.
- **Decision:** the user asked for a ticket on 2026-12-16 ("Yes, write them up as tickets"). Nothing is built.

## Problem

`tools.REASON_CATEGORIES` (`harness/tools.py:23`) has three values: `not_in_data`, `outside_dates`, `out_of_scope`. The system prompt (`harness/loop.py:32`) describes the second as "about dates outside the data".

The question "What was net revenue in EMEA in May 2026?" was asked as of 2026-05-14. The first half of May is inside the as-of window, but no orders have arrived since 2026-04-30. The agent declined correctly and chose `outside_dates` as the nearest fit, noting that none of the three matches "inside the as-of window, but the data hasn't arrived yet".

Two readings of `outside_dates` now exist: before the data starts or after the as-of date (what cant-tell-answers designed for, golden question `revenue-dec-2025`), and inside the window with nothing loaded.

## Options

1. **Leave the categories as they are** and reword the prompt and tool text so `outside_dates` clearly covers "no data has arrived for those dates". Smallest change; still a prompt change.
2. **Add a fourth category**, for example `not_yet_arrived`. This changes the tool schema, the prompt, the scorecard's set of values and the cant-tell-answers golden data (GD cases list three categories).
3. **Do nothing.** The category is not graded, and the explanation carries the detail.

Recommendation: option 1, taken together with ticket 0003, since both concern how the harness talks about freshness.

## If this is built

- A golden question for this case (unanswerable, as of 2026-05-14, about May 2026) would pin the behaviour; today's two unanswerable questions cover a missing column and a date before the data starts.
- cant-tell-answers deferred "grading the reason category"; this ticket does not change that.
