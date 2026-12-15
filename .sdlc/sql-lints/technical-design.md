# sql-lints — Technical Design

> Written for the engineer who builds it; readable in 10 minutes. Spec: [`feature-spec.md`](./feature-spec.md) (approved 2026-12-07, amended 2026-12-15). Contract: [`goal-contract.yaml`](./goal-contract.yaml).

| Field | Value |
|:------|:------|
| **Author / Reviewers** | Claude (Fable 5.2) / the user; arbiter Sonnet |
| **Status** | Approved by the user 2026-12-15 ("Approved"), with R-004 reworded to except `all_orders` (D-10) and `harness/sql_tree.py` and `tests/test_sql_lints.py` added to the contract's G-1 and G-2 |
| **Feature flag** | None |

## TL;DR

- A new module, `harness/sql_tree.py`, asks DuckDB to parse the query (`json_serialize_sql`) and answers three questions from the tree: which tables are read, which columns appear in a condition, and which tables are joined directly.
- `checks.lint_sql(sql)` keeps its name, its signature and both warning sentences. It builds the warnings from those three answers instead of searching the text. `checks.tables_in` is removed (no other caller).
- If the tree cannot be produced or read, `lint_sql` returns one warning that the lints were skipped. Nothing is blocked.
- No new dependency. `harness/tools.py` is not changed.
- A prototype of this design, run on 2026-12-15, gives the required result on all six cases and on the built SQL of every metric but one. That one (`all_orders`) is excepted from R-004 by the user's ruling: D-10.

## How it works

```mermaid
flowchart LR
    T[tools.run_sql: query has run] --> L[checks.lint_sql]
    L --> P[sql_tree.read: DuckDB parses the text]
    P --> A[tables read]
    P --> B[columns in conditions]
    P --> C[sets of tables joined directly]
    A & B --> F[required-filter warnings]
    C --> O[fan-out warnings]
    P -- error or unknown shape --> S[one 'lints skipped' warning]
```

*Caption: one parse per `run_sql` call; the lints only add warnings to the result the model reads.*

### What the tree looks like (DuckDB 2.0.1, checked)

- `json_serialize_sql(?)` returns `{"error": false, "statements": [{"node": {...}}]}`, or `{"error": true, "error_message": "..."}` for text it cannot parse. It does not run the query and touches no table.
- A table read is a node with `"type": "BASE_TABLE"` and a `table_name`, wherever it sits: `from_table`, a subquery, or a `WITH` block under `cte_map`.
- A join is a node with `"type": "JOIN"`, a `left`, a `right`, a `condition` and `using_columns`. A chain `a JOIN b JOIN c` is nested joins. A comma join is also a `JOIN` node.
- A select node carries `where_clause` and `having`. A column in an expression is a node with `"class": "COLUMN_REF"` and `column_names` (the last entry is the column).

### The three readers (`harness/sql_tree.py`)

| Function | Returns | Rule |
|---|---|---|
| `read(sql)` | the tree | Parses with a short-lived in-memory connection and the SQL as a bound parameter. Raises `UnreadableSql(reason)` on a DuckDB error, an `error: true` tree, or a tree without `statements`. |
| `tables_read(tree)` | set of lower-case table names | Every `BASE_TABLE` node at any depth (R-001). |
| `condition_columns(tree)` | set of lower-case column names | Every `COLUMN_REF` under a `where_clause`, a `having`, or a join's `condition`, plus a join's `using_columns` (R-002, Q-B). |
| `direct_joins(tree)` | list of sets of table names | For each `JOIN` node: the base tables reached through `left` and `right` without entering a subquery (R-003, Q-C). |

All three walk the tree with one private generator that yields every dict node. Names are compared in lower case, as today.

### `checks.lint_sql`

```python
def lint_sql(sql: str) -> list:
    try:
        tree = sql_tree.read(sql)
        used, filtered, joins = sql_tree.tables_read(tree), sql_tree.condition_columns(tree), sql_tree.direct_joins(tree)
    except sql_tree.UnreadableSql as unreadable:
        return [f"SQL lints were skipped: {unreadable}"]
    ...  # the two loops of today, over `used`/`filtered` and `joins`
```

`sql_tree` turns the errors it expects (`duckdb.Error`, a missing key, a wrong type) into `UnreadableSql`; nothing else is caught, so a bug in the lint code still fails loudly in tests.

## Decision Log

Each decision was put to the arbiter (Sonnet) against the contract before it reached the user.

| # | Decision | Chosen | Rejected alternative | Why | Verdict |
|---|----------|--------|----------------------|-----|---------|
| D-1 | Where the tree reading lives | New module `harness/sql_tree.py` (about 70 lines); `checks.py` keeps the warning sentences and the catalog lookups | Everything in `checks.py` | The spec's risk answer wants one module to own the tree's shape; `checks.py` already holds three concerns. Needs `harness/sql_tree.py` added to G-1's modules in the contract | edge (new module is in no goal's list; the user adds it to G-1) |
| D-2 | Connection for parsing | A new in-memory `duckdb.connect()` per call, closed after | The tool's read-only lake connection | Keeps `lint_sql(sql)` at one parameter and `tools.py` unchanged; parsing needs no data; measured cost is about 15 milliseconds per query | inside |
| D-3 | How the SQL reaches the parser | Bound parameter: `SELECT json_serialize_sql(?)` | Formatting it into the statement | Spec section 8 requires it | inside |
| D-4 | Names | Lower-cased on both sides; `table_name` only, schema ignored | Case-sensitive match | Today's behaviour; DuckDB names are case-insensitive | inside |
| D-5 | What counts as a condition | `WHERE`, `HAVING`, `JOIN ... ON`, `USING`, at any depth. A condition inside `COUNT(*) FILTER (WHERE ...)` or `CASE WHEN` does not count | Counting any mention outside the select list | Q-B names the three clauses. The two forms left out are legitimate ways to filter, so they get a false warning; listed in "Known limits" | inside |
| D-6 | Fan-out reach | One `JOIN` node's own base tables, following nested joins but not subqueries. `a JOIN b JOIN c` counts a pair across the chain | Only the two sides of one join | Q-C says "the same FROM clause"; a chain is one FROM clause | inside |
| D-7 | Unreadable tree | `UnreadableSql` carries a short reason: DuckDB's own message, or "unexpected parse tree". Warning: `SQL lints were skipped: <reason>` | Returning no warnings | R-007, Q-D. A third warning sentence is new text the model can see; R-007 requires it | inside |
| D-8 | Order of warnings | Required-filter warnings in table-name order, then fan-out in catalog order | Set order, as today | Today's order can vary between runs; tests need a fixed one | inside |
| D-9 | `checks.tables_in` | Removed | Kept as a wrapper | Its only caller is `lint_sql` | inside |
| D-10 | R-004 and the metric `all_orders` | `all_orders` counts orders of every status by design, so its built SQL has no status condition and gets the status warning. Proposed: R-004 says "every metric except `all_orders`"; `all_orders` is asserted to warn, with a comment saying why. In practice `query_metric` results are never linted (`tools.py:178`), so the model never sees this warning from a metric | An exemption list in `checks.py`; or dropping R-004 | The spec's risk table says the user decides if a metric fails | outside; the user approved the rewording 2026-12-15 ("Approved") |
| D-11 | Tests | New file `tests/test_sql_lints.py`: the six cases, each with a comment stating what the text version returned; one test per reader; R-004 over `metrics.toml`; R-007 by making `read` fail. The two existing lint tests are not edited | Adding to `tests/test_guardrails_and_checks.py` | That file is already broad; I-1 | edge (new test file is not in G-2's list; the user adds it; both existing tests traced and pass unchanged) |
| D-12 | Docs | README: the lints section says they read the parsed query, what each looks at, and the known limits below | — | R-008 | inside |

Build constraints the arbiter's trace relies on: `lint_sql` reads `TABLES` and `FAN_OUT_PAIRS` from `checks` at call time (a test fixture swaps them), and `sql_tree.tables_read` returns every table name without filtering against the catalog.

## Known limits (go in the README)

- A filter written as `COUNT(*) FILTER (WHERE status = ...)` or `CASE WHEN status = ...` still gets the status warning (D-5).
- A `status` condition on `fact_order_lines` silences the warning for `fact_orders` (spec, known miss).
- A `UNION` with one unfiltered half is not caught (spec, deferred).
- A table carried through a subquery or `WITH` block and then joined to its pair is not caught (spec, deferred).
- A `WITH` block named like a curated view counts as that view.

## Prototype evidence (2026-12-15, `main` at `a72fbc7`)

| Query | Result |
|---|---|
| C-1, C-2, C-3 | no warning |
| C-5, C-6 | status warning |
| C-7, the two existing tests' joins, a comma join, a three-table chain | fan-out warning |
| Status in `WHERE`, `HAVING`, `ON`, inside a `WITH` block; upper-case names | no warning |
| `SELEC 1` | `skipped: syntax error at or near "SELEC"` |
| Built SQL of 10 of the 11 metrics, plain and with `every`, `compare`, `slice_by`, `where` | no warning |
| Built SQL of `all_orders` | status warning (D-10) |

## Requirement to file map

| Requirement | Change |
|---|---|
| R-001, R-002, R-003 | `harness/sql_tree.py` (new); `harness/checks.py` (`lint_sql` rewritten, `tables_in` removed) |
| R-004 | `tests/test_sql_lints.py` (new) |
| R-005 | `harness/checks.py`: the two sentences are not edited; existing tests untouched |
| R-006 | `tests/test_sql_lints.py` |
| R-007 | `harness/sql_tree.py` (`UnreadableSql`), `harness/checks.py` |
| R-008 | `README.md` |

## Security

Unchanged from the spec: the query has already run read-only; it is parsed again by the same engine, passed as a bound parameter, on an in-memory connection that holds no data. DuckDB's parse error text can quote part of the model's own SQL back to the model, which it already sees.
