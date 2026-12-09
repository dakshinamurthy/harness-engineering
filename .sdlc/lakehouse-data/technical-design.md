# Technical design: lakehouse-data

> Status: approved by the user on 2026-12-09 ("Yes, approve"), including the contract amendment naming `harness/curated.py`. Spec: `feature-spec.md` (approved). Every decision below was run as a prototype on the installed DuckDB 2.0.1 before being written down; its output is in section 6.

## TL;DR

Two new modules and one new command. `harness/lake.py` builds the raw and cleaned Parquet layers; `harness/curated.py` writes the read-only file of seven views for one "as of" date. The old generator is reused through its existing public function, so `harness/warehouse.py` is not edited at all.

```mermaid
flowchart LR
    W[build_warehouse: old file in a temp folder] --> RAW[lake.py: raw Parquet, one folder per arrival day]
    RAW --> CLEAN[lake.py: cleaned Parquet, test orders removed]
    CLEAN --> CUR[curated.py: seven views limited to the as-of date]
    CUR --> FILE[as_of=DATE.duckdb, opened read-only]
```

*Caption: the build, left to right. Only the last box is read by anything else.*

## 1. Decisions

| ID | Decision | Chosen | Why, and what was set aside |
|---|---|---|---|
| D-1 | How to reuse the old row logic (Q-E) | Call the existing `build_warehouse` into `<lake root>/tmp/`, created only after the date check and removed when the build ends; attach that file read-only, and copy its tables out with an arrival day added. | No edit to `harness/warehouse.py`, so `init-data` cannot change by accident (I-7, R-009). Set aside: importing its private row functions (reaches into another module's internals), and moving the row logic to a shared module (touches working code for no gain yet). |
| D-2 | Arrival day | Orders: `order_date`. Order lines: their order's `order_date`. Refunds: `refund_date`. Customers and products: `warehouse.START` (2026-01-01). | Spec R-002, Q-C. Derived in SQL from columns that already exist. |
| D-3 | Modules | `harness/lake.py` (raw and cleaned layers, the date check, the one public function `build_lake`) and `harness/curated.py` (the seven view definitions and writing the file). | Two concepts: moving files between layers, and the model the agent will read. The metric layer will depend on `curated.py` only. Set aside: one module (it would mix both and grow with every new curated table). |
| D-4 | Rebuild rule | Each run replaces `raw/` and `clean/` whole and replaces the curated file for the requested date. Curated files for other dates are left alone. | The data is fixed by the seed, so a rebuild gives identical files; a whole build takes about 1.3 seconds. Only the fixed names `raw`, `clean` and `tmp` under the lake root are ever deleted, never the root itself, and a symlink in their place is refused (N-1). |
| D-5 | Raw format | DuckDB `COPY ... (FORMAT parquet, PARTITION_BY (arrived))`, giving `raw/<table>/arrived=YYYY-MM-DD/*.parquet` (329 files). | The layout the design approved; no new dependency (I-5). |
| D-6 | Cleaned format | One file per table, `clean/<table>/<table>.parquet`, with the `arrived` column kept. Test orders and their lines removed; everything else unchanged. | W-1, R-003. Types already come typed from the source, so cleaning here is only the removal. |
| D-7 | Curated file | Views, not copied tables. Each view reads cleaned Parquet by absolute path with `arrived <= DATE '<as of>'`. `fact_orders` sums lines and refunds in two separate grouped blocks, then joins each to the order. | Views keep the file tiny and make "as of" a filter, not a copy. Separate blocks avoid the double-counting join by construction. |
| D-8 | The date and paths in SQL | View definitions cannot take bound parameters, so the date is written from a `datetime.date` object's ISO text, never from the user's string. Paths are resolved to absolute and any single quote is doubled by one helper. | N-4, I-8. A `date` object can only print as `YYYY-MM-DD`. |
| D-9 | Command | `harness init-lake [--as-of DATE]`. Lake root is the warehouse file's folder plus `lake` (so `data/lake/`), with no new setting in `harness.toml`. Default date: the latest arrival day found in raw. Prints `Lake written to <curated file path>`. | R-007, N-2. Runs after `load_config`, as `init-data` does. |
| D-10 | Errors | `lake.LakeError` for a date that is not a date or is before `START`; the message names the first valid day (2026-01-01); the command prints `harness: error: ...` and returns 1, before anything is written. `build_lake` makes the same check itself, so it holds for any caller. | R-008. Same one-line form the other commands use. |

## 2. Curated views (R-004, R-006)

| View | Columns | Notes |
|---|---|---|
| `fact_orders` | `order_id`, `customer_id`, `order_date`, `channel`, `status`, `gross_amount`, `refunded_amount`, `net_amount` | Amounts are 0, not null, for an order with no lines or refunds arrived |
| `fact_order_lines` | `order_line_id`, `order_id`, `product_id`, `quantity`, `unit_price`, `line_revenue` | `line_revenue = quantity * unit_price` |
| `fact_refunds` | `refund_id`, `order_id`, `refund_date`, `amount` | |
| `dim_customer` | `customer_id`, `name`, `country`, `region`, `segment` | |
| `dim_product` | `product_id`, `name`, `category`, `list_price` | |
| `dim_date` | `date`, `week` (its Monday), `month` (its first day), `quarter` (1 to 4), `year`, `month_is_complete` | One row per day from `START` to the "as of" date |
| `freshness` | `table_name`, `latest_arrival`, `row_count` | One row per cleaned table, as of the date |

## 3. Public interface

```python
# harness/lake.py
class LakeError(Exception): ...
def parse_as_of(text: str) -> date            # raises LakeError
def build_lake(root: Path, as_of: date | None = None) -> Path   # returns the curated file

# harness/curated.py
def write_curated(clean_root: Path, path: Path, as_of: date) -> Path
```

`harness/__main__.py` gains the `init-lake` sub-command and one branch in `main`. No other existing file changes, except `README.md`.

## 4. Tests (`tests/test_lake.py`, all offline)

| Test | Requirement |
|---|---|
| Row counts as of 2026-05-20 equal the old warehouse fixture's, less 85 test orders and their lines | R-001 |
| Raw `orders` has 2,292 rows; the 2026-05-14 folder exists for refunds only | R-002 |
| Cleaned `orders` has 2,207 rows and no test status | R-003 |
| March net revenue is 833,156.14 as of 31 March and 816,112.09 as of 30 April | R-004 |
| A `CREATE` and an `INSERT` through `sql_runner.connect` are refused | R-005 |
| April incomplete as of 15 April and complete as of 30 April; `freshness` shows refunds' latest arrival | R-006 |
| Building twice gives the same figures; default date is 2026-05-14 | R-007 |
| `2025-12-31` and `not-a-date` raise `LakeError`, and the lake folder stays empty | R-008 |
| A lake root whose path contains a single quote builds and reads | D-8 |
| After a build, the old warehouse fixture's row counts are unchanged | R-009 |

## 5. Risks carried from the spec

- **Moved folder.** Views hold absolute paths, so a moved `data/` needs `init-lake` run again. The README says so.
- **Rounding.** The prototype matches the old file to the cent on all three March figures at four dates.
- **Config needs a usable profile.** `init-lake`, like `init-data`, goes through `load_config`, which stops when the chosen profile's key variable is unset. Unchanged behaviour. Verification runs `harness --model local init-lake ...`, whose profile needs no key, so no real key is read or needed.
- **Function length.** `curated.py` builds each view in its own small function, so no function nears the 40-line limit.
- **"Tables" are views.** The spec says seven tables; they are views. The README says so.

## 6. Prototype output (2026-12-09)

| As of | March net | March gross | March refunds | Orders | Refunds | Write |
|---|---|---|---|---|---|---|
| 2026-03-31 | 833,156.14 | 869,165.25 | 36,009.11 | 1,666 | 90 | refused |
| 2026-04-15 | 816,268.48 | 869,165.25 | 52,896.77 | 1,936 | 108 | refused |
| 2026-04-30 | 816,112.09 | 869,165.25 | 53,053.16 | 2,207 | 131 | refused |
| 2026-05-20 | 816,112.09 | 869,165.25 | 53,053.16 | 2,207 | 145 | refused |

Whole build, four curated files: 1.25 seconds. Script: `/private/tmp/claude-501/s/073963734806/scratchpad/lake/proto.py` (scratch, not part of the feature).

## 7. Arbiter (Sonnet, 2026-12-09)

No decision outside the contract. Inside: D-2, D-4, D-5, D-6, D-7, D-8, D-10. Edge: D-1, D-3, D-9.

| Finding | Answer in this design |
|---|---|
| D-1: where the temporary copy of the old warehouse is written (I-6, N-1) | Under the lake root, after the date check, removed at the end (D-1, D-4) |
| D-9: R-007's printed path was not stated | Stated in D-9 |
| D-10: R-008's "names the first valid day" was not stated; the check lived only in the command | Stated in D-10; `build_lake` checks too |
| D-9: `load_config` can stop first when no key is set | Verification uses the `local` profile (section 5) |
| D-3: no goal's `modules` list names `harness/curated.py` | Needs a contract amendment, which is the user's: add `harness/curated.py` to G-1 and G-2 |
