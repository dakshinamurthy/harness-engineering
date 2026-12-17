# 0003: the empty-result warning points at spelling when the real cause is data that has not arrived

- **Status:** fixed on branch `fix/sample-run-issues` (2026-12-17): option 1 plus the straddle case: a request that starts after the last arrival day of the metric's table is refused with that day, and one that straddles it returns its rows with a warning that the period is incomplete; `harness/metric_data.py`.
- **Found:** 2026-12-16, sample-question run with a Claude subagent as the model (trace `runs/20261216-162931-what-was-net-revenue-in-emea-in-may-2026-q5.jsonl`).
- **Severity:** Low to Medium. The agent in this run recovered; a weaker model could follow the hint, retry spellings, and then report 0.
- **Decision:** the user asked for a ticket on 2026-12-16 ("Yes, write them up as tickets"). Nothing is built.

## Problem

Every empty result gets the same warning from `checks.check_result` (`harness/checks.py:47`):

> The query returned no rows. Check filters and value spellings (e.g. 'EMEA', 'DE').

For a period that lies inside the as-of window but after the last day orders arrived, the filters are spelled correctly and the cause is freshness. The curated file as of 2026-05-14 holds orders only up to 2026-04-30 (the `freshness` view says so), so `net_revenue` for EMEA from 2026-05-01 to 2026-05-14 is empty.

`metric_query._date_problem` (`harness/metric_query.py:203`) refuses dates before the first day of data and after the as-of date. It does not know the last arrival day of the metric's table, so this gap is not refused.

A related gap, from question 2 of the same run: the system prompt gives the as-of date but not the first day of data. An agent asking for a quarter-over-quarter change got null comparison columns with generic "null value(s)" warnings, and learned that the data starts on 2026-01-01 only from a later refusal.

## Evidence

- `query_metric` for 2026-05-01 to 2026-05-31: refused ("to ... is after the as-of date").
- `query_metric` for 2026-05-01 to 2026-05-14: 0 rows, with the spelling warning.
- The agent then read `freshness` and the order date range with `run_sql` before declining. 5 tool calls; the right outcome, by a longer road.

## Proposed fix

One or more of these, to choose in design:

1. In `query_metric`, when the requested period starts after the latest arrival day of the metric's table, return a refusal or a warning that says so: `No orders have arrived after 2026-04-30; the request starts on 2026-05-01.`
2. Make the empty-result warning for `query_metric` name both causes (spelling, and dates with no data).
3. State the first and last day of data in the system prompt, next to the as-of date. This changes the prompt, which a test pins and which affects every scorecard.

## Tests to add with the fix

- A metric request wholly after the last arrival day gets the freshness message, not the spelling hint.
- A request with a misspelled filter value still gets a message about the value (see ticket 0002).
- A request that straddles the last arrival day returns its rows and says the period is incomplete.
