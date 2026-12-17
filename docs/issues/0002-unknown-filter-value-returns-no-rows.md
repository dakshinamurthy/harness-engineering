# 0002: query_metric accepts a filter value that does not exist and returns no rows

- **Status:** fixed on branch `fix/sample-run-issues` (2026-12-17): `query_metric` refuses a `where` value its slice does not hold, in one line that lists the valid values (every slice checked; at most 20 listed, then "and N more"); `harness/metric_data.py`.
- **Found:** 2026-12-16, sample-question run with a Claude subagent as the model (trace `runs/20261216-162931-why-did-net-revenue-in-the-americas-rise-q4.jsonl`).
- **Severity:** Medium. A wrong spelling costs the agent turns, and a weaker model may report the empty result as zero or give up.
- **Decision:** the user asked for a ticket on 2026-12-16 ("Yes, write them up as tickets"). Nothing is built.

## Problem

`metric_query._name_problem` (`harness/metric_query.py:192`) checks that each key in `where` is a slice the metric allows. It does not check the values. A request with `where: {region: "Americas"}` is accepted, and because the region is stored as `AMER` it returns zero rows.

The only hint the model gets is the generic empty-result warning from `checks.check_result` (`harness/checks.py:47`), which names 'EMEA' and 'DE' as examples. Neither the system prompt nor the tool text lists the values a slice can take.

## Evidence

Question: "Why did net revenue in the Americas rise in March 2026?"

- Four `query_metric` calls with `region: "Americas"` each returned 0 rows.
- The agent then wrote `SELECT region, country, COUNT(*) FROM dim_customer GROUP BY ...` with `run_sql` to find the spelling, and repeated the four calls with `AMER`.
- 14 tool calls in all; about 5 would have done with a known spelling.

## Proposed fix

Refuse a `where` value that the slice does not hold, in the same style as the other refusals: one line naming what is allowed, for example `region has no value 'Americas'. Values: AMER, APAC, EMEA.` This needs one distinct-values lookup per slice on the curated file (the slices are small: region, country, segment, channel).

To decide in design: whether the check runs for every slice or only low-cardinality ones, and whether a value list is also added to the tool description (that changes what the model sees, so scorecards before and after are not directly comparable).

## Tests to add with the fix

- A request with an unknown value for each slice is refused in one line that lists the valid values.
- A list of values with one unknown member is refused and names that member.
- Every golden question's expected request still runs unchanged.
