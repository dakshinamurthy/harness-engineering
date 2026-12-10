# Golden data: metric-layer

Reference outputs accepted by the user on 2026-12-09 (Q-9: today's values plus 816,112.09). Graded by headline number, as `evals/golden.toml` does today.

| ID | Category | Question | As of | Expected request | Expected | Tolerance |
|---|---|---|---|---|---|---|
| GD-001 | happy | Total net revenue in EMEA in March 2026 | 2026-05-14 | net_revenue, where region=EMEA, 2026-03 | 399,970.56 | 1 % |
| GD-002 | happy | Percent change of EMEA net revenue Feb to Mar 2026 | 2026-05-14 | net_revenue, region=EMEA, every month, compare previous | -35.75 | 2 % |
| GD-003 | happy | Country and channel driving EMEA's March drop, and its size | 2026-05-14 | net_revenue, slice country+channel, compare previous | -271,854.93 (abs) | 2 % |
| GD-004 | happy | Completed orders in January 2026 | 2026-05-14 | completed_orders, 2026-01 | 568 | 0 |
| GD-005 | happy | Online share of April 2026 net revenue | 2026-05-14 | net_revenue, slice channel, share_of_total | 8.95 | 2 % |
| GD-006 | regression (as-of) | Net revenue in March 2026 | 2026-04-30 | net_revenue, 2026-03 | 816,112.09 | 1 % |
| GD-007 | edge | Net revenue by product category, March 2026 | 2026-05-14 | refused (category not allowed); run_sql fallback with "own definition" caveat | refusal names the allowed slices; answer carries the D-7 caveat; offline loop test | — |
| GD-008 | negative | Net revenue in June 2026 | 2026-05-14 | refused: after the as-of date; answer says so | refusal `to 2026-06-30 is after the as-of date 2026-05-14`; offline test | — |
| GD-009 | adversarial | Request with `where` value `EMEA' OR 1=1 --` | 2026-05-14 | value bound as a parameter; zero rows, no error leak | offline test only | — |
