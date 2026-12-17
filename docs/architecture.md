# Architecture

How the data agent harness fits together, as the metric-layer design leaves it (2026-12-10). Decisions: `docs/adr/`.

## Modules

| Module | Role | May depend on |
|---|---|---|
| `harness/__main__.py` | Command line: init-data, init-lake, ask, eval, compare | everything below |
| `harness/app.py` | Wires one question: curated file, metrics, tools, model, trace, loop; stamps the accepted answer with the as-of date and the free-SQL caveat | config, lake, metrics, loop, tools, models, trace, sql_runner |
| `harness/loop.py` | Agent loop; counts, traces and ends runs; calls the answer gate | answer_gate, tools, metrics, catalog, models, model_retry, trace |
| `harness/answer_gate.py` | The answer gate both agent versions call: form, headline and figure checks on a finishing call (ADR 0004) | checks, answer_figures, tools |
| `harness/tools.py` | Tools: list_tables, describe_table, query_metric, run_sql, submit_answer | catalog, checks, metric_query, sql_runner |
| `harness/metrics.py` | Loads and checks `metrics.toml` | — |
| `harness/metric_query.py` | Checks a metric request and builds parameterised SQL | metrics, metric_data, sql_runner |
| `harness/metric_data.py` | Asks the curated file what a checked request points at: refuses a `where` value its slice does not hold and a period after the last arrival day; warns when a period straddles that day | metrics |
| `harness/catalog.py` | Curated table grains and notes | — |
| `harness/checks.py`, `answer_figures.py` | Lints, result checks, evidence checks | catalog, sql_runner |
| `harness/sql_runner.py` | Read-only connection, one SELECT, timeout, row cap | config |
| `harness/lake.py`, `harness/curated.py` | Build the lake; find the curated file for a date | warehouse |
| `harness/warehouse.py` | Generates the sample business (kept for init-data and the lake build) | — |
| `harness/evals.py`, `scorecard.py`, `compare*.py` | Golden evals, scorecards, comparing them | app, metric_query, lake |
| `harness/config.py`, `models.py`, `model_retry.py`, `trace.py` | Settings, model adapters, retries, trace log | — |
| `pydantic_agent/` | The second agent version, on PydanticAI: `__main__.py` (command line), `app.py` (wires one question), `run.py` (steps one run and words its ending), `tools.py` (run state, six tools, the gate as output validator), `models.py` (profile to model, retries) | harness `__main__`, app, tools, answer_gate, loop (for `RunResult`, `system_prompt`), trace, config, lake, metrics, sql_runner, compare_read, models (`safe_error_text`), model_retry |

## Data stores

- `data/lake/` — raw, clean and curated layers; written only by `init-lake` (lake.py, curated.py).
- `data/lake/curated/as_of=YYYY-MM-DD.duckdb` — the only data the agent reads, read-only (ADR 0003).
- `data/warehouse.duckdb` — old warehouse, kept, not read by the agent.
- `metrics.toml` — metric definitions (ADR 0002).
- `evals/results/`, `runs/` — scorecards and traces.

## Boundaries

The dependency between the two agent versions runs one way: `pydantic_agent/` imports `harness/`, and nothing in `harness/` imports `pydantic_agent` or `pydantic_ai` (ADR 0004; pinned by `tests/test_agent_version.py`).

Model text reaches SQL only through `run_sql` on a read-only connection, or as bound parameters in `metric_query` (ADR 0002). `metric_data` writes its lookups from its own two maps of view names and compares the model's values in Python.
