# metric-layer — Technical Design

> Written for the engineer who builds it; readable in 15–20 minutes. Spec: [`feature-spec.md`](./feature-spec.md) (approved 2026-12-09). Source design: `docs/warehouse-and-metrics-design.md` §4–6.

| Field | Value |
|:------|:------|
| **Author / Reviewers** | Claude (Opus 5.5) / the user; arbiter Sonnet |
| **Status** | Approved by the user 2026-12-10 ("Approve and commit") |
| **Feature flag** | None (the agent switches fully, Q-4) |

## TL;DR

- Metrics become data in `metrics.toml` (11 metrics). A new `query_metric` tool takes a metric request, the harness checks it and writes parameterised SQL against the curated file as of a date. `run_sql` stays as the fallback, and answers built only on it get a caveat.
- MVP flow: `harness ask "…" [--as-of DATE]` → curated file opened read-only → agent calls `query_metric` → `submit_answer` → accepted answer ends "As of DATE."
- Shaping decisions: two new modules (`harness/metrics.py`, `harness/metric_query.py`) (D-11); names only from `metrics.toml` and a fixed slice map, values as bound parameters (D-11, N-2); golden questions carry their own `as_of` and an expected metric request with an optional `pick` (D-4, D-6).
- Deferred: removing the old warehouse, monitor/dashboards, user-defined metrics, a real table format.
- No open question blocks building.

## MVP Scope

| In the MVP | Deferred |
|------------|----------|
| `metrics.toml` with 11 metrics, loaded and checked at start | Metrics beyond 11; run-time metric definitions |
| `query_metric` with slices, `where`, periods, `compare`, `share_of_total`, ratios | Partial-period flags in results (`dim_date.month_is_complete` stays available to `run_sql`) |
| Agent, catalog, evals on the curated file; `--as-of` on `ask` and `eval` | Building the lake from `ask`/`eval` |
| As-of stamp, free-SQL caveat, scorecard `data_source` and `as_of`, compare refusal | Removing `harness/warehouse.py`, `init-data` |
| Lake follow-ups R-013 | Revenue by product category |

No new dependency (`tomllib` is in the standard library). No new service, cache or setting beyond `[lake] root`.

## Decision Log

All decisions were put to the user in grill round 1 (2026-12-10, "Accept Q1–Q12"). The arbiter (Sonnet) ruled every proposal *outside* because no contract existed, so each one went to the user. Its notes against the spec are in `progress.yaml`.

| # | Decision | Chosen | Rejected alternative | Why |
|---|----------|--------|----------------------|-----|
| D-1 | `metrics.toml` content (Q1) | The 11 metrics in Appendix A, reconstructed from the spec because the interview draft was not committed | Only the design's 9 | R-001, Q-6; user approved the table |
| D-2 | Request shape (Q2) | `metric`, `from`, `to` required. Optional: `slice_by`, `where` (text or list → `IN`), `every` (day/week/month/quarter), `compare: "previous"`, `share_of_total: true`. With `every`, `from`/`to` must sit on period boundaries; the error names the nearest ones. Without `every`, one row per slice for the range | Free date ranges with partial buckets | A half bucket mislabelled as a whole one is the dashboard mistake the source design warns about |
| D-3 | compare, share, ratios (Q3) | `compare` needs `every`; the query starts one period early; `LAG` gives `previous_value`, `change`, `percent_change` (null when there is no earlier data). `share_of_total` = 100·value/period total, refused for ratios. Ratios return `value`, `numerator`, `denominator`; percent unit ×100 | Arithmetic left to the model | R-004, Q-10 |
| D-4 | `eval --as-of` (Q4) | A question's own `as_of` wins; the flag only fills questions without one, and prints one line when it was ignored for all | Flag overrides the file | Golden values depend on their date (GD-006) |
| D-5 | Where the date comes from (Q5) | `[lake] root = "data/lake"` (today's path); `init-lake` reads it too. Default = newest file named exactly `as_of=YYYY-MM-DD.duckdb`; other names ignored. None → exit 1 naming `python -m harness init-lake --as-of DATE` | Path beside the warehouse (lakehouse D-9) | R-007; one setting for both commands |
| D-6 | Golden expected values (Q6) | `[question.expected]` is a metric request; optional `pick = {column, row}` selects the graded cell; default the single row's `value`. Offline tests check all six to the cent against `golden-data.md` and check compare, share and ratios against hand-computed SQL | `expected_sql` kept | Q-7; the cent checks break the circularity of grading the builder with itself |
| D-7 | Stamp and caveat (Q7) | After acceptance: answer text gets " As of YYYY-MM-DD.", `answer["as_of"]` is set; trace `run_start`/`answer_accepted` carry it; scorecard setup gets `data_source: "curated"` and `as_of` per question. Citing only `run_sql` ids adds the caveat "This answer uses the agent's own SQL, not a defined metric." | Asking the model to write the date | R-008, R-009; the harness, not the model, knows the date |
| D-8 | compare refusal (Q8) | Refuse differing `data_source` (missing = `"warehouse"`) or any differing question `as_of` | Notice only | Spec §5, §10 |
| D-9 | Lints and old tests (Q9) | `catalog.TABLES` re-keyed to the 7 curated views; `METRICS` removed. Both lints kept on curated names (`fact_orders.status`; `fact_order_lines`×`fact_refunds`); metric-SQL exemption dropped. Old lint tests stay unchanged against the old warehouse via a test-only table map; new curated tests added. Old metric SQL moves verbatim to `tests/legacy_metric_sql.py`. Only prompt/tool snapshot tests are rewritten | Dropping the lints | R-012, N-4 |
| D-10 | Reading of N-5 (Q10) | "Existing tests pass and no existing curated column or value changes." `fact_order_lines` gains columns, `dim_date` ends earlier for future dates | Literal "same output" | R-006 and R-013 require both changes |
| D-11 | Modules and SQL safety (Q11) | `harness/metrics.py` (load, check, describe) and `harness/metric_query.py` (check request, build SQL). Identifiers only from `metrics.toml` and the code's slice map; `where` values and dates as `?` parameters; dates parsed with the strict round trip of `lake.parse_as_of`. `curated.sql_text` stays public, listed here as the lake's shared helper | One module (passes 300 lines) | N-2, code limits |
| D-12 | Prompt and tool text (Q12) | `prompt.md` text as drafted; metric line `- net_revenue (currency, up is good): <description>. Slices: region, country, segment, channel`; `query_metric` description: "Get a defined metric. The harness writes the SQL. Returns a query_id, columns, a preview and warnings." | — | R-010 |
| D-13 | `metrics.toml` checks | `measure` ∈ `SUM(col)`, `COUNT(*)`, `COUNT(DISTINCT col)`; `filter` is `col = 'word'`; table and columns must exist in the curated views' known columns; ratio parts must be non-ratio metrics; a ratio's slices = intersection of its parts'. A failure is a `ConfigError` naming the metric (exit 2) | Trusting the file | Defence in depth for N-2; R-001 |

**Open questions:** none.

## How It Works

`ask` resolves the as-of date to a curated file (`harness/lake.py`), loads `metrics.toml` (`harness/metrics.py`), builds the system prompt from metrics and curated tables, and runs the loop as today. `query_metric` checks the request (`metric_query.check_request`), builds one SELECT with bound parameters (`metric_query.build_sql`), runs it through the existing timeout and row cap, and stores the result under `q<n>` like `run_sql`. `submit_answer` passes the existing headline and text checks unchanged; then the harness stamps the date and, when only `run_sql` ids are cited, adds the caveat.

```mermaid
flowchart LR
    CLI["__main__ ask/eval --as-of"] --> LK["lake.curated_file (new)"]
    CLI --> MT["metrics.py (new) ← metrics.toml (new)"]
    LK --> CON[read-only connection]
    MT --> P[loop.system_prompt]
    TB[tools.Toolbox] -->|query_metric| MQ["metric_query.py (new)"]
    MQ --> CON
    TB -->|run_sql| CON
    L[loop.AgentRun] --> TB
    L --> ST["stamp + caveat (new)"]
```

*Caption: new pieces marked "new"; everything else is today's path.*

```mermaid
sequenceDiagram
    participant M as Model
    participant L as AgentRun
    participant T as Toolbox
    participant Q as metric_query
    participant D as Curated file (read-only)
    M->>L: query_metric {metric, where, from, to, every, compare}
    L->>T: call
    T->>Q: check_request(request, metric, as_of)
    alt bad request
        Q-->>M: one-line error naming what is allowed (no query)
    else ok
        Q->>D: SELECT … WHERE … = ? (bound)
        D-->>T: rows → q3 stored, metric id noted
        T-->>M: query_id, columns, preview, warnings
    end
    M->>L: submit_answer (cites q3)
    L-->>M: accepted; answer + " As of 2026-05-14."
```

*Caption: primary flow and its error path.*

## Changes by Layer

### Data model

**`metrics.toml`** (new, project root). Entry fields: `description` (text), `table` (`fact_orders` | `fact_order_lines`), `measure`, `filter` (optional), `time` (`order_date`), `slice_by` (list), `unit` (`currency` | `count` | `percent`), `good_when` (`up` | `down`, optional); or for ratios `numerator`, `denominator` (metric names) instead of `table`/`measure`/`filter`/`time`/`slice_by`. Full file: Appendix A.

**Curated views** (`harness/curated.py`):
- `fact_order_lines` gains `order_date`, `status`, `channel`, `customer_id` from the arrived orders (R-006).
- `dim_date` ends at `min(as_of, last arrival day)`; the last day is read in Python from the cleaned parquet (`MAX(arrived)` over the five tables) and passed as a `date` (R-013).
- Before writing, `path.with_name(path.name + ".wal")` is removed with `missing_ok=True` (R-013).

**Slice map** (code, `metric_query.py`): `region`, `country`, `segment` → `dim_customer` joined on `customer_id`; `channel` → the fact's own column; `category` → `dim_product` on `product_id` (lines only).

**`evals/golden.toml`**: `expected_sql` replaced per question by `as_of = "YYYY-MM-DD"` and `[question.expected]` (a request) plus optional `[question.expected.pick]`. Appendix B lists all six. Migration: old scorecards stay readable; `compare` refuses to mix them (D-8).

**Scorecard setup** (`harness/scorecard.py`): adds `"data_source": "curated"` and `"as_of": {question_id: "YYYY-MM-DD"}`. Schema version unchanged (new keys are optional for readers).

### Tool contract: `query_metric`

Schema (strict, `additionalProperties: false`):

```json
{"metric": "net_revenue", "slice_by": ["country", "channel"], "where": {"region": "EMEA"},
 "from": "2026-03-01", "to": "2026-03-31", "every": "month", "compare": "previous", "share_of_total": false}
```

Success: the same JSON as `run_sql` (`query_id`, `columns`, `row_count`, `truncated`, `preview`, `warnings`, `seconds`) plus `"metric"`. Columns in order: `period` (with `every`), slice columns, `value`, then `numerator`, `denominator` (ratios), `previous_value`, `change`, `percent_change` (compare), `share_of_total`. Warnings come from `checks.check_result` only (no SQL lints).

Errors (`is_error`, counted like other tool errors; no query runs):

| When | Message (shape) |
|---|---|
| Unknown metric | `No metric 'x'. Metrics: net_revenue, gross_revenue, …` |
| Slice or `where` key not allowed | `net_revenue cannot be sliced by 'category'. Allowed: region, country, segment, channel.` |
| Bad date | `'2026-3-1' is not a date; use YYYY-MM-DD.` |
| `to` after as-of | `to 2026-06-30 is after the as-of date 2026-05-14; the data stops there.` |
| `from` after `to`, or before 2026-01-01 | one line naming the bound |
| Off-boundary with `every` | `with every=month, from must start a month (2026-03-01) and to must end one (2026-03-31).` |
| `compare` without `every`; `share_of_total` on a ratio; bad `every`/`compare` value | one line naming the allowed values |
| Database error / timeout | as `run_sql` today (`QueryRejected` text) |

### Backend

| File | Change | Requirement |
|---|---|---|
| `metrics.toml` (new) | 11 metrics, Appendix A | R-001 |
| `harness/metrics.py` (new, ~150 lines) | `load_metrics(path) -> dict[str, Metric]` (frozen dataclass), checks D-13, `describe_metrics()` for the prompt | R-001, R-010 |
| `harness/metric_query.py` (new, ~250 lines) | `check_request(request, metrics, as_of) -> str` (problem or ""), `build_sql(request, metric) -> (sql, params)`, `run_metric(con, request, metrics, as_of, limits) -> QueryResult`. Builder follows `curated.py`'s small-function SQL style | R-002–R-004, N-2 |
| `harness/sql_runner.py` | `run_query` takes optional `params`; `connect` message names `init-lake` when given a curated path | R-005, R-007 |
| `harness/tools.py` | Replace `get_metric_definition` spec/handler with `query_metric`; `Toolbox(con, limits, metrics, as_of)`; `metric_query_ids` set; `list_tables`/`describe_table` use the curated `TABLES` | R-005, R-006 |
| `harness/catalog.py` | `TABLES` for 7 curated views (grain, notes, `required_filter` on `fact_orders.status`); `FAN_OUT_PAIRS = [("fact_order_lines", "fact_refunds")]`; `METRICS` and `describe_catalog`'s metric lines removed; `describe_tables()` | R-006, R-012 |
| `harness/checks.py` | `uses_metric_sql` removed; lint reads curated `TABLES` | R-012 |
| `harness/loop.py` | Prompt from `prompt.md` text with `{as_of}`, `{metrics}`, `{tables}`; `system_prompt(metrics, as_of)`; after acceptance `_stamp(answer)` adds date and caveat (D-7); citation message says "run_sql or query_metric calls" | R-008–R-010 |
| `harness/lake.py` | `curated_file(root, as_of: date | None) -> (Path, date)` (D-5) | R-007 |
| `harness/curated.py` | `fact_order_lines` columns; `dim_date` end; `.wal` removal | R-006, R-013 |
| `harness/config.py` | `Config.lake_root` from `[lake] root` (default `data/lake`) | R-007 |
| `harness.toml` | `[lake] root = "data/lake"` | R-007 |
| `harness/app.py` | `ask(config, question, as_of=None, …)`: resolve file, load metrics, open read-only, trace `as_of` | R-007, R-008 |
| `harness/__main__.py` | `--as-of` on `ask` and `eval`, parsed with `parse_as_of`; `init-lake` uses `config.lake_root`; `LakeError` → exit 1 before any model call | R-007 |
| `harness/evals.py` | Per-question `as_of` (D-4); `expected_value` runs `[question.expected]` through `run_metric` and applies `pick`; all curated files checked before `claim` | R-011 |
| `harness/scorecard.py` | `setup_record(..., as_of_by_question)` adds `data_source`, `as_of` | R-008 |
| `harness/compare.py` | `check_comparable` refuses per D-8 | spec §5 |
| `evals/golden.toml` | Six questions per Appendix B | R-011 |
| `README.md` | `metrics.toml`, `query_metric`, `--as-of`, free-SQL fallback | R-015 |

Every function stays within the code limits; `loop.py` (231 lines) moves the prompt constant's metric text out, so the stamp keeps it under 300.

## Architecture Changes

`docs/architecture.md` does not exist yet; it is created after approval (bob-design Step 9) describing the system as this design leaves it: CLI → app → loop → tools → {sql_runner, metric_query} → curated file; `metrics.py` and `catalog.py` as read-only definitions; `lake.py`/`curated.py` as the only writers of `data/lake/`.

| ADR | Decision | From | Supersedes |
|-----|----------|------|------------|
| 0002 | Metrics are data in `metrics.toml`; the harness writes metric SQL with names from an allow-list and values as bound parameters | D-1, D-11, D-13 | — |
| 0003 | The agent reads only the curated file as of a date, and every accepted answer carries that date | D-5, D-7 | lakehouse D-9 (lake path setting) |

## Security, Reliability, Performance (MVP only)

| Area | What the MVP does |
|------|-------------------|
| **Input** | Metric and slice names checked against `metrics.toml`/slice map; `where` values text only, bound as `?`; dates strict-parsed; `every`/`compare` from enums; `--as-of` parsed before any path is built (SC-001, N-2). |
| **Read-only** | Curated file opened with `read_only=True` as today (N-3); existing read-only test pointed at a curated file. |
| **Failure** | Missing curated file or bad `metrics.toml` stop before any model call with one line (exit 1 / 2). Tool errors return to the model and count toward `max_tool_errors`. |
| **Limits** | Existing `query_timeout_seconds`, `max_rows_fetched`, `preview_rows` apply to `query_metric` (SC-004). |
| **Data in previews** | Unchanged from today (SC-002). |
| **Logging** | Existing trace: `run_start` and `answer_accepted` gain `as_of`; tool results logged as today. |

## Testing Approach

All offline (N-1): a session fixture builds the lake into `tmp_path` for 2026-05-14 and 2026-04-30 via `build_lake`.

| Seam | Type | What it proves |
|---|---|---|
| `load_metrics` | unit | 11 metrics load; each malformed shape fails naming the metric (R-001, D-13) |
| `check_request` | unit, table-driven | every error row above (R-003, D-2, D-3) |
| `run_metric` on curated fixture | integration | GD-001…GD-006 to the cent; compare/share/ratio equal hand-written SQL on the same file (R-002, R-004, D-6) |
| Injection | integration | `where` value `EMEA' OR 1=1 --` → 0 rows, no error; slice name injection → refused (GD-009, N-2) |
| `Toolbox.query_metric` | integration | `q<n>` stored and citable; `metric_query_ids` tracked (R-005) |
| Loop with scripted model | integration | stamp present; caveat only for run_sql-only answers (R-008, R-009, GD-007, GD-008) |
| Prompt and tool snapshots | snapshot | new text equals `prompt.md` (R-010; old snapshot rewritten, N-4) |
| CLI | integration | no curated file → exit 1 naming `init-lake`, no session opened (R-007) |
| `evals` | integration | per-question as-of, `pick`, claim only after files found (R-011, D-4) |
| `compare` | unit | refuses mixed `data_source` / `as_of` (D-8) |
| `curated` | integration | new line columns; `dim_date` ends 2026-05-14 for as-of 2030-01-01; stale `.wal` removed (R-006, R-013) |
| Existing suite | regression | green, no assertion weakened (N-4, N-5 as read in D-10) |

## Rollout

Local project, no flag. After merge the user runs `python -m harness init-lake --as-of 2026-05-14` and `--as-of 2026-04-30`, then a real-model eval before and after (bob-eval; the user's run, N-1).

## Source Control

| Field | Value |
|---|---|
| Branch | `feature/metric-layer` (already exists; the starting session directed work on it) |
| Base | `main` |
| Pre-Implement Action | pending |
| Created At | pending — set by orchestrator |

| Repository | Reason |
|---|---|
| data-agent-harness | backend harness, metrics file, evals, tests |

## Stacks in Scope

| Stack | Role | Language / framework | Why |
|---|---|---|---|
| backend | the whole harness | Python 3.12, none, pytest | every change lands in `harness/` and `tests/` |

No other stack configured.

## Appendix A: `metrics.toml`

```toml
[net_revenue]
description = "Gross revenue of completed orders minus their refunds, by order date"
table = "fact_orders"
measure = "SUM(net_amount)"
filter = "status = 'completed'"
time = "order_date"
slice_by = ["region", "country", "segment", "channel"]
unit = "currency"
good_when = "up"

[gross_revenue]   # same as net_revenue with measure = "SUM(gross_amount)"
[refund_amount]   # measure = "SUM(refunded_amount)", good_when = "down"
[completed_orders] # measure = "COUNT(*)", unit = "count", good_when = "up"
[cancelled_orders] # measure = "COUNT(*)", filter = "status = 'cancelled'", unit = "count", good_when = "down"
[all_orders]      # measure = "COUNT(*)", no filter, unit = "count"
[active_customers] # measure = "COUNT(DISTINCT customer_id)", completed, unit = "count", good_when = "up"
[units_sold]      # table = "fact_order_lines", measure = "SUM(quantity)", completed,
                  # slice_by = ["region", "country", "segment", "channel", "category"], unit = "count", good_when = "up"

[refund_rate]
description = "Refunded amount as a share of gross revenue"
numerator = "refund_amount"
denominator = "gross_revenue"
unit = "percent"
good_when = "down"

[cancellation_rate]  # numerator = "cancelled_orders", denominator = "all_orders", percent, down
[average_order_value] # numerator = "gross_revenue", denominator = "completed_orders", currency, up
```

*Abbreviated entries share net_revenue's fields except where noted; the built file spells every field out.*

## Appendix B: golden questions

| Id | as_of | Expected request | pick | Value |
|---|---|---|---|---|
| emea-march | 2026-05-14 | net_revenue, where region=EMEA, 2026-03-01..2026-03-31 | — | 399,970.56 |
| emea-change | 2026-05-14 | net_revenue, region=EMEA, 2026-03-01..03-31, every month, compare previous | `percent_change` | -35.75 |
| emea-driver | 2026-05-14 | net_revenue, slice country+channel, region=EMEA, 2026-03, every month, compare previous | `change`, row country=DE, channel=wholesale | -271,854.93 (abs) |
| completed-orders-jan | 2026-05-14 | completed_orders, 2026-01-01..01-31 | — | 568 |
| online-share-april | 2026-05-14 | net_revenue, slice channel, 2026-04-01..04-30, share_of_total | `share_of_total`, row channel=online | 8.95 |
| march-as-of-april | 2026-04-30 | net_revenue, 2026-03-01..03-31 | — | 816,112.09 |
