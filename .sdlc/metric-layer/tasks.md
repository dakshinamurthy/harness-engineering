# metric-layer - Task Breakdown

> Status: approved by the user on 2026-12-10 ("approve the plan and commit"). Built test-first, one task at a time, each in a fresh session, with a checkpoint after each (goal contract). No new decision is taken here; every choice comes from `technical-design.md` (D-1..D-13) and the security hand-off (F-2..F-6; F-1 deferred to `docs/issues/0001`). Test IDs are in `test-plan.md`; flows in `user-flows.md`.

## TL;DR

- Four tasks. T-001 goes first: the metric layer answers single golden figures to the cent from the curated file (the evaluation core every later task is graded against).
- Critical path: T-001 → T-003 → T-004. T-002 and T-003 touch different files and can run side by side.
- Most risk: T-003 (prompt, tools and loop change what the model sees; snapshot tests are rewritten under N-4) and T-001 (all SQL safety, N-2).
- Eval: the existing offline `expected_value` path is the deterministic eval harness (no LLM judge, spec §8). The user's real-model baseline on `main` should be run **before T-003 merges into what the model sees**; the after-run follows T-004. Neither is run by the agent (N-1).

## Summary

| Metric | Value |
|--------|-------|
| **Total Tasks** | 4 |
| **Complexity** | S: 0, M: 4 |
| **Starting frontier** | T-001 |
| **Waves** | 3 (widest: 2 tasks) |

---

## Dependency Graph

```mermaid
graph LR
    T001[T-001 metric requests give single figures] --> T002[T-002 periods, compare, share, ratios]
    T001 --> T003[T-003 agent asks through query_metric as of a date]
    T002 --> T004[T-004 evals, scorecards, compare, README]
    T003 --> T004
```

*Caption: T-002 and T-003 both need T-001's request checker and runner; T-004 needs T-002's compare and share for the golden values and T-003's `--as-of` plumbing.*

## Waves

| Wave | Tasks | Why together |
|------|-------|--------------|
| 1 | T-001 | First slice and the shared contract (`metrics.py`, `check_request`, `run_metric`), alone |
| 2 | T-002, T-003 | Both blocked only by T-001; footprints do not overlap. Built **one after the other** (T-002 first, it is smaller) because they share this branch and worktree |
| 3 | T-004 | Blocked by T-002 and T-003; shares `__main__.py` with T-003 |

---

## Task List

| ID | Title | Blocked by | Wave | Complexity | Stacks | Status |
|----|-------|-----------|------|-----------|--------|--------|
| T-001 | A metric request gives a single figure from the curated file, safely | None | 1 | M | backend-python | done |
| T-002 | Metric requests by period, with compare, share and ratios | T-001 | 2 | M | backend-python | done |
| T-003 | The agent answers through query_metric as of a date | T-001 | 2 | M | backend-python | done |
| T-004 | Evals, scorecards and compare work as of a date; docs | T-002, T-003 | 3 | M | backend-python | done |

---

## Task Details

### T-001: A metric request gives a single figure from the curated file, safely

| Field | Value |
|:------|:------|
| **Blocked by** | None |
| **Status** | done |
| **Complexity** | M |
| **Stacks** | backend-python |
| **Test Cases** | TC-001, TC-002, TC-003, TC-010, TC-011, TC-012, TC-013, TC-014, TC-041, TC-SEC-04, TC-SEC-07, TC-SEC-08 |
| **Golden Cases** | GD-001, GD-004, GD-006, GD-008 (refusal text), GD-009 |
| **Requirements** | R-001, R-002, R-003, R-006 (curated columns), R-013, R-014 |
| **Decisions** | D-1, D-2 (checks; no `every` buckets yet), D-10, D-11, D-13 |
| **Wave** | 1 |
| **Footprint** | `metrics.toml`, `harness/metrics.py`, `harness/metric_query.py`, `harness/sql_runner.py` (`run_query` params only), `harness/curated.py`, `tests/conftest.py` (new lake fixture), `tests/test_metrics.py`, `tests/test_metric_query.py`, `tests/test_lake.py` (new cases appended) |

**What it delivers:** `run_metric(con, request, metrics, as_of, limits)` turns a checked request (metric, `slice_by`, `where`, `from`, `to`) into one parameterised SELECT on the curated file and returns a `QueryResult`. EMEA March net revenue is 399,970.56 as of 2026-05-14; March is 816,112.09 as of 2026-04-30. Every bad request gets the design's one-line error with nothing executed.

**Acceptance Criteria:**
- [x] `metrics.toml` holds the 11 metrics of Appendix A, every field spelled out; `load_metrics` checks D-13 with anchored fullmatch patterns and one-line descriptions of at most 200 characters (F-6), raising `ConfigError` naming the metric.
- [x] `check_request` checks every field's type (F-2): strings for `metric`/`from`/`to`/`every`/`compare`, a unique-string list for `slice_by`, a string or a non-empty list of at most 50 strings per `where` value, a boolean `share_of_total`; messages name the expected type. It returns every error row of the design's table, including the `every`/`compare`/`share_of_total` refusals.
- [x] Only names from `metrics.toml`, the slice map and the closed enums are interpolated; all values and dates go in as `?` parameters (N-2, I-4, F-5); dates parsed with `lake.parse_as_of`'s strict round trip.
- [x] `sql_runner.run_query` takes optional `params`; existing callers unchanged.
- [x] Curated: `fact_order_lines` gains `order_date`, `status`, `channel`, `customer_id`; `dim_date` ends at `min(as_of, last arrival day)`; a stale `.wal` is removed before writing (R-013); existing `test_lake.py` passes unchanged (N-5 as read in D-10).
- [x] `metrics.py` and `metric_query.py` stay within code limits (I-3); no new dependency (I-5).
- [x] Whole suite green offline (N-1, I-2); tests write only to `tmp_path` (I-8).

**Likely files:**
- `metrics.toml` - new
- `harness/metrics.py` - new: `Metric`, `load_metrics`, `describe_metrics`
- `harness/metric_query.py` - new: `check_request`, `build_sql`, `run_metric`
- `harness/sql_runner.py` - `run_query(..., params=None)`
- `harness/curated.py` - line columns, `dim_date` end, `.wal` removal

**Files changed:**
- `metrics.toml` (new)
- `harness/metrics.py` (new)
- `harness/metric_query.py` (new)
- `harness/sql_runner.py` (modified: `run_query(..., params=None)`)
- `harness/curated.py` (modified: line columns, `dim_date` end, `.wal` removal)
- `tests/conftest.py` (modified: `curated_lake` fixture)
- `tests/test_metrics.py` (new)
- `tests/test_metric_query.py` (new)
- `tests/test_lake.py` (three cases appended)

**Build notes (2026-12-10):** `build_sql` refuses `every`, `share_of_total` and ratio metrics with "not supported yet" until T-002 builds them; `check_request` already checks them in full. `run_metric` keeps the design's five parameters (`limit:` comment). The `.wal` test checks the file is gone when DuckDB opens the target, because DuckDB 2.0.1 discards a foreign `.wal` on its own.

### T-002: Metric requests by period, with compare, share and ratios

| Field | Value |
|:------|:------|
| **Blocked by** | T-001 |
| **Status** | done |
| **Complexity** | M |
| **Stacks** | backend-python |
| **Test Cases** | TC-020, TC-021, TC-022, TC-023 |
| **Golden Cases** | GD-002, GD-003, GD-005 |
| **Requirements** | R-002 (`every`), R-004 |
| **Decisions** | D-2 (period buckets), D-3 |
| **Wave** | 2 |
| **Footprint** | `harness/metric_query.py`, `tests/test_metric_query_periods.py` |

**What it delivers:** a request with `every` returns one row per period and slice; `compare: "previous"` adds `previous_value`, `change`, `percent_change` (EMEA Feb→Mar -35.75 %; DE wholesale -271,854.93); `share_of_total` adds each slice's share (online April 8.95 %); ratios return `value`, `numerator`, `denominator` from their parts.

**Acceptance Criteria:**
- [x] Each case equals hand-written SQL on the same curated file, not only the builder's own output (D-6).
- [x] `compare` starts the query one period early and returns nulls where no earlier data exists.
- [x] Ratios: percent unit ×100; `share_of_total` refused on a ratio (already in T-001's checks).
- [x] N-2 holds: still no request value in SQL text (TC-003 stays green).
- [x] `metric_query.py` within 300 lines and other limits (I-3); whole suite green offline.

**Likely files:**
- `harness/metric_query.py` - period, LAG and share expressions in small functions, `curated.py` style

**Files changed:**
- `harness/metric_query.py` (modified: `build_sql` gains periods, compare, share and ratios; `_refuse_unbuilt` removed)
- `tests/test_metric_query_periods.py` (new)
- `tests/test_metric_query.py` (two T-001 placeholder tests removed; user's decision 2026-12-10, arbiter ruled outside)

**Build notes (2026-12-10):** `build_sql(request, metric, metrics=None)`: a ratio needs `metrics` for its parts. `period` is the period's first day (DATE). compare takes the lagged value only when it is exactly one period earlier, else null (arbiter edge). percent_change and share_of_total are unrounded; a zero denominator gives a null ratio; a missing numerator group counts as zero. `ALLOWED_SLICES`/`SLICES` left as two lists (metrics.py outside the footprint).

### T-003: The agent answers through query_metric as of a date

| Field | Value |
|:------|:------|
| **Blocked by** | T-001 |
| **Status** | done |
| **Complexity** | M |
| **Stacks** | backend-python |
| **Test Cases** | TC-004, TC-005, TC-006, TC-SEC-04b, TC-030, TC-031, TC-032, TC-033, TC-034, TC-035, TC-SEC-05, TC-SEC-06, E2E-001, E2E-002, E2E-003, E2E-004, E2E-005 |
| **Golden Cases** | GD-001 (through the loop), GD-007, GD-008 (loop) |
| **Requirements** | R-005, R-006 (tools), R-007, R-008 (stamp, trace), R-009, R-010, R-012 |
| **Decisions** | D-5, D-7 (stamp, caveat, trace), D-9, D-12 |
| **Wave** | 2 |
| **Footprint** | `harness/tools.py`, `harness/catalog.py`, `harness/checks.py`, `harness/loop.py`, `harness/app.py`, `harness/lake.py`, `harness/config.py`, `harness/sql_runner.py` (`connect` message), `harness/__main__.py` (`ask --as-of`, `init-lake` root), `harness.toml`, `tests/legacy_metric_sql.py`, `tests/test_loop.py`, `tests/test_guardrails_and_checks.py`, `tests/test_agent_as_of.py` |

**What it delivers:** `harness ask "…" [--as-of DATE]` opens the curated file read-only, the prompt lists the 11 metrics and 7 curated views, the agent calls `query_metric`, and the accepted answer ends "As of DATE."; a `run_sql`-only answer carries the caveat. No curated file → exit 1 naming `init-lake`, no model session.

**Acceptance Criteria:**
- [x] `get_metric_definition` replaced by `query_metric` (D-12 description, strict schema); `Toolbox(con, limits, metrics, as_of)` tracks `metric_query_ids`; any unexpected exception in `query_metric` becomes a tool error, traced and counted, never swallowed (F-2).
- [x] `catalog.TABLES` re-keyed to the 7 curated views, `METRICS` removed; lints on curated names, metric-SQL exemption dropped (kept with `catalog.METRICS` until T-004, per the amendment); old lint tests pass unchanged via the test-only table map and `tests/legacy_metric_sql.py` (D-9, N-4, I-1).
- [x] Prompt equals `prompt.md` with `{as_of}`, `{metrics}`, `{tables}`; only the prompt and tool snapshot tests are rewritten, with the reason in the commit (N-4).
- [x] `lake.curated_file(root, as_of)`: full-name match, `parse_as_of`, regular files only, no symlinks, newest by date (D-5, F-3).
- [x] `[lake] root` in `harness.toml` and `Config.lake_root`; `init-lake` reads it; `--as-of` parsed before any path is built; `LakeError` and `ConfigError` exit before any model call.
- [x] Stamp " As of YYYY-MM-DD." and `answer["as_of"]`; trace `run_start`/`answer_accepted` carry `as_of`; caveat only when every cited id is `run_sql` (D-7, F-7 unchanged).
- [x] Connection read-only on the curated file (N-3, I-6).
- [x] `loop.py` stays under 300 lines; code limits hold (I-3); whole suite green offline.

**Budget note:** T-003 is the heaviest task (16 cases, ~13 files) against a 200k-token, 2-attempt budget. If the build runs short, it stops at the checkpoint and asks; it does not split the task on its own.

**Likely files:**
- `harness/tools.py`, `harness/catalog.py`, `harness/checks.py`, `harness/loop.py`, `harness/app.py`, `harness/lake.py`, `harness/config.py`, `harness/__main__.py`, `harness.toml`

**Plan amendment (user, 2026-12-10, "Approve amendment"; arbiter had ruled the footprint gap outside):** the footprint also takes `tests/conftest.py`, `tests/test_eval_scorecard.py`, `tests/test_eval_cli.py`, `tests/test_api_key_env.py`, `tests/test_trace.py`, `tests/test_model_retry.py`, `tests/test_model_retry_review.py` for fixture and scripted-setup edits only (no expected literal changed); `catalog.METRICS` (and `checks.uses_metric_sql`, which reads it) stay until T-004; `Toolbox` takes `metrics` and `as_of` with no defaults, tests use `conftest.warehouse_toolbox`.

**Build notes (2026-12-10):** the stamp and caveat are applied in `app.ask` after the run (`app.stamped`), not inside `loop.py`, so the loop tests that pin the accepted answer stay unchanged (I-1); the loop's `answer_accepted` trace carries `as_of`. The rejection text "Cite query ids from successful run_sql calls" is unchanged because three existing assertions pin it (design said "run_sql or query_metric calls"). Tests that run on the old warehouse use the `warehouse_tables` fixture (D-9 test-only map) and `warehouse_as_lake`, which copies the warehouse in as `as_of=2026-04-30.duckdb`. Most production code was written ahead of its tests in this run; every case still has a test.

**Files changed:**
- `harness/app.py`, `harness/catalog.py`, `harness/checks.py`, `harness/config.py`, `harness/lake.py`, `harness/loop.py`, `harness/sql_runner.py`, `harness/tools.py`, `harness/__main__.py`, `harness.toml`, `docs/architecture.md`
- `tests/test_agent_as_of.py` (new), `tests/legacy_metric_sql.py` (new), `tests/test_loop.py` (prompt and tool snapshots rewritten, N-4), `tests/test_guardrails_and_checks.py`, `tests/conftest.py`, `tests/test_eval_scorecard.py`, `tests/test_eval_cli.py`, `tests/test_api_key_env.py`, `tests/test_trace.py`, `tests/test_model_retry.py`, `tests/test_model_retry_review.py`

### T-004: Evals, scorecards and compare work as of a date; docs

| Field | Value |
|:------|:------|
| **Blocked by** | T-002, T-003 |
| **Status** | done |
| **Complexity** | M |
| **Stacks** | backend-python |
| **Test Cases** | TC-007, TC-008, TC-009, TC-040, TC-042, E2E-006, E2E-007 |
| **Golden Cases** | GD-001..GD-006 (all through `expected_value`) |
| **Requirements** | R-008 (scorecard), R-011, R-014, R-015 |
| **Decisions** | D-4, D-6, D-7 (scorecard), D-8 |
| **Wave** | 3 |
| **Footprint** | `evals/golden.toml`, `harness/evals.py`, `harness/scorecard.py`, `harness/compare.py`, `harness/compare_read.py`, `harness/__main__.py` (`eval --as-of`), `README.md`, `tests/test_config_and_evals.py`, `tests/test_eval_cli.py`, `tests/test_eval_scorecard.py`, `tests/test_compare.py`, `tests/test_scorecard.py` |

**What it delivers:** `harness eval [--as-of DATE]` grades each golden question against its own curated file, with expected values computed from metric requests; scorecards record `data_source` and `as_of`; `compare` refuses to mix old and new scorecards; the README explains `metrics.toml`, `query_metric`, `--as-of` and the free-SQL fallback.

**Acceptance Criteria:**
- [x] `evals/golden.toml`: six questions per Appendix B, `expected_sql` replaced by `as_of` and `[question.expected]` with optional `pick`; all six equal `golden-data.md` to the cent offline.
- [x] A question's own `as_of` wins; the flag fills only missing ones and prints one line when ignored for all (D-4); every curated file is found before a scorecard is claimed.
- [x] Scorecard setup adds `data_source: "curated"` and `as_of` by question; schema version unchanged; old scorecards still read.
- [x] `check_comparable` refuses differing `data_source` (missing = `warehouse`) or any differing `as_of` (D-8).
- [x] README section written (R-015).
- [x] `verified_means`: `init-lake` for 2026-05-14 and 2026-04-30 into a temp root, then `expected_value` for all six from the command line gives the golden values.
- [x] Existing assertions unweakened (I-1); `init-data`/`warehouse.py` output unchanged (N-5); whole suite green offline.

**Likely files:**
- `evals/golden.toml`, `harness/evals.py`, `harness/scorecard.py`, `harness/compare.py`, `harness/__main__.py`, `README.md`

**Plan amendment (user, 2026-12-10, "Approve the amendment and add GD-041"; arbiter had ruled outside):** the footprint also takes `harness/catalog.py` and `harness/checks.py` (removing `METRICS` and `uses_metric_sql`, already approved), `tests/test_guardrails_and_checks.py` (`test_lint_trusts_wrapped_metric_sql` deleted with the exemption it pinned), `tests/test_model_errors.py`, `tests/test_api_key_env.py`, `tests/test_error_text.py` (setup only: eval on the curated project), `tests/test_answer_figures.py` (`METRICS` from the test-only copy; pinned golden counts 26/17 → 27/18) and `tests/test_loop.py` (its pinned 17 accepts → 18, from GD-041; arbiter edge, reported at checkpoint), and `.sdlc/explanation-check/golden-data.json` (new accept case GD-041 for `march-as-of-april`). Approved I-1 changes: TC-001 counts 10 → 12 (six questions); its row expected equality → `approx(rel=1e-12)` (metric request and hand SQL sum in different order); TC-011 "missing warehouse" → "missing curated file"; `test_golden_expected_values_compute` moved to the curated lake.

**Build notes (2026-12-10):** eval tests answer from SQL written by hand on the curated views (`tests/test_eval_scorecard.BY_HAND`), never from `build_sql`; the curated files reach each eval test through the autouse `curated_files` fixture. `test_eval_cli` no longer uses the warehouse table map. `verified_means` run: `init-lake` for 2026-05-14 and 2026-04-30 into a temp root, `expected_value` for all six gave 399,970.56, -35.75, -271,854.93, 568, 8.95, 816,112.09. Production code was written ahead of most of its tests in this run; every case has a test.

**Files changed:**
- `evals/golden.toml`, `harness/evals.py`, `harness/scorecard.py`, `harness/compare.py`, `harness/compare_read.py`, `harness/__main__.py`, `harness/catalog.py`, `harness/checks.py`, `README.md`
- `tests/test_config_and_evals.py`, `tests/test_eval_cli.py`, `tests/test_eval_scorecard.py`, `tests/test_compare.py`, `tests/test_scorecard.py`, `tests/test_guardrails_and_checks.py`, `tests/test_model_errors.py`, `tests/test_api_key_env.py`, `tests/test_error_text.py`, `tests/test_answer_figures.py`, `tests/test_loop.py`
- `.sdlc/explanation-check/golden-data.json` (GD-041)

---

## Coverage check

Every requirement R-001..R-015 and decision D-1..D-13 maps to a task above and to at least one test (`test-plan.md`, "Requirement → cases"). Every automatable test case belongs to exactly one task. Every GD-001..GD-009 has at least one task; GD-001 and GD-008 are proven at two layers (library in T-001 by TC-010/TC-002, loop in T-003 by E2E-001/TC-034), each by distinct test IDs. Ratios and `every` labelling are tested only in T-002 (TC-020, TC-023); T-001's TC-013/TC-014 cover the non-ratio, no-period cases. Security: F-2 → T-001 and T-003; F-3 → T-003; F-4 → T-003; F-5 → T-001; F-6 → T-001; F-1 → deferred; F-7 → no change.

## Arbiter

Sonnet, 2026-12-10 (full entries in `progress.yaml`): nothing outside. P-2 library-level first slice, P-3 offline eval harness with the user's real-model runs, P-4 lake follow-ups in T-001, P-5 CLI-level E2E: **inside**. P-1 task split, P-6 F-1 exclusion and the 50-item `where` cap, P-7 coverage: **edge**. Fixes applied before review: TC-014's `every` part moved to TC-020, TC-013 limited to non-ratio metrics, TC-SEC-04 split (TC-SEC-04b in T-003), T-002 and T-003 run in sequence, T-003 budget note. Watch item: only the prompt and tool snapshot tests may be rewritten (I-1); any other changed existing assertion during build comes to the user.
