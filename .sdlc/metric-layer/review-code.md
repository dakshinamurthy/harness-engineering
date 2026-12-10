# Code review: metric-layer

## TL;DR

- Branch `feature/metric-layer` at c25c89c, compared with `main`. The review ran on Fable 5.2 (the user's choice, 2026-12-10); the code was written on Opus 5.5.
- Findings: **0 Critical, 1 Major, 8 Minor, 5 Nit**. The suite is green (817 passed offline).
- The one Major is CR-1: the golden values are typed into the tests as literals, not read from `golden-data.json`.
- Nothing on the always-Critical list was found. Checked: reachable injection, secrets, made-up DuckDB APIs, direct SDK use, destructive tools.
- Verification is incomplete. There is no `bob-verify` report and no real-model eval report; the real-model run is the user's.

## Verdict: Request Changes

## Summary

- **SQL safety:** the metric layer turns requests into parameterised SQL. Names are allow-listed, values are bound and dates are parsed strictly. The reviewer also probed a temp lake with 873 request combinations and hostile values; none caused an error or an unsafe query.
- **Read-only access:** the curated file opens read-only, and links in the lake are refused.
- **Evals:** each golden question is graded on its own as-of file, and no scorecard is claimed until every file is found.
- **Compare:** it refuses to compare scorecards that read different data.
- **Approved test changes:** every removed or changed assertion is on the list the user approved in the T-003 and T-004 amendments.

## Findings

| ID | Severity | Stack | Where | Rule | Finding and fix |
|---|---|---|---|---|---|
| CR-1 | Major | backend-python (tests) | `tests/test_config_and_evals.py:40-41`, `tests/test_agent_as_of.py:82`, `tests/test_metric_query.py:71,76,81`, `tests/test_metric_query_periods.py:56,111,122` | test-checklist 4h | The GD-001..006 values are typed into the tests; no test reads `golden-data.json`. The project's own convention is to read it (`tests/test_answer_figures.py:22`). Fix: load the JSON in TC-040 (and the other GD tests), mapping each GD id to its question. |
| CR-2 | Minor | backend-python | `harness/__main__.py` `_eval`, `harness/evals.py:69,81` | design Failure row, UF-007 | On `eval`, four errors end in a traceback instead of one line: a bad `metrics.toml` (`ConfigError`), a refused expected request (`QueryRejected`), a null `pick` cell (`TypeError`), an unknown `pick.column` (bare `ValueError`). No scorecard or session is created in any of them. Fix: catch `ConfigError` (exit 2) and raise one-line errors that name the question. |
| CR-3 | Minor | backend-python | `harness/metric_query.py:230-235`, `:210-211` | R-003 | The period-boundary error can name a date after the as-of date (`to` 2026-05-31 when the file is as of 2026-05-14). Fix: name the last whole period end instead. |
| CR-4 | Minor | backend-python (tests) | `tests/test_agent_as_of.py:207-216` | TC-SEC-06 | The test plants no instruction in the data and does not run the loop. Fix: put an instruction-bearing row in a tmp lake and run the scripted loop over it. |
| CR-5 | Minor | backend-python (tests) | `tests/test_metric_query_periods.py:185-191` | 4b, D-6 | The ratio-compare test checks `run_metric` against its own output, and never asserts `change` or `percent_change`. Fix: compare with hand-written SQL. |
| CR-6 | Minor | backend-python (tests) | `tests/test_agent_as_of.py:72-77` | TC-006 | No test runs `init-lake` with a non-default `[lake] root`. Fix: add one CLI test that does. |
| CR-7 | Minor | unscoped (docs) | `docs/architecture.md` modules table | 5d.1 | The "May depend on" column leaves out real imports (metric_query→lake/warehouse/config, tools→metrics, evals→metrics/loop/scorecard/sql_runner); `models` is a package, not a file. |
| CR-8 | Minor | backend-python | `harness/config.py:52-53`, `harness/app.py:25`, `harness/evals.py:58-59` | 5d; no option without a second use | `Config.lake_root` defaults to `None` only for tests, and the fallback path is written twice. Fix: one helper, or make the field required. |
| CR-9 | Minor | backend-python | `harness/tools.py:48-49`, `harness/loop.py` rejection texts | R-010, `prompt.md` rules 1-2 | Tool and rejection texts still steer the model to arithmetic with `run_sql`. Tests pin these strings, so changing them is the user's call (same family as the open citation-text item). |
| CR-10 | Nit | backend-python | `harness/metric_query.py:85,117` | I-4 | `build_sql` puts `every` into the SQL without checking it itself. Not reachable: `run_metric`, its only production caller, checks the request first. Fix: check it again in `build_sql`. |
| CR-11 | Nit | backend-python (tests) | `tests/test_metric_query.py:194-202`, `tests/test_metrics.py:141-148` | 4b | Some refusal tests don't check the error message. |
| CR-12 | Nit | backend-python / docs | `harness/tools.py:29`, `harness/catalog.py` dim_date, `harness/sql_runner.py:35-36`, date parsers | 5d, 5g | Stale wording ("warehouse tables"); an untested branch in `connect`; three strict date parsers and two slice lists. |
| CR-13 | Nit | backend-python | `harness/app.py:38-39` | D-7 | The `answer_accepted` trace event holds the answer before the stamp and caveat are added. |
| CR-14 | Nit | backend-python (tests) | `tests/test_loop.py:450-477` | 4a | No test is labelled TC-005, although the snapshots cover it. |

**Security-review findings:**

| Finding | Status |
|---|---|
| F-1 | Deferred by the user to `docs/issues/0001` (Medium; not addressed in code). |
| F-2 | Addressed (TC-SEC-04, TC-SEC-04b). |
| F-3 | Addressed (TC-SEC-05). |
| F-4 | No code change, by design; its test is weak (CR-4). |
| F-5 | Addressed (TC-003, TC-SEC-07, GD-009). |
| F-6 | Addressed (TC-SEC-08). |
| F-7 | As decided in D-7. |

**Architecture:** the new modules and data stores are on the map and in the design's Architecture Changes. ADRs 0001-0003 hold. The only drift is CR-7.

## Coverage

### Requirements

R-001..R-015 are each covered by a test; the mapping is in `test-plan.md`.

### Test plan

- Every TC and E2E case has a test.
- Gaps: CR-6 (TC-006 does not cover `init-lake`), CR-14 (no test labelled TC-005), and CR-4 (TC-SEC-06 is weaker than planned).
- GD-001..GD-009 are all exercised offline.

## Verdict Rationale

The checklist names CR-1 a Major, and it is the only one, so the verdict is Request Changes. The reviewer's meta-review notes that the risk is drift: the typed values equal the dataset today. With CR-1 fixed, or accepted by the user, the verdict would be Approve. Each Minor needs a fix or the user's decision (definition of done, review).

## Hand-off to PR Plan

### Suggested PR Groupings

One PR for T-001..T-004 on `feature/metric-layer`, plus a fix-round commit if the user chooses one.

### Cross-PR Concerns

- The user's baseline run on `main` and the real-model run after T-004 are still to do.
- F-1 is tracked in `docs/issues/0001`.

### Files Out of Scope for PRs

`evals/results/`, `runs/`, `data/`.

## Fix round 1 (2026-12-10, user: "Fix CR-1 and CR-2")

- **CR-1 fixed.** `tests/golden_metric_data.py` (new) reads `.sdlc/metric-layer/golden-data.json`; TC-040 and the GD-001..006 tests in `tests/test_config_and_evals.py`, `tests/test_agent_as_of.py`, `tests/test_metric_query.py`, `tests/test_metric_query_periods.py` take their figures and dates from it. Same values, same comparisons.
- **CR-2 fixed.** `harness/evals.py`: `EvalSetupError` (a `ValueError`) names the question for a refused expected request, a pick naming no column of the result, a pick matching other than one row, and an empty pick cell. `harness/__main__.py` `_eval`: those exit 1 and a bad `metrics.toml` (`ConfigError`) exits 2, each with one `harness: error:` line. Tests: four new cases in `tests/test_eval_cli.py` (no scorecard, trace or session in any).
- Suite: 821 passed offline. Minor CR-3..CR-9 and the Nits remain open for the user's decision.

## User decision (2026-12-10): "Accept them as-is"

Minor CR-3..CR-9 and Nits CR-10..CR-14 are accepted as they are. With CR-1 fixed and no Critical or Major open, the review's verdict is **Approve** (definition of done, review: each minor fixed or listed with the user's decision).
