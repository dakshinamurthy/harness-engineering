# Data and metrics design: a light lakehouse

> Status: approved by the user on 2026-12-09 ("Yes, approve"), including the four answers in section 7. Earlier decisions: work agent-first (`docs/agent-brief.md`), detail the warehouse and metrics before more harness work, and use a light lakehouse layout ("Yes, light lakehouse"). Nothing is built yet.

## TL;DR

The data moves from one DuckDB file to Parquet files in three layers (raw, cleaned, curated), still queried by DuckDB. Raw data is stored by the day it arrived, so the state of the business "as of" any date can be rebuilt, which gives history without a snapshot tool. Metrics become data: each names its table, its measure and the dimensions it may be sliced by. The agent asks for a metric through a tool and the harness writes the SQL; free SQL stays as a flagged fallback.

```mermaid
flowchart LR
    G[Generator: one day of business at a time] --> R[raw: Parquet by arrival day]
    R --> C[cleaned: typed, test orders removed]
    C --> U[curated: facts and dimensions, as of a date]
    U --> M[metrics: defined once, with allowed slices]
    M --> A[agent: asks for a metric]
    M --> O[monitor: finds what moved]
    M --> D[dashboard tile: a stored metric request]
```

*Caption: one path for data, three users of the metric layer. Only the generator and the build step write; the agent only reads the curated layer.*

## 1. Layers and folders

| Layer | Folder | Holds | Who reads it |
|---|---|---|---|
| Raw | `data/lake/raw/<table>/arrived=YYYY-MM-DD/` | What the business systems sent, unchanged, one folder per arrival day | The build step only |
| Cleaned | `data/lake/clean/<table>/` | Typed columns, test orders removed, one row per real thing | The build step only |
| Curated | `data/lake/curated/as_of=YYYY-MM-DD.duckdb` | Views named as in section 2, limited to data that had arrived by that date | The agent, the monitor, the evals |

Checked on 2026-12-09 with the installed DuckDB 2.0.1: Parquet written with `partition_by (arrived)`, a view over it with an `arrived <= <date>` condition stored in a DuckDB file, and that file opened read-only. Queries work and a write is refused. So the read-only connection, which the SQL guardrails call "the real guarantee" (`harness/sql_runner.py:3`), is kept.

One detail for the build: a view stores the Parquet path it was created with, so the build must write absolute paths or the file only works from one folder.

## 2. Curated tables

| Table | One row per | Columns of note |
|---|---|---|
| `fact_orders` | Order | `order_date`, `channel`, `status`, `customer_id`, `gross_amount`, `refunded_amount`, `net_amount` |
| `fact_order_lines` | Order line | `order_id`, `product_id`, `quantity`, `unit_price`, `line_revenue` |
| `fact_refunds` | Refund | `order_id`, `refund_date`, `amount` |
| `dim_customer` | Customer | `country`, `region`, `segment` |
| `dim_product` | Product | `category`, `list_price` |
| `dim_date` | Day | `week`, `month`, `quarter`, `year`, `month_is_complete` |
| `freshness` | Table | `latest_arrival`, `row_count` |

- `refunded_amount` and `net_amount` sit on the order row. Nothing needs to join lines to refunds for revenue, so today's double-counting trap (`harness/catalog.py:33`) is removed at the source.
- `status` keeps `completed` and `cancelled`. Test orders are dropped in the cleaned layer.
- `month_is_complete` is false for the month the "as of" date falls in. Comparing a part month with a full one is the most common dashboard mistake.

## 3. Time

The generator produces one day of business at a time, up to an "as of" date.

- An order arrives on its order date.
- A refund arrives on its refund date, up to 20 days after the order (as today, `harness/warehouse.py:86`).

So net revenue for March keeps falling during April as refunds arrive. This is the "metric changing in the backend": the same question has a different right answer depending on the "as of" date, and every answer and every tile must say which date it used.

## 4. Metrics

A metric is an entry in `metrics.toml`, not a block of SQL.

```toml
[net_revenue]
description = "Gross revenue of completed orders minus their refunds, by order date"
table       = "fact_orders"
measure     = "SUM(net_amount)"
filter      = "status = 'completed'"
time        = "order_date"
slice_by    = ["region", "country", "segment", "channel"]
unit        = "currency"
good_when   = "up"

[refund_rate]
description = "Refunded amount as a share of gross revenue"
numerator   = "refund_amount"
denominator = "gross_revenue"
unit        = "percent"
good_when   = "down"
```

| Field | Why it exists |
|---|---|
| `table`, `measure`, `filter`, `time` | Enough for the harness to write the SQL |
| `slice_by` | The only dimensions a request may use. Net revenue has no `category`: a refund belongs to a whole order |
| `numerator`, `denominator` | A ratio is computed from its parts for each slice; percentages are never summed |
| `unit`, `good_when` | Lets a tile format the value and colour a change without asking a model |

Starter set: `net_revenue`, `gross_revenue`, `refund_amount`, `refund_rate`, `completed_orders`, `average_order_value`, `cancellation_rate`, `units_sold`, `active_customers`.

## 5. The metric request

One shape serves the agent, a dashboard tile, the monitor and an eval's expected answer.

```json
{"metric": "net_revenue", "slice_by": ["country"], "where": {"region": "EMEA"},
 "from": "2026-03-01", "to": "2026-03-31", "every": "month", "as_of": "2026-04-30"}
```

- The harness checks the request against the metric (unknown metric, slice not allowed, dates after the "as of" date) and returns a plain error the model can act on.
- The harness writes the SQL. The model never joins tables for a defined metric.
- Free SQL stays available for questions no metric covers. An answer built on it must say in a caveat that it used its own definition.

## 6. What this changes in the project

| Today | After |
|---|---|
| `harness/warehouse.py` builds one DuckDB file of five tables | A generator writes raw Parquet by day; a build step makes the cleaned and curated layers |
| `harness/catalog.py` holds two metrics as SQL text | `metrics.toml` holds about nine metrics as data |
| The agent wraps metric SQL in its own query | The agent sends a metric request; `run_sql` is the fallback |
| `evals/golden.toml` holds expected SQL | Expected answers are metric requests where a metric exists |
| Two lints guard the status filter and the fan-out join | Neither trap is reachable through a metric; `sql-lints` stays parked |
| No notion of "as of" | Every answer, tile and eval task carries one |

`docs/example-tasks-grading.md` was written against the current five tables. Its grading rules still hold; its SQL would be redone as metric requests.

## 7. Decisions (approved 2026-12-09)

| ID | Decision | Recommended |
|---|---|---|
| W-1 | Clean the traps or keep them | Drop test orders in the cleaned layer; keep cancelled orders |
| W-2 | Metric tool or SQL | Metric tool first, SQL as the flagged fallback |
| W-3 | Build the metric layer or adopt a tool | Build a small one (about one module) |
| W-4 | Simulated time | Yes, through the "as of" date |

## 8. Not in this design

- A table format with real snapshots (Iceberg, Delta, DuckLake). The layout allows the swap later; the agent would not see it.
- The monitor, charts and dashboards. They build on the metric request in section 5 and belong to the staged brief.
- Corrections to data that already arrived (an order changing status later). Only late refunds change history here.
