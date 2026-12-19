# Architecture

How the data agent harness fits together, as the metric-layer design leaves it (2026-12-10). Decisions: `docs/adr/`.

## Modules

| Module | Role | May depend on |
|---|---|---|
| `harness/__main__.py` | Command line: init-data, init-lake, ask, eval, compare, dashboard, monitor | everything below |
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
| `harness/dashboard_tiles.py` | The dashboard's tiles: one automatic tile per metric, changed and added to by the optional `dashboard.toml`; an entry that is not well formed is kept only as its position and reason | config, metrics, metric_data, sql_runner |
| `harness/dashboard_periods.py` | Resolves a tile's period and the period before it from the as-of date; date arithmetic only | dashboard_tiles |
| `harness/dashboard.py` | Computes one result per tile through `run_metric`, ranks them, and lists the ignored entries; writes no query of its own (ADR 0005) | config, lake, metrics, metric_query, metric_data, sql_runner, dashboard_tiles, dashboard_periods, dashboard_trends |
| `harness/dashboard_trends.py` | A tile's metric by complete month, up to the last 12, as points or the reason there is no line; every point comes through the `run` it is given, and it writes no query (ADR 0005) | lake, sql_runner, dashboard_tiles, dashboard_periods |
| `harness/dashboard_charts.py` (with `dashboard_charts.js`) | The small line in a card and the full chart with its table of points, as SVG written at build time (ADR 0006); the script shows one point at a time and reads its label | dashboard_trends, dashboard_periods, dashboard_dialogs |
| `harness/dashboard_moved.py` | The monitor's saved rows as the page sees them, in one of five states, read only through `monitor_file` against the page's own months and metrics (ADR 0007); its script `dashboard_moved.js` (one of the page's three script files) highlights a row's tile and a tile's rows | dashboard, dashboard_dialogs, dashboard_periods, dashboard_tiles, monitor_file, monitor_shape |
| `harness/dashboard_moved_card.py` | The "What moved" card as HTML written at build time: the table of saved rows, the Why cell and the notes (ADR 0005) | dashboard, dashboard_dialogs, dashboard_moved, monitor_shape |
| `harness/dashboard_page.py` (with `dashboard_page.css`, `dashboard_page.js`) | Renders the document, the header and the cards as one HTML page with a content security policy, and writes it to `dashboards/` | metrics, dashboard, dashboard_dialogs, dashboard_panel, dashboard_trends, dashboard_charts, dashboard_moved, dashboard_moved_card |
| `harness/dashboard_dialogs.py` | The Query and Trend pop-ups of each tile (the SQL and parameters as recorded), and the one function that escapes every value entering the page | sql_runner, dashboard |
| `harness/dashboard_panel.py` | The Configure panel: a Show switch per tile and the prepared `[[tile]]` lines to paste into `dashboard.toml` | metrics, dashboard, dashboard_tiles, dashboard_dialogs |
| `harness/monitor_settings.py` | The monitor's six settings, their defaults and ranges; reads the `[monitor]` table of `dashboard.toml` (ADR 0008); the ranges are `monitor_shape`'s | config, dashboard_tiles, metric_data, monitor_shape |
| `harness/monitor_shape.py` | The monitor's records: a row, its "why" and the saved file, with their JSON form; the shape checks every saved file must pass before it is used, each failing with one fixed reason (SA-3); the settings' ranges and the "where" words (2026-12-19: corrected in the review fix round, CR-12 e) | — |
| `harness/monitor_rows.py` | Finds what moved last month, whole and by each slice value, through the `run` it is given; weighs, cuts and orders the rows; writes no query (ADR 0005, ADR 0008) | metrics, sql_runner, dashboard_periods, monitor_settings, monitor_shape |
| `harness/monitor_file.py` | Saves the rows for an as-of date to `monitor/` through a temporary file, refusing with `MonitorFileError` what its own reader would refuse; reads a saved file back only through a bounded read and the shape checks, the read never raising (ADR 0007; 2026-12-19: corrected in the review fix round, CR-12 f) | monitor_shape |
| `harness/monitor_why.py` | The agent's "why" for a row: the question built from plain parts, the runs through the version's own `ask`, and what each finished run becomes; the one per-run catch and the one profile loader, used by the monitor and the golden run (ADR 0004) | app, config, lake, models, tools, compare_read, monitor_shape |
| `harness/monitor_golden.py` | The golden run (`monitor --golden FILE`): reads the golden file, builds each question with `monitor_why`'s builder, sends at most 20 cases through the version's own `ask` and records every case in `evals/results/`, named as a scorecard is | app, compare_read, config, lake, metrics, monitor_why, scorecard |
| `harness/monitor.py` | The monitor command: settings without a model profile, the curated file, the rows, the save, the printed lines; `--golden` is handed to `monitor_golden` | app, config, lake, metrics, metric_query, sql_runner, dashboard_periods, monitor_settings, monitor_shape, monitor_rows, monitor_file, monitor_why, monitor_golden |
| `harness/config.py`, `models.py`, `model_retry.py`, `trace.py` | Settings, model adapters, retries, trace log | — |
| `pydantic_agent/` | The second agent version, on PydanticAI: `__main__.py` (command line), `app.py` (wires one question), `run.py` (steps one run and words its ending), `tools.py` (run state, six tools, the gate as output validator), `models.py` (profile to model, retries) | harness `__main__`, app, tools, answer_gate, loop (for `RunResult`, `system_prompt`), trace, config, lake, metrics, sql_runner, compare_read, models (`safe_error_text`), model_retry |

## Data stores

- `data/lake/` — raw, clean and curated layers; written only by `init-lake` (lake.py, curated.py).
- `data/lake/curated/as_of=YYYY-MM-DD.duckdb` — the only data the agent reads, read-only (ADR 0003).
- `data/warehouse.duckdb` — old warehouse, kept, not read by the agent.
- `metrics.toml` — metric definitions (ADR 0002).
- `evals/results/`, `runs/` — scorecards and traces; and the monitor's golden run result files, `YYYYMMDD-HHMMSS-monitor-<profile>-<model>.json`, written only by `monitor --golden` (monitor_golden.py).
- `dashboard.toml` — optional; the dashboard's extra, changed and switched-off tiles, read only by the dashboard (dashboard_tiles.py); and the `[monitor]` table of the monitor's settings, read only by `monitor` (monitor_settings.py).
- `dashboards/` — one built page per as-of date, `as_of=YYYY-MM-DD.html`; written only by the `dashboard` command (dashboard_page.py); ignored by git.
- `monitor/` — the monitor's rows, one file per as-of date, `as_of=YYYY-MM-DD.json`; written only by the `monitor` command (monitor_file.py); ignored by git.

## Boundaries

The dependency between the two agent versions runs one way: `pydantic_agent/` imports `harness/`, and nothing in `harness/` imports `pydantic_agent` or `pydantic_ai` (ADR 0004; pinned by `tests/test_agent_version.py`).

Among the monitor and dashboard modules only `monitor_why` and `monitor_golden` can reach a model, each through the agent version's own `ask`, and the dashboard reads the monitor's saved file only through `monitor_file` (ADR 0007).

Model text reaches SQL only through `run_sql` on a read-only connection, or as bound parameters in `metric_query` (ADR 0002). `metric_data` writes its lookups from its own two maps of view names and compares the model's values in Python.
