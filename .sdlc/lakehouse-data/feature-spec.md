# Feature spec: lakehouse-data

> Status: approved by the user on 2026-12-09 ("Yes, approve"), with Q-A to Q-E answered as recommended. Work type: new feature (nothing existing changes behaviour). AI-driven: no (no prompt, tool or model call is touched).
> Request, verbatim: "Yes, start spec" (2026-12-09), in answer to "Start the spec for `lakehouse-data`?". Source design: `docs/warehouse-and-metrics-design.md`, approved the same day, sections 1 to 3 and decisions W-1 and W-4.

## TL;DR

A new command builds the sample data as a small lakehouse: raw Parquet stored by arrival day, a cleaned layer, and a read-only curated file of seven tables showing the business "as of" a chosen date. The old single-file warehouse, the agent, the catalog and the evals are not touched; they switch over in the next feature (the metric layer).

```mermaid
flowchart LR
    CMD[harness init-lake --as-of DATE] --> G[generate the same rows as today]
    G --> R[raw: Parquet by arrival day]
    R --> C[cleaned: test orders removed]
    C --> U[curated file as of DATE, read-only]
    CMD -- DATE before the first day or not a date --> E[plain error, nothing written]
```

*Caption: the main path and the one error path. Nothing reads the curated file yet except tests.*

## 1. Why

The approved design puts every later piece (metrics, the redone example tasks, dashboards, the monitor) on the curated tables and the "as of" date. None of them can be built or tested until those exist. This part needs no model, so it can be finished while no model with enough quota is available.

Business justification: **Adequate.** The need follows from a design the user approved, not from an observed agent failure; no real-model baseline exists to show the old layout costs correct answers. The user chose this order knowingly (2026-12-09).

Measured on today's data (`data/warehouse.duckdb`, 2026-12-09), the effect the feature must reproduce:

| March 2026, all regions | As of 2026-03-31 | As of 2026-04-30 |
|---|---|---|
| Gross revenue, completed orders | 869,165.25 | 869,165.25 |
| Refunds arrived | 36,009.11 | 53,053.16 |
| Net revenue | 833,156.14 | 816,112.09 |

The last refund arrives on 2026-05-14; 14 of 145 refunds arrive after 30 April.

## 2. What the code does today

| # | Today | Source |
|---|---|---|
| 1 | `init-data` builds one DuckDB file of five tables from a fixed seed. | `harness/__main__.py:21`, `harness/warehouse.py:117` |
| 2 | 2,292 orders over 120 days (1 January to 30 April 2026): 2,055 completed, 152 cancelled, 85 test. | `harness/warehouse.py:31`, `:74` |
| 3 | A refund is dated 1 to 20 days after its order; only completed orders have refunds. | `harness/warehouse.py:96` |
| 4 | All rows are present at once; nothing records when a row arrived. | `harness/warehouse.py:117-133` |
| 5 | The agent connects read-only to the path in `harness.toml`. | `harness/config.py:78`, `harness/sql_runner.py:3` |
| 6 | `data/` is ignored by git. | `.gitignore` |

## 3. Requirements (all P0)

| ID | Requirement | Given / when / then |
|---|---|---|
| R-001 | **Same business, same rows.** The lake is generated from the same seed and the same row logic as today's warehouse (Q-A). | **Given** a curated file as of 2026-05-20, **then** order, line, refund, customer and product counts equal the old warehouse's, less the 85 test orders and their lines. |
| R-002 | **Raw by arrival day.** Orders and their lines arrive on the order date; a refund arrives on its refund date; customers and products arrive on 2026-01-01 (Q-C). Files sit under `data/lake/raw/<table>/arrived=YYYY-MM-DD/`. Raw rows are unchanged, test orders included. | **Given** a built lake, **then** the folder for 2026-05-14 holds refunds only, and raw `orders` holds 2,292 rows. |
| R-003 | **Cleaned layer.** `data/lake/clean/<table>/` holds typed rows with test orders and their lines removed, cancelled orders kept (W-1), and the arrival day kept on every row. | **Given** cleaned `orders`, **then** 2,207 rows and no `status = 'test'`. |
| R-004 | **Curated file as of a date.** `data/lake/curated/as_of=YYYY-MM-DD.duckdb` holds the seven tables of the design's section 2, limited to rows that had arrived by that date. `fact_orders` carries `gross_amount`, `refunded_amount` and `net_amount`, the last two counting only refunds arrived by the date. | **Given** files as of 2026-03-31 and 2026-04-30, **then** March net revenue of completed orders is 833,156.14 and 816,112.09. |
| R-005 | **Read-only.** The curated file is opened the same way the agent opens the warehouse today, and a write is refused. | **Given** a connection from `sql_runner.connect`, **when** an `INSERT` or `CREATE` runs, **then** DuckDB refuses it. |
| R-006 | **Calendar and freshness.** `dim_date` has one row per day from 2026-01-01 to the "as of" date; `month_is_complete` is true only when the month's last day is on or before that date (Q-D). `freshness` gives each table's latest arrival day and row count as of the date. | **Given** as of 2026-04-15, **then** April is incomplete and March complete. **Given** as of 2026-04-30, **then** April is complete. |
| R-007 | **Command.** `harness init-lake --as-of DATE` builds the three layers and prints the curated file's path. Without `--as-of` it uses the last arrival day (Q-B). Running it again replaces the result. | **Given** the command run twice, **then** the same file, the same numbers. |
| R-008 | **Bad date.** A date that is not a date, or is before 2026-01-01, gives a plain message and exit code 1, and writes nothing. A date after the last arrival day is allowed and equals the full data. | **Given** `--as-of 2025-12-31`, **then** a one-line error naming the first valid day. |
| R-009 | **Old path untouched.** `init-data`, `harness/warehouse.py`'s output, the catalog, tools, loop, evals and `harness.toml` behave exactly as before (Q-E). | **Given** `pytest`, **then** the existing 611 tests pass with no assertion changed. |
| R-010 | **Proof offline.** New tests cover R-001 to R-008 with no network and no model. | **Given** no network, **then** all tests pass. |
| R-011 | **Docs.** The README gains a short section: the three layers, the command, and what "as of" means with the March figures above. | README updated. |

## 4. Must not

| ID | Rule | How it is checked |
|---|---|---|
| N-1 | The build never writes outside `data/lake/` (or the folder a test passes in), except the short-lived CSVs the unedited `build_warehouse` writes in the system temp folder and removes when it returns (amended 2026-12-09, user: "Amend I-6 and N-1"). | Tests build into a temporary folder and assert nothing else changed; review reads every write path. |
| N-2 | The agent's path to data is not changed: no edit to `harness.toml`, `harness/catalog.py`, `harness/tools.py`, `harness/loop.py`, `harness/evals.py` or `evals/golden.toml`. | `git diff --stat main` on the branch lists none of them. |
| N-3 | No model call, paid or free, in code, tests or verification. | Tests run with no key set; review. |
| N-4 | The "as of" date is never pasted into SQL or a path as raw text. | It is parsed to a date first; review reads each use. |

## 5. Out of scope, and deferred

- `metrics.toml`, the metric tool and the metric request (next feature).
- Pointing the agent, the catalog or the evals at the curated file.
- Removing `harness/warehouse.py` or `init-data`.
- **Deferred:** more days of business than today's 120, or data that keeps growing.
- **Deferred:** corrections to rows already arrived (an order changing status), and customers or products that change over time.
- **Deferred:** a real table format (Iceberg, Delta, DuckLake).

## 6. Answers (user, 2026-12-09: "Yes, approve")

| ID | Question | Answer |
|---|---|---|
| Q-A | Same data as today, or a fresh dataset? | The same seed and row logic, so the known answers (the March drop from Germany's wholesale channel, the five golden values) stay true and the new layer can be checked against the old file. |
| Q-B | How is the lake built? | A new command, `init-lake --as-of DATE`, beside `init-data`; default date is the last arrival day (2026-05-14). |
| Q-C | When do customers and products arrive? | All on 2026-01-01. Customers joining over time is deferred. |
| Q-D | When is a month complete? | When its last day is on or before the "as of" date. As of 30 April, April's orders are complete though its refunds are not; `freshness` and the stated date carry that. |
| Q-E | May the build reuse the old generator's code? | Yes: the design phase picks how (import it, or move the row logic to a shared module), with no change to what `init-data` produces. The arbiter rules on the choice. |

## 7. Risks

| Risk | Likelihood | Effect | Answer |
|---|---|---|---|
| A curated view stores the Parquet path it was made with, so moving the folder breaks the file | Certain | Queries fail after a move | Build writes absolute paths; rebuilding is one command; README says so |
| Sums differ from the old file by rounding (Parquet round trip, order of addition) | Low | R-004's figures miss by a cent | Tests compare to the cent; design checks this before code |
| Reusing the generator changes the old warehouse by accident | Low | Golden answers move | R-009; a test compares the old file's row counts before and after |
| A complete-looking April hides refunds still to come | Certain | A reader takes April net revenue as final | Q-D; the metric layer must state the "as of" date (design section 3) |

## 8. Security

No callouts. No network, secret, model or user input beyond one date argument (N-4). Files are written only under a project folder that git ignores (N-1). Categories: injection: no concern (date parsed, table names fixed in code); secrets N/A; access control N/A; path traversal: no concern (paths built from a parsed date and fixed names). The security review still runs unless deferred.

## 9. Completeness

Problem specific: yes. Requirements testable: 11 of 11. Scope and deferred explicit: yes. Success measure: the March figures to the cent, the row counts, and the refused write, by `pytest`. Open questions blocking design: none.
