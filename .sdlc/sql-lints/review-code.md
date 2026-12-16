# Code review: sql-lints

> 2026-12-15, on `feature/sql-lints` at `25ba749` against `main` (`git diff main...HEAD`). Written by Claude Fable 5.2; reviewed by Claude Opus 5.5, so the reviewer is a different model from the writer (`.sdlc/config.yaml` has no `models.review`; the user's brief named this reviewer). No model was called and no key was read. `evals/results/` and `runs/` were not opened.

## TL;DR

- **Approve with follow-ups.** No Critical or Major finding. The most important finding is #1: a column in the select list of a subquery *inside* a `WHERE` counts as a filter, so it can silence the status warning on a query that never filters status.
- Findings: **0 Critical, 0 Major, 5 Minor, 3 Nit.**
- Nothing must change before merge. The Minor findings are a narrow false negative, two false positives that are not in the README's known limits, and two test gaps; each fix is a few lines.

## Verdict: Approve

## Summary

`harness/sql_tree.py` is small, plainly written and owns the tree's shape as the design asked; `lint_sql` keeps its signature, both sentences and the warn-only rule. No valid query raised out of `lint_sql` in 55 probes of unusual SQL. The tests are honest: 16 of 20 deliberate breaks fail the suite. What they miss are a nested join on the right-hand side, the narrow `except`, the order of two required-filter warnings (untestable with today's catalog) and `QUALIFY`, which no decision covers.

Verification status: verify run-1 green (`25ba749` records it; suite 983 passed, app up, smoke 5 of 5). The reviewer re-ran the whole suite at `25ba749`: **983 passed**. The real-model run is the user's (Q-E). Security review was skipped by the user (spec found no callouts); there are no security findings to answer. Not AI-driven: no evals.

## Findings

| # | Severity | Category | File | Line | Finding | Suggested fix |
|---|---|---|---|---|---|---|
| 1 | Minor | correctness (false negative) | `harness/sql_tree.py` | 47-48 | `condition_columns` takes every `COLUMN_REF` anywhere under a `where_clause`, including the select list, `GROUP BY` and `ORDER BY` of a subquery inside it. `SELECT count(*) FROM fact_orders o WHERE o.order_id IN (SELECT status FROM dim_customer)` returns `[]` although status is never filtered. The README says a name in the select list does not count. | In the walk over a condition, do not descend into a nested `SELECT_NODE` (its own `where_clause`/`having` is already reached by the outer `_nodes(tree)` walk). Add the query above to TC-002's "ignores" list. |
| 2 | Minor | correctness (false positive) | `harness/sql_tree.py` | 54, 81-82 | `SEMI JOIN` and `ANTI JOIN` of `fact_order_lines` and `fact_refunds` give the fan-out warning, yet neither join can multiply rows. Not in the README's known limits. | In `direct_joins`, skip `JOIN` nodes whose `join_type` is `SEMI` or `ANTI` (the key exists in 2.0.1's tree), with a test; or add a README limit line. |
| 3 | Minor | docs / correctness | `harness/sql_tree.py` | 12 | A status condition in `QUALIFY` (`SELECT * FROM fact_orders QUALIFY status = 'completed'`) still gets the status warning. D-5 lists `FILTER` and `CASE WHEN` as known false warnings but not `QUALIFY`, so the README's limits are incomplete. | Smallest: add `QUALIFY` to the README's first known-limit line. Alternative (user's call, Q-B names three clauses): add `"qualify"` to `CONDITION_KEYS`. |
| 4 | Minor | test coverage | `tests/test_sql_lints.py` | 88-92 | Every TC-003 chain nests on the left. A break that reads only a base table on a join's right side (so `x JOIN (l JOIN r)` loses the pair) passes all tests. The code is right today (checked by hand). | Add `"SELECT 1 FROM dim_customer c JOIN (fact_order_lines l JOIN fact_refunds r USING (order_id)) ON true"` to TC-003's parameters. |
| 5 | Minor | test coverage | `tests/test_sql_lints.py` | 205-212 | The design says only `UnreadableSql` is caught "so a bug in the lint code still fails loudly in tests". Widening the `except` in `lint_sql` to `Exception` passes every test. | Add a test that monkeypatches `sql_tree.tables_read` to raise `KeyError` and asserts `lint_sql` raises it. |
| 6 | Nit | correctness (false negative) | `harness/sql_tree.py` | 76-83 | `fact_order_lines l, LATERAL (SELECT amount FROM fact_refunds r WHERE r.order_id = l.order_id)` repeats each refund per line, but gives no fan-out warning: the lateral side is a subquery, which D-6 does not enter. Consistent with the approved design; not named in the README. | Name it with the deferred "carried through a subquery" limit in the README. |
| 7 | Nit | behaviour | `harness/sql_tree.py` | 36 | `DESCRIBE SELECT * FROM fact_orders` and `SUMMARIZE fact_orders` pass `check_statement` as `SELECT` and get the status warning, though they report no filtered figures. Harmless. | None needed. |
| 8 | Nit | test coverage | `tests/test_sql_lints.py` | 222-225 | D-8's table-name order among required-filter warnings is unpinned (dropping `sorted` passes); the catalog has only one required filter, so no test can see it today. | None now; add a test if a second required filter is added. |

## Answers to the open points of the brief

**Every test body read; deliberate breaks.** All 41 tests in `tests/test_sql_lints.py` were read; each pins what its name claims (TC-019 checks that README phrases are present, not that they are true, which the name states). Twenty breaks were made in a scratch copy (`git archive HEAD`, outside the repo), each run against `test_sql_lints.py`, `test_guardrails_and_checks.py` and `test_agent_as_of.py`:

| Break | Caught? |
|---|---|
| Select-list columns counted as conditions | Caught (4 failed) |
| `direct_joins` enters subqueries | Caught (2) |
| Stop lower-casing names | Caught (3) |
| Drop the `USING` columns | Caught (1) |
| Swallow the skip warning (`return []`) | Caught (2) |
| Drop `HAVING` | Caught (2) |
| Drop `JOIN ... ON` | Caught (2) |
| Only a base table on a join's right side | **Survived** (#4) |
| Old fan-out rule (both tables used anywhere) | Caught (1) |
| Unsorted required-filter warnings | **Survived** (#8, unobservable today) |
| First entry of `column_names` instead of last | Caught (7) |
| Skip message drops DuckDB's reason | Caught (2) |
| No `error: true` check | Caught (2) |
| No `statements` check | Caught (2) |
| `tables_read` only at top level | Caught (9) |
| Required-filter lint switched off | Caught (13) |
| Non-string names accepted | Caught (1) |
| `except Exception` in `lint_sql` | **Survived** (#5) |
| SQL formatted into the statement, not bound | Caught (19) |
| `QUALIFY` counted as a condition | **Survived** (#3: no decision covers it, so nothing pins it either way) |

16 of 20 caught.

**The 13 tests that passed before the code.** They are C-7 (TC-011), TC-012 (5), TC-013 (5), TC-015 and TC-016. They are worth keeping: they are the regression half of the change. TC-013 caught 4 of the breaks above, TC-012 caught 3, TC-015/016 pin both sentences in full and their order. A test that passes on old code and new code is what R-005 and R-004 ask for.

**Shape assumptions in `harness/sql_tree.py`.** `read` checks the top level (dict, `error`, `statements` list). `_name`, `_list` and `_column` check every value they use, and `_joined_tables` checks that each side of a join is a dict. `_nodes` only yields dicts and ignores other values, so an unknown key or node kind is safe. `node.get(...)` on dicts never raises. `_parse` assumes `fetchone()[0]` is a JSON string; `json_serialize_sql` always returns one, and a `None` would raise `TypeError`, not `UnreadableSql`. That case is not reachable on 2.0.1 and is left unremarked as a finding. No assumption left unchecked can raise on valid SQL.

Unusual SQL, run against `lint_sql` (none raised):

| SQL | Result |
|---|---|
| `UNION` both halves filtered / one half unfiltered | lints correctly / no warning (known, deferred limit) |
| `INTERSECT` unfiltered | status warning, correct |
| `UNION` of the pair's halves | no warning, correct |
| `VALUES`, joined `VALUES` with `ON o.status = v.s` | correct |
| Table functions `range`, `read_parquet`, `unnest` | correct |
| `PIVOT` (standalone and in `FROM`), `EXPLAIN` | skipped with a warning, and unreachable: `check_statement` refuses them (`MULTI`, `EXPLAIN`) |
| `UNPIVOT` | correct |
| `LATERAL` with the pair | no warning: wrong (#6, within D-6) |
| `LATERAL` filtering status | correct |
| `SEMI`, `ANTI` joins of the pair | fan-out warning: wrong (#2) |
| `POSITIONAL`, `ASOF`, `NATURAL`, `CROSS`, `ON true` joins | fan-out warning, correct |
| `WINDOW` clause; `PARTITION BY status` without a filter | correct |
| `QUALIFY status = ...` | status warning: wrong (#3) |
| Recursive `WITH`, filtered and not | correct |
| Quoted table and column names, schema- and catalog-qualified names | correct |
| `FROM`-first (`FROM fact_orders SELECT count(*)`, bare `FROM fact_orders`) | correct |
| Subquery select list inside `WHERE` holding `status` | no warning: wrong (#1) |
| `EXISTS` with the pair | no warning, correct (no fan-out) |
| `WITH` block carrying a table, then joined to its pair | no warning (known, deferred limit) |
| `COLUMNS('status')` in `WHERE` | status warning (rare false positive, not listed) |
| Lambdas, `TABLESAMPLE`, `ORDER BY`/`GROUP BY status`, `* EXCLUDE (status)`, `?` and `$1` parameters | correct |
| `DESCRIBE`, `SUMMARIZE`, `SHOW TABLES` | pass the guardrail; status warning on the first two (#7) |

**`lint_sql('')` and a comment-only string return `[]`.** Confirmed unreachable. `harness/tools.py:185` runs `run_query` before `lint_sql` (`:188`), and `run_query` calls `check_statement` first (`harness/sql_runner.py:73`), which raises `QueryRejected("Send exactly one statement; got 0.")` (`:65-66`); `duckdb.extract_statements` returns 0 statements for both `''` and `'-- x'` (run here). `run_sql` returns that error before any lint. Not a finding.

**README statements, each tested against the code.** True: lints run after `run_sql` and only warn (`tools.py:185-188`); `query_metric` is not linted; the query is parsed, not run (TC-004, `no_such_table` parses); alias, string and comment don't count (C-1, C-2, C-5); the four clauses `WHERE`, `HAVING`, `ON`, `USING`; a condition in any subquery or `WITH` counts; the value is not checked; join, comma join and chain with other tables between warn; summed subqueries joined give none; the skip sentence and that the result returns as usual; all five known limits reproduce. Incomplete, not false: `QUALIFY` (#3), `SEMI`/`ANTI` (#2) and `LATERAL` (#6) are not listed, and "a name in the select list does not count" has the exception of #1.

**Code limits, measured (AST, no radon installed).** Files: `sql_tree.py` 103 lines, `checks.py` 71. Longest function `lint_sql` 24 lines; most complex `lint_sql`, about 9 counting each comprehension; next `condition_columns` 7. Deepest nesting 2 in the changed code; parameters at most 1. All within limits. Comments say why (D-1, D-2/D-3, R-007, D-8, the `column_names` shape). Exceptions: `read` catches `duckdb.Error` only and re-raises it as `UnreadableSql`; `lint_sql` catches `UnreadableSql` only and surfaces it as a warning. Nothing swallowed, only the errors the design names.

**Invariants I-1 to I-6.** I-1 kept: `git diff main...HEAD` under `tests/` adds `test_sql_lints.py` only; no file deleted or modified. I-2 kept: the new tests use local DuckDB and the `curated_lake` fixture only. I-3 kept (above). I-4 kept: both sentence lines in `checks.py` are unchanged context in the diff and TC-015 pins them in full; `harness/tools.py` diff is 0 bytes; no prompt, tool text, guardrail, result check, answer gate or scorecard file is in the diff. I-5 kept: no dependency file changed; `duckdb` was already a dependency. I-6 kept: `lint_sql` returns a list and is only appended to `result.warnings`.

**R-008 has no contract goal.** It does not matter for this branch. `README.md` is in G-3's modules, the T-002 arbiter traced the README to `lint_sql`, and TC-019 plus this review's checks cover it. For the next contract, name docs in a goal's checks so the arbiter has a goal to cite.

## Coverage

### Requirements

| Requirement | Tested | Built | Gap |
|---|:-:|:-:|---|
| R-001 | Yes | Yes | |
| R-002 | Yes | Yes | #1 (subquery select list under `WHERE`), #3 (`QUALIFY`) |
| R-003 | Yes | Yes | #2 (`SEMI`/`ANTI`), #4 (right-nested join untested) |
| R-004 | Yes | Yes | |
| R-005 | Yes | Yes | |
| R-006 | Yes | Yes | |
| R-007 | Yes | Yes | #5 (narrow `except` unpinned) |
| R-008 | Yes (presence only) | Yes | #3, #2, #6 limits not listed |

### Test plan

| Case | Has a test | Passes | Notes |
|---|:-:|:-:|---|
| TC-001 to TC-019 | Yes | Yes | 41 tests; TC-018's `tools.py` half checked by command here (0-byte diff) |

## Architecture

The repo keeps its layer map in the README's "Where each harness layer lives" table; `harness/sql_tree.py` was added to the Verification row (D-1). No new dependency or data store. No ADR contradicted.

## Verdict Rationale

Approve: no Critical or Major finding. The behaviour the spec asked for holds on all six cases and every metric, no valid SQL raises, and the tests catch the breaks that matter. The Minor findings are edge cases of a warn-only lint that the README can name, plus two test additions.

## What this review could not check

- A real-model run (the user's, Q-E).
- Cyclomatic complexity with a standard tool: no `radon` or linter is installed; the counts are from an AST walk.
- DuckDB versions other than 2.0.1.

## Hand-off to PR Plan

Nothing is pushed and the project has no CI; the branch merges locally on the user's word. One concern, one change: suggested as a single merge of `feature/sql-lints`. Files out of scope: none.

## Fix round (2026-12-16)

On `fix/sql-lints-review`, cut from `main` at `7885b76` (the feature branch is already merged; the user approved the fix round on this new branch: "Yes, start fixes"). Written by Claude Fable 5.2. No model was called and no key was read. Whole suite: **991 passed** (983 before, 8 new).

| # | Outcome | What changed |
|---|---|---|
| 1 | Fixed (code, test-first) | `condition_columns` now walks each condition with `_own_nodes`, which stops at a subquery written inside it (`class: SUBQUERY`, key `subquery`). The nested query's own `WHERE`, `HAVING` and joins still count, because `condition_columns` visits every node of the tree (Q-B). Tests: `... WHERE o.order_id IN (SELECT status FROM dim_customer)` gives the status warning (failed first: `[] == [STATUS_WARNING]`); `... WHERE order_id IN (SELECT order_id FROM fact_orders WHERE status = 'completed')` gives none; three queries added to TC-002's "ignores" list (subquery under `WHERE`, `ON` and `HAVING`), all three failed first. No requirement or design decision changed. |
| 2 | README only | Known limit added: a `SEMI` or `ANTI` join of the pair still gets the fan-out warning. Code unchanged: R-003 says "any join type". |
| 3 | README only | Known limit added: a filter in `QUALIFY` still gets the status warning. Code unchanged: Q-B names three clauses. |
| 4 | Test added; passed without a code change | The reviewer's query (`dim_customer c JOIN (fact_order_lines l JOIN fact_refunds r ...)`) could not join TC-003's parameters as suggested: that test asserts exactly one join holds the pair, and here two do (the inner join and the outer one), which is correct. It has its own test (two joins hold the pair; `lint_sql` gives the fan-out warning once). That query alone does not catch the reviewed break ("only a base table on a join's right side"), because the inner join still holds the pair; so `fact_order_lines l JOIN (dim_customer c JOIN fact_refunds r ON true) ON true` was added to TC-003's parameters, where the pair exists only across the outer join. With the break applied in a scratch copy, both new tests fail. |
| 5 | Test added; passed without a code change | `tables_read` patched to raise `KeyError`; `lint_sql` must raise it. With `except Exception` applied in a scratch copy, the test fails. |
| 6 | README only | Known limit added: a `LATERAL` subquery joining the pair is not caught. Code unchanged (D-6). |
| 7 | Left alone | As the review suggested. |
| 8 | Left alone | Unobservable with one required filter in the catalog. |

README lines added under "Known limits", each run through `checks.lint_sql` (`QUALIFY status = 'completed'`: status warning; `SEMI JOIN` and `ANTI JOIN` of the pair: fan-out warning; comma `LATERAL` and `JOIN LATERAL` of the pair: no warning). TC-019 gained three phrases and lost none.

Limits after the change: `harness/sql_tree.py` 116 lines; `_own_nodes` 11 lines, nesting 2, one parameter. `harness/checks.py` and `harness/tools.py` are unchanged.

Not checked: a real-model run; cyclomatic complexity with a standard tool (none installed); DuckDB versions other than 2.0.1.
