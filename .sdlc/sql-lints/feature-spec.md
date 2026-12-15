# Feature spec: sql-lints

> Status: approved by the user on 2026-12-07 ("Yes, approve"), with Q-A to Q-E answered as recommended. Work type: enhancement. AI-driven: no (no prompt or tool text changes; the two warning sentences stay word for word).
> Amended on 2026-12-15 (user: "Yes"), because the lakehouse and metric layer changed the code after approval: curated table names throughout; R-004 reworded; C-4 dropped and C-7 kept as a case that must stay right; section 2 brought up to date. The answers Q-A to Q-E stand.
> Request, verbatim: "Yes, start spec" (2026-12-07), in answer to "Start `sql-lints` with the spec?". The feature was chosen by the user on 2026-12-07 as the third of four capabilities.

## TL;DR

The two SQL lints (a required filter is missing; two tables at different grains are joined) decide from the parsed query instead of searching its text. Five queries the text version gets wrong become tests, with one it gets right that must stay right. The shortcut that switched both lints off for a catalog metric's SQL is already gone (the metric layer removed it); the SQL the harness builds for a metric must pass the lints on its own.

```mermaid
flowchart LR
    Q[run_sql executes the query] --> P[DuckDB parses it to a tree]
    P --> L[lints read tables, joins and conditions from the tree]
    L --> W[warnings added to the result the model reads]
    P -- tree cannot be read --> S[one warning: lints skipped]
```

*Caption: the main path and the one error path. Lints only warn; they never block a query.*

## 1. Why

A lint that fires on a correct query teaches the model to ignore warnings, and one that stays silent on a wrong query gives false comfort. Run on 2026-12-07 against `main` (`eb5ffb2`), the lints of that day gave the wrong answer on all seven queries then listed. Rerun on 2026-12-15 against `main` (`a72fbc7`) with the curated table names, today's lints give the wrong answer on five of the six queries in section 3 (C-7 is already right). Evidence: the orchestrator's run of `checks.lint_sql` on each.

Business justification: **Adequate.** The cases are real output of today's code, not guesses; how often a real model writes such queries is not measured (no complete real-model scorecard exists yet).

## 2. What the code does today

| # | Today | Source |
|---|---|---|
| 1 | A table counts as used when its name appears as a word anywhere in the text: an alias, a string, a comment. | `harness/checks.py:18-20` |
| 2 | The required filter counts as present when the column's name appears as a word anywhere in the text. | `harness/checks.py:27-30` |
| 3 | Fan-out is warned whenever both tables of a pair are "used" (rule 1), however they are combined. | `harness/checks.py:31-37` |
| 4 | There is no metric shortcut any more: `query_metric` results are not linted at all, and the catalog holds no metric SQL. | `harness/tools.py:178`, `harness/catalog.py` |
| 5 | Lints run only on `run_sql`, after the query has executed, so the SQL always parses. Warnings are attached to the result the model reads. | `harness/tools.py:188` |
| 6 | The catalog names one required filter (`fact_orders.status`) and one fan-out pair (`fact_order_lines`, `fact_refunds`). | `harness/catalog.py:13`, `:42` |
| 7 | Two tests cover the lints. | `tests/test_guardrails_and_checks.py:43`, `tests/test_agent_as_of.py:140` |

## 3. The six cases (R-006)

| ID | Query | Today | Required |
|---|---|---|---|
| C-1 | `SELECT SUM(quantity) AS fact_refunds FROM fact_order_lines` | fan-out warning | none |
| C-2 | `SELECT 'fact_orders' AS source, COUNT(*) FROM dim_customer` | status warning | none |
| C-3 | Lines summed per order in one subquery (status filtered), refunds summed per order in another, then joined | fan-out warning | none |
| C-5 | `SELECT COUNT(*) FROM fact_orders -- status not filtered` | none | status warning |
| C-6 | `SELECT status, order_id FROM fact_orders` | none | status warning |
| C-7 | A subquery that joins `fact_order_lines` to `fact_refunds` directly, cross-joined to another subquery | fan-out warning (already right) | fan-out warning |

C-4 (a case built on the old catalog's `net_revenue` SQL text) was dropped on 2026-12-15: that text no longer exists.

## 4. Requirements (all P0)

| ID | Requirement | Given / when / then |
|---|---|---|
| R-001 | **Tables come from the parsed query.** A catalog table counts as used only when the query reads it in a `FROM` or `JOIN`, at any depth (subqueries, `WITH` blocks). | **Given** C-1 and C-2, **then** the tables read are `fact_order_lines` and `dim_customer` only. |
| R-002 | **Required filter.** For a table with `required_filter`, the warning appears when the table is read and no condition on that column exists in any `WHERE`, `JOIN ... ON` or `HAVING` of the query (Q-B). The value compared against is not checked. | **Given** C-5 and C-6, **then** the status warning. **Given** `... FROM fact_orders WHERE status = 'completed'`, **then** none. |
| R-003 | **Fan-out.** For each catalog pair, the warning appears when both tables are read as tables in the same `FROM` clause (joined directly, with any join type or a comma) (Q-C). | **Given** C-3, **then** none. **Given** C-7 and the existing tests' queries, **then** the fan-out warning. |
| R-004 | **Metric SQL passes.** The SQL the harness builds for each metric in `metrics.toml` except `all_orders` produces no lint warning. `all_orders` counts orders of every status by design, so its SQL gets the status warning (amended 2026-12-15, twice: the shortcut is already gone; `all_orders` excepted with the design, user: "Approved"). | **Given** each metric in `metrics.toml` except `all_orders`, **when** its built SQL is linted, **then** `lint_sql` returns `[]`. **Given** `all_orders`, **then** the status warning. |
| R-005 | **Same words.** Both warning sentences are unchanged, character for character. Lints still only warn. | **Given** the existing lint tests, **then** they pass unchanged. |
| R-006 | **Proof.** C-1 to C-3 and C-5 to C-7 are tests, each stating what the text version returned. All tests are offline. | **Given** no network, **when** `pytest` runs, **then** new and existing tests pass with no existing assertion changed. |
| R-007 | **Unreadable tree.** If the parsed tree cannot be produced or read, `lint_sql` returns one warning saying the lints were skipped and why, and the run goes on (Q-D). | **Given** a parse step made to fail, **then** exactly one warning naming the skip; no exception leaves `lint_sql`. |
| R-008 | **Docs.** The README says the lints read the parsed query, what each one looks at, and what it does not catch (section 5). | README updated. |

## 5. Out of scope, and deferred

- New lints or new catalog fields.
- Blocking a query: lints still only warn.
- Checking which `status` value is filtered (the catalog names only the column; a question about cancelled orders rightly filters another value).
- **Known miss:** `fact_order_lines` carries its own `status` column, so a query that filters `status` on the lines table but not on `fact_orders` gets no warning (Q-B counts any condition on a column of that name). Resolving a column to its table is not in this feature.
- **Deferred:** a table carried through a `WITH` block or subquery without being summed, then joined to its pair (missed by R-003).
- **Deferred:** checking each read of `fact_orders` separately (a `UNION` with one unfiltered half is missed by R-002).

## 6. Answers (user, 2026-12-07: "Yes, approve")

| ID | Question | Answer |
|---|---|---|
| Q-A | How to parse | DuckDB's own parser (`json_serialize_sql`, checked on the installed 2.0.1). No new dependency. |
| Q-B | What counts as filtered | Any condition on the column in a `WHERE`, `JOIN ... ON` or `HAVING`, anywhere in the query. |
| Q-C | How far fan-out looks | A direct join in one `FROM` only; the carried-through case is deferred. |
| Q-D | Unreadable tree | One warning that the lints were skipped; the run goes on. |
| Q-E | Real-model run | Build and verify offline; the user decides at the merge whether to run it or accept the gap. |

## 7. Risks

| Risk | Likelihood | Effect | Answer |
|---|---|---|---|
| DuckDB's tree format changes between versions | Low | Lints skipped, with a visible warning (R-007); tests fail on upgrade | Tests pin the behaviour; one module owns the tree's shape |
| The metric SQL does not pass the new rules | Low | R-004 would fail | Checked in design before any code; if it fails, the user decides (the definition of done allows keeping the exemption with a stated reason) |
| Warnings now reach the model on different queries | Certain | Pass rates may move either way | Q-E; `compare` shows it once a real run exists |

## 8. Security

No callouts. The SQL is already executed read-only before linting; parsing it again with the same engine adds no new input path, secret or network use. Categories: injection N/A (the query is passed as a bound parameter to the parse function, a design requirement), secrets N/A, access control N/A.

## 9. Completeness

Problem specific: yes. Requirements testable: 8 of 8. Scope and deferred explicit: yes. Success measure: the six cases and the metric SQL, by `pytest`. Open questions blocking design: none.
