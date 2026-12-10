# metric-layer: test plan

> Status: approved by the user on 2026-12-10 ("approve the plan and commit"). Stack: `backend-python` only (pytest, `.venv/bin/python -m pytest -q`). All cases offline: no model, network or key (N-1, I-2); every write goes to `tmp_path` (I-8). Fixture: one session-scoped lake built by `lake.build_lake` into `tmp_path` for 2026-05-14 and 2026-04-30, reusing the existing `warehouse_path` fixture.

## TL;DR

- 40 cases: 7 CLI end-to-end, 18 integration, 15 unit. All automated in pytest except 3 review checks and the user's real-model eval run.
- The P0 set (GD-001..GD-006 to the cent, injection refused, stamp and caveat, CLI exit 1 with no curated file) alone shows the MVP works.
- Every security finding the user kept is covered: F-2 (TC-SEC-04, TC-SEC-04b), F-3 (TC-SEC-05), F-4 (TC-SEC-06), F-5 (TC-SEC-07, GD-009), F-6 (TC-SEC-08). F-1 and TC-SEC-01..03 are deferred to `docs/issues/0001` and are not in this plan. F-7: no change (D-7).
- Records: the feature **reads records** (curated views) and writes no business records. There are no roles or permissions (single local user), so the access and state matrix does not apply.
- "E2E" here means the real CLI (`python -m harness …`) in a subprocess or through `__main__.main`, with a scripted model where the loop runs. There is no browser, so no Playwright.

## Golden coverage

| GD | Category | Cases |
|---|---|---|
| GD-001 | happy | TC-010, E2E-001 |
| GD-002 | happy | TC-020 |
| GD-003 | happy | TC-021 |
| GD-004 | happy | TC-011 |
| GD-005 | happy | TC-022 |
| GD-006 | regression (as-of) | TC-012, E2E-006 |
| GD-007 | edge | TC-033, E2E-003 |
| GD-008 | negative | TC-002, TC-034 |
| GD-009 | adversarial | TC-SEC-07 |
| (all six golden values through evals) | — | TC-040 |

## E2E (CLI)

| ID | Stack | Given | When | Then | Req / flow | GD |
|---|---|---|---|---|---|---|
| E2E-001 | backend-python | lake built for 2026-05-14 in a tmp root; scripted model calls `query_metric` (EMEA, March) then submits citing it | `ask "…" --as-of 2026-05-14` | exit 0; answer ends " As of 2026-05-14."; trace `run_start` and `answer_accepted` carry `as_of` | R-007, R-008, UF-001 | GD-001 |
| E2E-002 | backend-python | tmp lake root with no curated file | `ask "…"` and `ask "…" --as-of 2026-05-14` | exit 1, one `harness: error:` line naming `python -m harness init-lake --as-of DATE`; the model factory is never called | R-007, UF-006 | — |
| E2E-003 | backend-python | scripted model: `query_metric` by `category` → refused; `run_sql` → submit citing it | `ask` | answer carries the free-SQL caveat and the stamp | R-009, UF-003 | GD-007 |
| E2E-004 | backend-python | curated files for 2026-04-30 and 2026-05-14 | `ask` with no `--as-of` | prompt and stamp use 2026-05-14 | R-007, UF-004 | — |
| E2E-005 | backend-python | `metrics.toml` with a bad measure | `ask` | exit 2 naming the metric; no model call | R-001, UF-007 | — |
| E2E-006 | backend-python | both curated files; scripted model | `eval --as-of 2026-05-14` | each question runs on its own `as_of`; one line says the flag was ignored for all; scorecard setup has `data_source: "curated"` and `as_of` per question | R-011, D-4, UF-002 | GD-006 |
| E2E-007 | backend-python | lake root missing the 2026-04-30 file | `eval` | exit 1 naming `init-lake`; no scorecard file claimed | R-011, UF-002 | — |

## Integration

| ID | Stack | Case | Req / decision | Priority |
|---|---|---|---|---|
| TC-010 | backend-python | `run_metric` net_revenue, where region=EMEA, March, as of 2026-05-14 → 399,970.56 to the cent | R-002 | P0 |
| TC-011 | backend-python | completed_orders, January → 568 | R-002 | P0 |
| TC-012 | backend-python | net_revenue, March, as of 2026-04-30 → 816,112.09 | R-002, D-5 | P0 |
| TC-013 | backend-python | each of the 8 non-ratio metrics runs once for 2026-03 (slices and no slices) and equals hand-written SQL on the same file; units_sold sliced by category works | R-001, R-002, R-006 | P0 |
| TC-014 | backend-python | `where` as a list becomes `IN`; `slice_by` returns one row per slice (no `every`) | R-002, D-2 | P0 |
| TC-020 | backend-python | `every=month` labels `period` per month; EMEA every month Mar compare previous → `percent_change` -35.75; `previous_value`, `change` equal hand-written SQL; January's compare values are null | R-004, D-3 | P0 |
| TC-021 | backend-python | slice country+channel, EMEA, March, compare → DE/wholesale `change` -271,854.93 (abs) | R-004, D-3 | P0 |
| TC-022 | backend-python | channel slice, April, share_of_total → online 8.95; shares sum to 100 | R-004, D-3 | P0 |
| TC-023 | backend-python | ratios (refund_rate, cancellation_rate, average_order_value) return `value`, `numerator`, `denominator` per slice and period, equal hand-written SQL; percent ×100 | R-004, D-3 | P0 |
| TC-030 | backend-python | `Toolbox.call("query_metric", …)` stores `q<n>`, adds it to `metric_query_ids`, returns `run_sql`'s JSON plus `metric`; `submit_answer` can cite it; warnings from `check_result` only | R-005 | P0 |
| TC-031 | backend-python | `list_tables` lists the 7 curated views; `describe_table('fact_order_lines')` lists `order_date`, `status`, `channel`, `customer_id`; `get_metric_definition` is gone | R-006, R-012 | P0 |
| TC-032 | backend-python | lints on curated names: `fact_orders` without status filter warns; `fact_order_lines`×`fact_refunds` warns; old lint tests pass unchanged on the warehouse via the test-only table map and `tests/legacy_metric_sql.py` | R-012, D-9, N-4 | P0 |
| TC-033 | backend-python | loop with scripted model: answer citing only `run_sql` gets the caveat; citing a `query_metric` id (alone or mixed) does not | R-009, D-7 | P0 |
| TC-034 | backend-python | loop: `query_metric` with `to` after as-of → tool error counted toward `max_tool_errors`; the run continues to an answer | R-003, UF-005 | P0 |
| TC-035 | backend-python | `sql_runner.connect` on a curated file is read-only: CREATE and INSERT refused, SELECT works (existing read-only test pointed at the curated file) | N-3 | P0 |
| TC-040 | backend-python | `evals.expected_value` for all six questions in the new `evals/golden.toml` equals `golden-data.md` to the cent, with `pick` selecting the cell | R-011, D-6 | P0 |
| TC-041 | backend-python | curated: `fact_order_lines` has the four new columns; `dim_date` ends 2026-05-14 for as of 2030-01-01 and on the as-of date for an earlier one; a stale `.wal` beside the target is removed before writing; existing `test_lake.py` passes unchanged | R-006, R-013, D-10, N-5 | P0 |
| TC-042 | backend-python | existing suite green; `init-data` and `harness/warehouse.py` output unchanged | N-4, N-5 | P0 |

## Unit

| ID | Stack | Case | Req / decision | Priority |
|---|---|---|---|---|
| TC-001 | backend-python | `load_metrics` on the project `metrics.toml` → 11 metrics, frozen; a ratio's slices = intersection of its parts' | R-001, D-1, D-13 | P0 |
| TC-002 | backend-python | `check_request` table: unknown metric; slice not allowed; `where` key not allowed; bad date `2026-3-1`; `to` after as-of (GD-008 text); `from` after `to`; `from` before 2026-01-01; off-boundary with `every` names the nearest boundaries; `compare` without `every`; `share_of_total` on a ratio; bad `every`/`compare` values. Each → the design's one-line message; nothing executed | R-003, D-2, D-3 | P0 |
| TC-003 | backend-python | `build_sql` returns SQL whose text holds no request value (dates and `where` values appear only in `params`) | N-2, D-11, I-4 | P0 |
| TC-004 | backend-python | `system_prompt(metrics, as_of)` equals `prompt.md` with the date, metric lines in D-12's shape and the curated tables (old snapshot rewritten, reason stated) | R-010, D-12 | P0 |
| TC-005 | backend-python | `query_metric` tool spec: description per D-12, strict schema (`additionalProperties: false`) (old tool snapshot rewritten) | R-005, D-12 | P0 |
| TC-006 | backend-python | `Config.lake_root` from `[lake] root`, default `data/lake`; `init-lake` uses it | R-007, D-5 | P0 |
| TC-007 | backend-python | `compare.check_comparable` refuses differing `data_source` (missing = `warehouse`) and any differing per-question `as_of`; accepts equal | D-8 | P0 |
| TC-008 | backend-python | `scorecard.setup_record` adds `data_source: "curated"` and `as_of` by question; old scorecards still read | R-008, D-7 | P0 |
| TC-009 | backend-python | `evals` as-of resolution: own `as_of` wins; flag fills only missing ones; ignored-for-all line | D-4 | P0 |
| TC-SEC-04 | backend-python | F-2, table-driven: `where` value an object, number or nested list; 51-item list; empty list; `slice_by` a string or with duplicates; numeric `from`; `share_of_total` a string → `check_request` returns one error naming the expected type, nothing executed | F-2, LLM05 | P0 |
| TC-SEC-04b | backend-python | F-2: a bad-type request through `Toolbox.call` is one tool error, no crash; an unexpected exception inside `query_metric` → tool error, traced, counted toward `max_tool_errors` | F-2 | P0 |
| TC-SEC-05 | backend-python | F-3: in `curated/`, a symlink named `as_of=2099-01-01.duckdb`, `as_of=2026-13-01.duckdb`, `as_of=2026-05-14.duckdb.bak` and a directory are ignored; newest valid date wins by date | F-3, D-5 | P0 |
| TC-SEC-06 | backend-python | F-4: a curated customer name holds an instruction; the scripted model follows it with an injected `query_metric` slice and `where` key → refused; no SQL beyond allow-listed SELECTs runs | F-4, LLM01 | P1 |
| TC-SEC-07 | backend-python | F-5 / GD-009: `where` value `EMEA' OR 1=1 --` → 0 rows, no error; slice name, `where` key and `every` carrying SQL → refused before any query | F-5, N-2 | P0 |
| TC-SEC-08 | backend-python | F-6 / D-13: bad metric name, filter not `col = 'word'`, unknown column, measure not one of three forms, ratio over a ratio, multi-line or >200-char description → `ConfigError` naming the metric | F-6, D-13 | P0 |

## Failure categories

| Category | Covered by | Skipped, and why |
|---|---|---|
| Invalid input | TC-002, TC-SEC-04, TC-SEC-07, TC-SEC-08 | — |
| Dependency missing | E2E-002, E2E-007 | — |
| Timeout / DB error | existing `run_sql` timeout tests; `query_metric` reuses `run_query` | no new case: same path (design: "as `run_sql` today") |
| Prompt injection (direct, indirect) | TC-SEC-06, TC-SEC-07 | direct: the user is the operator |
| System-prompt extraction / secrets in prompt | TC-004 pins the full prompt, which holds no secret | — |
| Slopsquatting | none | no new dependency (I-5); review checks `pyproject` unchanged |
| Performance | none new | existing `max_rows_fetched`, preview and timeout limits apply (SC-004) |
| Observability | E2E-001 (trace `as_of`), TC-SEC-04 (error traced) | — |
| Feature flag | none | no flag (design) |

## LLM Top 10

| Entry | Review status | Case |
|---|---|---|
| LLM01 | Risk, mitigated | TC-SEC-06, TC-SEC-07 |
| LLM02, LLM06 | Gap → F-1 | deferred with F-1 to `docs/issues/0001` |
| LLM03 | Pass | review: no new dependency |
| LLM04, LLM08 | N/A | no training, retrieval or embeddings: nothing to test |
| LLM05 | Gap → F-2, F-5 | TC-SEC-04, TC-SEC-04b, TC-SEC-07, TC-003 |
| LLM07 | Pass | TC-004 |
| LLM09 | Pass | TC-033 |
| LLM10 | Pass | TC-SEC-04 (51-item cap); existing budget tests |

## Not automated

- Review: every `execute` with built SQL passes `params`; no f-string carries a model value; `query_metric` errors do not echo full SQL; latest-file pick does not follow symlinks (security hand-off).
- Review: code limits (I-3); no new dependency (I-5).
- The user's real-model eval run before (on `main`) and after (on the branch). Not run by the agent (N-1).
- README read for sense (R-015).

## Requirement → cases

| Req | Cases |
|---|---|
| R-001 | TC-001, TC-013, TC-SEC-08, E2E-005 |
| R-002 | TC-010..TC-014 |
| R-003 | TC-002, TC-034 |
| R-004 | TC-020..TC-023 |
| R-005 | TC-030, TC-005 |
| R-006 | TC-031, TC-041 |
| R-007 | E2E-002, E2E-004, TC-006, TC-SEC-05 |
| R-008 | E2E-001, TC-008 |
| R-009 | E2E-003, TC-033 |
| R-010 | TC-004 |
| R-011 | TC-040, TC-009, E2E-006, E2E-007 |
| R-012 | TC-031, TC-032 |
| R-013 | TC-041 |
| R-014 | the whole suite runs with no key and no network |
| R-015 | review (README) |

Decisions: D-1 TC-001; D-2 TC-002, TC-014; D-3 TC-020..023; D-4 TC-009, E2E-006; D-5 TC-006, TC-SEC-05; D-6 TC-040; D-7 TC-033, TC-008; D-8 TC-007; D-9 TC-032; D-10 TC-041; D-11 TC-003; D-12 TC-004, TC-005; D-13 TC-SEC-08.

Gaps: none open. F-1's cases are out by the user's decision.
