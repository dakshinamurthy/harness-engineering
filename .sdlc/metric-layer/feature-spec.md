# Feature spec: metric-layer

> Status: approved by the user on 2026-12-09 ("Yes, approve"). Work type: enhancement (the agent's path to data changes). AI-driven: **yes** (prompt, tools and evals change; `bob-eval` applies).
> Request: start the metric layer from `docs/warehouse-and-metrics-design.md` (approved 2026-12-09), sections 4 to 6. Answers Q-1 to Q-10 accepted as recommended by the user on 2026-12-09 ("Perfect. Accept answers for Q1-Q10"), together with the drafted `metrics.toml`.

## TL;DR

Metrics become data in `metrics.toml`. The agent asks for a metric through a new `query_metric` tool and the harness writes the SQL, against the curated lake file as of a date. Free SQL (`run_sql`) stays as a fallback for questions no metric covers, and the harness marks such answers. Every answer states its "as of" date. Evals give their expected answers as metric requests with an "as of" date.

```mermaid
flowchart LR
    Q[question + as-of date] --> A[agent]
    A -->|query_metric request| H[harness checks request, writes SQL]
    H --> CU[curated file as of date, read-only]
    CU --> R[query id + preview]
    R --> S[submit_answer]
    S --> OUT["answer, stamped 'As of DATE'"]
    H -- unknown metric, slice not allowed, date after as-of --> E[plain error the model can act on]
    E --> A
    A -. no metric fits .-> SQL[run_sql] --> CU
```

*Caption: main path through a metric, its error path back to the model, and the free-SQL fallback.*

## 1. Why

The agent today wraps metric SQL text by hand (`harness/catalog.py:35`, `harness/loop.py:23`), so the status filter and the fan-out join are traps it can fall into, and two lints exist only to catch them (`harness/checks.py:34`). The curated layer built by `lakehouse-data` removes the traps at the source, but nothing uses it yet. And without an "as of" date, an answer about March cannot say which version of March it is (816,112.09 or 833,156.14).

Business justification: **Adequate.** It follows from the approved design; there is no real-model baseline showing the old path costs correct answers. A real-model eval run before and after (by the user) is the evidence this feature can produce.

## 2. What the code does today

| # | Today | Source |
|---|---|---|
| 1 | Two metrics are SQL text in the catalog; the agent fetches and wraps them. | `harness/catalog.py:35-63`, `harness/tools.py:31`, `:114` |
| 2 | The system prompt tells the agent to start from `get_metric_definition('net_revenue')` and lists the five old tables. | `harness/loop.py:20-30`, `harness/catalog.py:66` |
| 3 | The agent connects read-only to `[warehouse] path` (`data/warehouse.duckdb`). | `harness.toml`, `harness/config.py:78` |
| 4 | Two lints use the catalog's tables, fan-out pairs and metric SQL. | `harness/checks.py:11-50` |
| 5 | Golden questions hold `expected_sql` formatted with the catalog's metric SQL. | `evals/golden.toml`, `harness/evals.py:31` |
| 6 | Tests pin the prompt text and tool specs. | `tests/test_loop.py:423-511` |
| 7 | `dim_date` runs to the as-of date, however far ahead; a stale `.wal` beside a curated file is not removed; `sql_text` is public but not in the design. | `harness/curated.py:96`, `:24`, `:17` |

## 3. Requirements (all P0)

| ID | Requirement | Given / when / then |
|---|---|---|
| R-001 | **metrics.toml.** A file at the project root defines the 11 metrics drafted in the interview (the design's 9 plus helpers `cancelled_orders`, `all_orders`): `table`, `measure`, `filter`, `time`, `slice_by`, `unit`, `good_when`, or `numerator`/`denominator` for ratios. Average order value is gross revenue per completed order. | **Given** the file, **when** loaded, **then** 11 metrics, each valid; a malformed entry fails at load with its name. |
| R-002 | **Metric request.** The design's §5 shape: `metric`, `slice_by`, `where`, `from`, `to`, `every` (day/week/month/quarter), plus optional `compare: "previous"` and `share_of_total: true` (Q-10). The harness writes the SQL; values reach it only as bound parameters. | **Given** net_revenue, `where region = EMEA`, March 2026, as of 2026-05-14, **then** 399,970.56. |
| R-003 | **Request errors.** Unknown metric, slice not in `slice_by`, a `where` column not in `slice_by`, a bad date, or `to` after the as-of date return a one-line error naming what is allowed; no query runs. | **Given** `net_revenue` sliced by `category`, **then** an error listing the allowed slices. |
| R-004 | **Ratios and comparisons.** Ratios are computed from their parts per slice and period. `compare` returns the previous period's value and the percent change; `share_of_total` returns each slice's share. | **Given** EMEA net revenue Feb→Mar, **then** -35.75 %. **Given** April net revenue by channel with share, **then** online 8.95 %. |
| R-005 | **query_metric tool.** Replaces `get_metric_definition`. Returns a query id, columns and preview like `run_sql`, so `submit_answer` can cite it and the headline and text checks work unchanged. | **Given** a valid request, **then** a `q<n>` id is stored and citable. |
| R-006 | **Curated tables.** `list_tables` and `describe_table` show the seven curated views; `fact_order_lines` gains `order_date`, `status`, `channel`, `customer_id` (Q-6). | **Given** `describe_table('fact_order_lines')`, **then** those columns are listed. |
| R-007 | **As-of date.** `harness.toml` gets `[lake] root`; `ask` and `eval` take `--as-of DATE`; without it the latest curated file built is used. A missing file gives a message naming `harness init-lake --as-of DATE`. | **Given** no curated file, **when** `ask` runs, **then** exit 1 with that message, no model call. |
| R-008 | **Answer states the date.** The harness adds "As of YYYY-MM-DD" to every answer it accepts, and records the date in the trace and scorecard. | **Given** an accepted answer, **then** its text carries the date. |
| R-009 | **Free-SQL caveat.** When an accepted answer cites a `run_sql` query and no `query_metric` query, the harness adds the caveat that it used its own definition. | **Given** an answer citing only `run_sql`, **then** the caveat is present. |
| R-010 | **Prompt.** The system prompt (see `prompt.md`) tells the agent to use `query_metric` first, `run_sql` only when no metric fits, lists metrics with their allowed slices, and states the as-of date. | Prompt test pins the new text. |
| R-011 | **Evals.** Each golden question has `as_of` and `expected` as a metric request (Q-7). The five current questions use as of 2026-05-14 and keep their values; one new question asks March net revenue as of 2026-04-30 (816,112.09). | **Given** `expected_value` for each, **then** the values in `golden-data.md`, offline. |
| R-012 | **Catalog and lints.** `harness/catalog.py`'s SQL metrics go; table notes move to the curated views. The two lints are kept for `run_sql` against the curated names, or removed where the trap no longer exists, with the reason stated. | Tests of the lints pass or are retired with a stated reason. |
| R-013 | **Lake follow-ups.** `dim_date` ends at the earlier of the as-of date and the last arrival day; a stale `.wal` is removed before a curated file is written; `sql_text` is private or listed in the design. | **Given** as of 2030-01-01, **then** `dim_date` ends 2026-05-14. |
| R-014 | **Offline proof.** New tests cover R-001 to R-013 with no model or network. | `pytest` green with no key set. |
| R-015 | **Docs.** README: `metrics.toml`, `query_metric`, `--as-of`, the free-SQL fallback. | README updated. |

## 4. Must not

| ID | Rule | How it is checked |
|---|---|---|
| N-1 | No model call, paid or free, in code, tests or verification by the agent. | Tests run with no key; review. |
| N-2 | Text from the model (metric name, slices, `where` values, dates) never reaches SQL as raw text: names are checked against `metrics.toml`, values are bound parameters, dates are parsed. | Tests with injection strings; review reads every SQL build. |
| N-3 | The agent's connection stays read-only. | Existing read-only test, pointed at the curated file. |
| N-4 | No existing test is deleted or weakened, except those that pin the old prompt, tool list or catalog SQL, which change with the stated reason. | Review of the test diff. |
| N-5 | `init-data`, `harness/warehouse.py` and `init-lake` keep their output. | Existing tests pass. |

## 5. Impact on existing behaviour

| Change | Intentional | Source |
|---|---|---|
| Agent reads the curated file, not `data/warehouse.duckdb` | Yes (Q-4) | `harness/config.py:78` |
| `get_metric_definition` removed; `query_metric` added | Yes (Q-2) | `harness/tools.py:31` |
| Prompt and catalog text change; old tables' names disappear from the agent's view | Yes (R-010) | `harness/loop.py:20` |
| Golden `expected_sql` replaced by metric requests | Yes (Q-7) | `evals/golden.toml` |
| Old scorecards are not comparable with new ones: `compare` should refuse to mix them (setup differs) | Yes; checked in design | `harness/compare.py` |
| Tests pinning prompt and tool specs change | Yes (N-4) | `tests/test_loop.py:423-511` |

No unintentional conflict found.

## 6. Out of scope, and deferred

- Removing `harness/warehouse.py`, `init-data` and `data/warehouse.duckdb` (deferred).
- The monitor, charts, dashboard tiles (design §8).
- Metrics by product category for revenue (a refund belongs to a whole order).
- Building the lake automatically from `ask` or `eval`.
- **Deferred:** metrics beyond the 11; user-defined metrics at run time; a real table format.

## 7. Answers (user, 2026-12-09)

| ID | Answer |
|---|---|
| Q-1 | Enhancement. |
| Q-2 | `query_metric` replaces `get_metric_definition`; the other tools move to the curated views. |
| Q-3 | `[lake] root` in `harness.toml`, `--as-of` on `ask` and `eval`, default the latest built file; the harness stamps the date on answers. |
| Q-4 | Agent, catalog and evals switch fully; old generator kept unused. |
| Q-5 | `run_sql` stays as fallback; the harness adds the "own definition" caveat. |
| Q-6 | All metrics; `fact_order_lines` gains `order_date`, `status`, `channel`, `customer_id`. Helpers `cancelled_orders`, `all_orders`; AOV on gross; distinct counts per requested period. |
| Q-7 | Golden questions carry `as_of` and an expected metric request; current five as of 2026-05-14; one new as-of question. |
| Q-8 | The three lakehouse follow-ups are in (R-013). |
| Q-9 | Reference outputs are today's values plus 816,112.09. |
| Q-10 | Metric request gets `compare` and `share_of_total`; arithmetic stays on the metric path. |

## 8. AI-driven profile

- Surface: tool-using agent loop; provider any configured profile (`harness.toml`).
- Changes what the model sees: system prompt, tool specs, tool results.
- Prompt: `prompt.md`. Golden data: `golden-data.md`, `golden-data.json` (six cases from `evals/golden.toml` plus edge, negative and adversarial cases for the tool).
- Evals: graded by headline number as today (no LLM judge). A real-model run before and after is the user's to run; `bob-eval` plans it.

## 9. Security callouts (for `security`)

| ID | Category | Severity hint | Callout | Direction |
|---|---|---|---|---|
| SC-001 | Injection (SQL via tool arguments), LLM01 | High | `where` values, slice names and dates come from the model. | Allow-list names from `metrics.toml`; bind values; parse dates (N-2). |
| SC-002 | Prompt injection through data, LLM01 | Low | Curated rows (customer names) return to the model in previews, as today. | No change from today; note only. |
| SC-003 | Excessive agency, LLM06 | Low | `run_sql` stays open. | Read-only connection and existing guardrails (N-3). |
| SC-004 | Resource use | Low | A request by day over many slices could return many rows. | Existing `max_rows_fetched` and preview limits apply. |

Secrets: N/A (no key handled). Access control: N/A. Path traversal: no concern (as-of parsed to a date before the path is built).

## 10. Risks

| Risk | Likelihood | Effect | Answer |
|---|---|---|---|
| Models do worse with a new tool than with wrapped SQL | Medium | Pass rate falls | Real-model eval before and after (user); prompt and tool errors tuned in build |
| Golden values move by a cent through the new SQL | Low | Evals fail | R-011 tests compare to the cent offline |
| Old and new scorecards compared as if alike | Medium | Misleading compare | Setup record carries the data source; design checks `compare` refuses |

## 11. Completeness

Problem specific: yes. Requirements testable: 15 of 15. Scope and deferred explicit: yes. Success measure: the six golden values to the cent offline, and the user's real-model pass rate before and after. Open questions blocking design: none.
