# Tasks and test plan: sql-lints

> Status: approved by the user on 2026-12-15 ("Yes"), including the commit of this file and the start of T-001. Arbiter (Sonnet): P-1 to P-3 and P-5 to P-7 inside, P-4 edge; its additions (the `_parse` seam, P-8, TC-018, the wider TC-019) are folded in. Spec: feature-spec.md (amended 2026-12-15). Design: technical-design.md (D-1 to D-12, approved 2026-12-15).

## TL;DR

- **2 tasks**, each test-first and each one slice: T-001 changes how the lints decide; T-002 documents it.
- **Critical path**: T-001 → T-002.
- **Most risk**: T-001 (reading DuckDB's parse tree; the two existing lint tests must pass unedited).
- All tests are offline. No existing test is edited.

| ID | Task | Needs | Size | Status |
|---|---|---|---|---|
| T-001 | The lints decide from the parsed query | - | M | done (2026-12-15) |
| T-002 | README says what the lints read and what they miss | T-001 | S | done (2026-12-15) |

## User flows

| ID | Flow | Result |
|---|---|---|
| F-1 | The model runs SQL that reads `fact_orders` with no status condition, or joins `fact_order_lines` to `fact_refunds` directly | The `run_sql` result carries the matching warning, worded as today |
| F-2 | The model runs correct SQL that only mentions a table or column name in an alias, a string or a comment, or sums each table before joining | No lint warning |
| F-3 | The query ran but its tree cannot be read | One warning, `SQL lints were skipped: <reason>`; the result is returned as usual |

## Plan decisions

| ID | Decision | Why |
|---|---|---|
| P-1 | Two tasks. The tree reader and the rewritten `lint_sql` are one task, not two | A reader with no caller is not a slice the user can see; the user asked (2026-12-14) for the suite to run per logical slice |
| P-2 | The test plan is folded into this file | Same as model-retry; one small feature |
| P-3 | The R-004 test loads `metrics.toml` and lints the SQL from `metric_query.build_sql` for each metric, plain and with `every`, `compare`, `slice_by` and `where` | The same SQL the harness runs; no copy of it in the test |
| P-4 | The "tree cannot be read" tests use real broken SQL for the DuckDB error, and replace `sql_tree`'s parse step with a stub for the unexpected-shape case. The seam is one private function, `sql_tree._parse(sql)`, which returns DuckDB's JSON as a dict; `read` calls it and checks the result. Tests patch `_parse`; no product API is added | R-007 asks for "a parse step made to fail"; arbiter: edge, the design named no seam |
| P-5 | Verify's command-line run is a short script in the scratchpad that calls `lint_sql` on the six cases and on each metric's built SQL and prints the warnings | The contract's `verified_means`; nothing test-only is added to the product |
| P-6 | No existing test is edited. If one fails, the build stops and reports | I-1; the arbiter traced both existing lint tests through the design and they pass |
| P-8 | The new tests use the curated names and must not use the `warehouse_tables` fixture, which swaps in the old table names. TC-017 builds its toolbox as `tests/test_agent_as_of.py` does (`curated_lake`, `connect`, `Toolbox`) | Arbiter's check of the fixtures |
| P-7 | The two warning sentences are pinned by a new test that compares each whole sentence with today's text | R-005 and I-4 say "character for character"; the existing tests check only fragments |

## T-001: The lints decide from the parsed query

**Covers:** R-001 to R-007, D-1 to D-11 · **Flows:** F-1, F-2, F-3 · **Tests:** TC-001 to TC-018

| File | Change |
|---|---|
| `tests/test_sql_lints.py` (new) | TC-001 to TC-018 |
| `harness/sql_tree.py` (new) | `read`, `tables_read`, `condition_columns`, `direct_joins`, `UnreadableSql` (D-1 to D-7) |
| `harness/checks.py` | `lint_sql` built on `sql_tree`; `tables_in` removed; warnings in a fixed order (D-8, D-9). `TABLES` and `FAN_OUT_PAIRS` are still read from `checks` at call time |

| Test | Proves | Covers |
|---|---|---|
| TC-001 | `tables_read`: C-1 gives `fact_order_lines` only and C-2 `dim_customer` only; tables inside a subquery and a `WITH` block are found; names are lower-cased | R-001, D-4 |
| TC-002 | `condition_columns`: a column in `WHERE`, `HAVING`, `ON` and `USING` is found at any depth; one only in the select list, in `FILTER (WHERE ...)` or in `CASE WHEN` is not | R-002, D-5 |
| TC-003 | `direct_joins`: a join, a comma join and a three-table chain each give one set holding the pair; the two sides of a join of subqueries do not | R-003, D-6 |
| TC-004 | `read`: SQL holding quotes and a semicolon inside a string parses; a query on a table that does not exist parses (nothing is run) | D-2, D-3 |
| TC-005 | `read` raises `UnreadableSql` with DuckDB's message for broken SQL, and with "unexpected parse tree" when the parse step returns a tree without statements | R-007, D-7 |
| TC-006 | C-1: no warning (text version: fan-out warning) | R-006 |
| TC-007 | C-2: no warning (text version: status warning) | R-006 |
| TC-008 | C-3: no warning (text version: fan-out warning) | R-006 |
| TC-009 | C-5: status warning (text version: none) | R-006 |
| TC-010 | C-6: status warning (text version: none) | R-006 |
| TC-011 | C-7: fan-out warning (text version: also right; must stay right) | R-006 |
| TC-012 | A status condition in `WHERE`, `HAVING`, `ON` or inside a `WITH` block gives no warning; upper-case SQL too | R-002 |
| TC-013 | Each metric in `metrics.toml` except `all_orders`: built SQL, plain and with options, gives `[]`. `all_orders` gives exactly the status warning | R-004, D-10 |
| TC-014 | `lint_sql` returns exactly one `SQL lints were skipped: ...` warning, and raises nothing, for broken SQL and for a stubbed unreadable tree | R-007 |
| TC-015 | Both warning sentences equal today's text in full | R-005, P-7 |
| TC-016 | A query that earns both warnings returns the status warning first, then fan-out, on repeated calls | D-8 |
| TC-017 | Through the toolbox: `run_sql` on C-5 returns the status warning in the result the model reads, and on C-1 no lint warning | F-1, F-2; `tools.py` unchanged |
| TC-018 | `checks` no longer has `tables_in`; `harness/tools.py` has no diff against `main` (checked by command at the task's end, not by a test) | D-9, D-2 |

Also required: the whole suite green with `tests/test_guardrails_and_checks.py` and `tests/test_agent_as_of.py` unedited (P-6).

**Status:** done 2026-12-15. TC-001 to TC-018 pass (40 tests in `tests/test_sql_lints.py`); whole suite 982 passed; no existing test edited; `git diff main -- harness/tools.py` is empty.

**Files changed:** `harness/sql_tree.py` (new), `harness/checks.py`, `tests/test_sql_lints.py` (new).

**Build notes:**
- Seams tested through: `sql_tree.read`, `tables_read`, `condition_columns`, `direct_joins`; `checks.lint_sql`; `Toolbox.run_sql`. `sql_tree._parse` is the one patched seam (P-4).
- The tree matched the design's description. `direct_joins` returns one set per `JOIN` node as designed, so a chain `a JOIN b JOIN c` gives two sets (the whole chain and the inner join); `lint_sql` asks whether any set holds a pair, so each pair still warns once.
- Beyond the design's wording: `read` also covers a `duckdb.Error` raised by the parse step (collapsed to one line), and the readers raise `UnreadableSql("unexpected parse tree")` for a table, column or join node of the wrong shape, by explicit checks and not by catching `KeyError` or `TypeError`.
- Red first: 27 of the 40 new tests failed before the code was written. The 13 that passed against the text version pin behaviour it already had: C-7 (TC-011), TC-012, TC-013, TC-015 and TC-016.
- Not run: BoB's guard script (not found on this machine) and a linter for the code limits (the project has none); the limits were checked by reading.

## T-002: README says what the lints read and what they miss

**Covers:** R-008, D-12 · **Tests:** TC-019

| File | Change |
|---|---|
| `tests/test_sql_lints.py` | TC-019 |
| `README.md` | A short section on the SQL lints: they read the parsed query; what each looks at; the five known limits from the design. The architecture table's Verification row names `harness/sql_tree.py` |

| Test | Proves | Covers |
|---|---|---|
| TC-019 | The README names the parsed query, both lints, the skip warning, `harness/sql_tree.py`, and each of the five known limits | R-008 |

**Status:** done 2026-12-15. TC-019 passes (41 tests in `tests/test_sql_lints.py`); whole suite 983 passed; no existing test edited; no production code changed.

**Files changed:** `README.md`, `tests/test_sql_lints.py`.

**Build notes:**
- Seam tested through: the text of `README.md`, read by TC-019 inside the new section "SQL lints: what they read and what they miss" and in the architecture table's Verification row. It catches a missing statement; it cannot tell whether a statement is true, so each one was also run against `checks.lint_sql` by hand (17 queries: the five limits, an alias, a string and a comment, a comma join, a chain, a subquery condition, a wrong value, broken SQL).
- Red first: TC-019 failed on its first assertion, the section heading missing from the README, before the README was edited.
- Beyond the task's list, all true of the code: the section says a condition inside any subquery or `WITH` block counts as filtering the table (the T-001 arbiter's suggestion; R-002, D-5), that the compared value is not checked, that `query_metric` results are not linted (`tools.py`), and that lints only warn (I-6).
- Not run: BoB's guard script and a linter, as in T-001.

## Requirement and decision map

| Item | Task | Tests |
|---|---|---|
| R-001 | T-001 | TC-001, TC-006, TC-007 |
| R-002 | T-001 | TC-002, TC-009, TC-010, TC-012 |
| R-003 | T-001 | TC-003, TC-008, TC-011 |
| R-004 | T-001 | TC-013 |
| R-005 | T-001 | TC-015 and the two existing tests |
| R-006 | T-001 | TC-006 to TC-011 |
| R-007 | T-001 | TC-005, TC-014 |
| R-008 | T-002 | TC-019 |
| D-1, D-9 | T-001 | TC-001 to TC-003 (the module exists); TC-018 |
| D-2, D-3 | T-001 | TC-004, TC-018 |
| D-4 | T-001 | TC-001, TC-012 |
| D-5 | T-001 | TC-002 |
| D-6 | T-001 | TC-003 |
| D-7 | T-001 | TC-005, TC-014 |
| D-8 | T-001 | TC-016 |
| D-10 | T-001 | TC-013 |
| D-11 | T-001 | the new file; the two existing tests unedited |
| D-12 | T-002 | TC-019 |
