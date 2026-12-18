# dashboard-tile: test plan

> Status: approved by the user with changes on 2026-12-18; revised the same day for design amendments PA-1 to PA-8 and spec amendments A-4 to A-6. Stack: `backend` only (pytest, `.venv/bin/python -m pytest -q`; about 1,305 pass on `main`). Every automated case is offline: no model, no key, no network (N-1, I-2). Every write goes to `tmp_path`. Flows are in `user-flows.md`; tasks in `tasks.md`.

## TL;DR

- The tests prove that `python -m pydantic_agent dashboard` writes one self-contained page whose numbers equal the metric layer's at two as-of dates, that one failing tile never hides the rest, that an invalid `dashboard.toml` entry is ignored and reported, and that no text from a file or the data becomes markup.
- **78 automated cases**: 11 command-line end-to-end, 56 integration and unit (30 and 26), 11 security (TC-SEC-01 to TC-SEC-10; TC-SEC-02 is split in two). **11 manual cases** at verify, in a real browser on the page opened from disk. **6 checks** that are commands, not tests.
- Riskiest areas, security first: markup injection through the page and its script (TC-SEC-01 to TC-SEC-04), `dashboard.toml` as a new input (TC-SEC-05, TC-SEC-06, TC-043 to TC-049), a path leaking into a shared page (TC-SEC-08), then the numbers (TC-006, TC-023, TC-088) and the one-bad-tile rule (TC-032, TC-033, E2E-007).
- Not automated: anything that needs a browser to act. Copy, focus return, keyboard use, the tooltip's position and the look of the page are manual (design OQ-1). No browser test tool is installed and none may be added (I-9), so there is no Playwright; "E2E" here means the real command line, in process.
- Not tested: amendment A-1 (moved tiles first), charts and the monitor. They are other features.
- Stored records: none. One local user, no roles, so the permissions and states matrix does not apply.

| | |
|:--|:--|
| **Feature** | dashboard-tile |
| **Date** | 2026-12-18 |
| **Test framework** | pytest; the page is parsed with the standard library's `html.parser` |
| **Cases** | 78 automated, 11 manual, 6 command checks |
| **Stored records** | None |

## How the tests are set up

| Piece | What it is | Where |
|---|---|---|
| Data | The session fixture `curated_lake`: curated files as of 2026-04-30 and 2026-05-14 in one temporary lake | `tests/conftest.py`, unedited |
| Project folder | `dashboard_project(tmp_path, curated_lake, tiles_text=None, metrics_text=None)`: writes `harness.toml` with `[lake] root` set to the session lake's full path and a profile whose key variable is unset, copies `metrics.toml`, writes `dashboard.toml` when asked | `tests/dashboard_support.py` (new, T-001) |
| Command line | `tests.pydantic_support.run_command(monkeypatch, "dashboard", ...)` after `monkeypatch.chdir(project)`: the real `pydantic_agent/__main__.py` runs in process. The first version: `sys.argv` replaced, then `harness.__main__.main()` | existing helper, imported, not edited |
| Direct answer | `direct(con, request, as_of)`: one `run_metric` call on a read-only connection. Expected numbers come from this, never from the dashboard's own code | `tests/dashboard_support.py` |
| Page reader | `read_page(html)`: an `html.parser` subclass that returns the header text, the tiles, the dialogs, the switches, the one style and one script block, and every tag and attribute seen | `tests/dashboard_support.py` |
| Hand-built results | `Tile`, `Period`, `TileResult`, `Dashboard` and `QueryResult` built in the test, for rendering and order cases that real data cannot give | each test |
| Hostile text | `HOSTILE`, the nine strings of the security review's fixture list; a TOML file with an escape character, a right-to-left override and a NUL; a `.css` with CRLF; a `run_query` stub raising `QueryRejected(...) from duckdb.IOException("... /abs/path ...")`; a `dashboards` link in `tmp_path` | `tests/dashboard_support.py` |
| A January lake | `january_lake`: a module-scoped fixture that builds its own small lake as of 2026-01-20 with `build_lake`. `curated_lake` cannot serve this: it holds only 2026-04-30 and 2026-05-14 and `tests/conftest.py` is not edited | `tests/dashboard_support.py` (T-002) |
| No model, no network | `load_config`, `harness.app.open_session` and `pydantic_agent.app.open_model` replaced by a function that fails the test; `socket.socket` replaced by one that raises (as `tests/test_compare.py:151-158` does for `load_config`) | E2E-004 |

Facts about the data the cases rely on (checked on the lake on 2026-12-18): the orders' last arrival day is 2026-04-30 at both dates; as of 2026-05-14 a month-to-date request is refused ("No orders have arrived after 2026-04-30; the request starts on 2026-05-01.") and a quarter-to-date request is warned as incomplete; `last_complete_quarter` has no previous value because the data starts on 2026-01-01; a refusal carries no `__cause__`.

### Page contract the tests read (plan decision P-1)

The tests need fixed hooks. The build may change a name only by changing this table first.

| Part | Hook |
|---|---|
| Tile | `<section class="card" id="tN" data-status="ok|incomplete|refused|no_rows|failed|not_yet">`, N from 1 in display order; `hidden` when switched off |
| Inside a tile | elements with class `title`, `rank`, `value`, `change`, `versus`, `period`, `note`, `asof`; `<button class="info">`; `<button class="query" aria-haspopup="dialog" aria-controls="tN-query">` |
| Dialog | `<dialog id="tN-query" aria-labelledby="tN-query-title">`; SQL in `<pre class="sql">`; parameters in `<pre class="params">`; file name in an element with class `source`; rows in a `<table>`; the request in `<pre class="request">`; `<button class="copy">`; `<button class="close">` |
| Header | an element with id `built` |
| Ignored entries | an element with id `ignored`, present only when at least one entry was ignored; inside the Configure panel from T-005 |
| Configure | `<button id="configure" aria-expanded="false">`; panel `<section id="config" hidden>`; per tile `<input type="checkbox" id="tN-show" data-lines-on="..." data-lines-off="...">` with a `<label>`; paste block `<pre id="paste">` |
| Tooltip | one `<div id="definition" role="tooltip" hidden>`; each info button has `data-definition="<description>"` and `aria-describedby="definition"` |

## Summary

| Priority | Unit | Integration | E2E (command line) | Security | Manual | Total |
|---|---|---|---|---|---|---|
| P0 | 18 | 29 | 8 | 10 | 7 | 72 |
| P1 | 7 | 1 | 3 | 1 | 3 | 15 |
| P2 | 1 | 0 | 0 | 0 | 1 | 2 |
| **Total** | **26** | **30** | **11** | **11** | **11** | **89** |

Automated per task: T-001 20, T-002 18, T-003 15, T-004 13, T-005 12. Manual priorities: P0 for M-01, M-02, M-03, M-05, M-07, M-08, M-11; P1 for M-04, M-06, M-09; P2 for M-10.

```mermaid
pie title Cases by how they run
    "Command line, in process (pytest)" : 11
    "Integration (pytest)" : 30
    "Unit (pytest)" : 26
    "Security (pytest)" : 11
    "Manual, real browser" : 11
```

| Level | Cases | Share | Tool |
|---|---|---|---|
| Automated — Playwright | 0 | 0% | none installed; none may be added |
| Automated — API (command line and integration) | 41 | 46% | pytest |
| Automated — Unit (security cases included) | 37 | 42% | pytest, `html.parser` |
| Manual — Visual/UX | 7 | 8% | the user's browser |
| Manual — Exploratory | 3 | 3% | the user's browser |
| Manual — Cross-browser | 1 | 1% | a second browser |
| **Total** | **89** | **100%** | |
| **Automated share** | | **88%** | |

---

## E2E (command line)

Each runs the real command in process inside a project folder under `tmp_path`.

| ID | Sets up | Does | Asserts | Covers | Task | Pri |
|---|---|---|---|---|---|---|
| E2E-001 | Project, no `dashboard.toml` | `pydantic_agent dashboard --as-of 2026-05-14` | Exit 0. The first stdout line is the path `<project>/dashboards/as_of=2026-05-14.html` and the file exists. The page holds 11 tiles. No "problem" line. Stderr is empty | R-001, R-002, DA-1, UF-001 | T-001 | P0 |
| E2E-002 | Same | `pydantic_agent dashboard` (no date) | Exit 0. The page is `as_of=2026-05-14.html`, the newest curated file | R-001 | T-001 | P0 |
| E2E-003 | Same | `dashboard --as-of 2026-05-01`; then `--as-of 2026-5-1`; then `--as-of 2025-12-31` | Each exits 1 with one stderr line starting `pydantic_agent: error:`. The first names `init-lake --as-of 2026-05-01`. No `dashboards` folder exists afterwards | R-001, UF-002 | T-001 | P0 |
| E2E-004 | `harness.toml` whose default profile reads an unset key variable; `load_config`, `open_session`, `open_model` and `socket.socket` replaced to refuse | `dashboard --as-of 2026-05-14`; again with `--model nosuch --model-id x` | Both exit 0 and write the page. None of the four replaced functions was called | N-1, D-2, I-5 | T-001 | P0 |
| E2E-005 | Project | `harness dashboard --as-of 2026-05-14` through `harness.__main__.main()`; then the same through `pydantic_agent`, with `--config <full path>` | Both exit 0. The two pages are equal except the header's command, which reads `python -m harness dashboard --as-of 2026-05-14` and `python -m pydantic_agent dashboard --as-of 2026-05-14`. Neither holds `--config` | DA-1, D-25, SA-7, UF-012 | T-001 | P0 |
| E2E-006 | (a) `harness.toml` that is not TOML; (b) `metrics.toml` with a bad metric; (c) `[limits]` with an unknown setting | `dashboard` | Each exits 2 with one stderr line starting `pydantic_agent: error:` that names the file; (a) also names the line. Nothing is written; no traceback | Command contract, UF-003 | T-001 | P0 |
| E2E-007 | `dashboard.toml`: the EMEA extra tile, then one entry `metric = "unit_sold"` | `dashboard --as-of 2026-05-14` | Exit 0. Stderr is exactly one line: it starts `pydantic_agent:`, names entry 2 of `dashboard.toml` and holds the metric layer's reason. Stdout holds the path and no "problem" line. The page holds 12 tiles, none for the bad entry, each with a value; the element `ignored` reads "1 entry in dashboard.toml was ignored" | R-003, R-008, A-4, PA-1, N-4, UF-015 | T-003 | P0 |
| E2E-008 | A page already built; then `dashboard.toml` replaced by text that is not TOML | `dashboard --as-of 2026-05-14` | Exit 2. One stderr line names `dashboard.toml` and the line number. The earlier page's bytes are unchanged | R-003, D-7, UF-003 | T-003 | P0 |
| E2E-009 | `dashboard.toml`: `metric = "gross_revenue"`, `enabled = false` | `dashboard --as-of 2026-05-14` | Exit 0. The header reads "10 of 11 tiles shown". The gross revenue tile is in the file with `hidden` and holds its value. No "problem" line | R-007, D-4, UF-005 | T-003 | P1 |
| E2E-010 | The sample `dashboard.toml` that mirrors the prototype: EMEA extra, average order value by quarter, completed orders month to date, active customers quarter to date, and a typo entry (`metric = "unit_sold"`) | `dashboard` at 2026-04-30 and at 2026-05-14 | Both exit 0, each with one stderr line for the ignored typo entry and "1 entry in dashboard.toml was ignored" in the Configure panel. 14 tiles. At 05-14: `1 tile has a problem` (month to date, `refused`); the quarter-to-date tile is `incomplete` and unranked; the quarter tile reads "no comparison". At 04-30: no "problem" line; the month-to-date tile has a value and a rank | R-001 to R-008, R-012, A-4, A-5, UF-001, UF-005, UF-007, UF-015 | T-005 | P1 |
| E2E-011 | `january_lake`; a `dashboard.toml` with a month-to-date tile and a `last_complete_quarter` tile | `dashboard --as-of 2026-01-20` | Exit 0; no "problem" line; nothing on stderr. The 11 automatic tiles are `not_yet` with the note "No complete month yet", no number and no rank. The quarter tile reads "No complete quarter yet". The month-to-date tile shows its value and "no comparison" | PA-2, PA-4, PA-6, A-5, UF-007 | T-002 | P1 |

## Integration and unit cases

### T-001: the command builds a page of automatic tiles

| ID | Type | Sets up / does | Asserts | Covers | Pri |
|---|---|---|---|---|---|
| TC-001 | Unit | `config.load_settings(path)` on the project's `harness.toml`; on a file with no `[models]` table; on a profile whose key variable is unset | Returns `Settings(root, lake_root, limits)` each time, with no key read. `load_config` on the same file returns the same three values | D-2 | P0 |
| TC-002 | Unit | `load_settings` on a missing file; on text that is not TOML; on `[limits]` with an unknown setting | Each raises `ConfigError` whose one-line text names the file; the TOML case names the line | Command contract, D-2 | P0 |
| TC-003 | Integration | `metric_data.last_arrival(con, "orders")` at both dates; with `"nosuch"` | `date(2026, 4, 30)` at both; `None`. The existing `arrival_gap` tests pass unedited | D-15, D-8 | P0 |
| TC-004 | Unit | `load_tiles(<no such file>, metrics)`; again with a twelfth metric in a temporary `metrics.toml` | 11 tiles in `metrics.toml` order, each `source == "automatic"`, enabled, `period == "last_complete_month"`, `problem == ""`; titles "Net revenue", "Refund rate", "Average order value". Then 12 | R-002, D-20 | P0 |
| TC-005 | Unit | `resolve_period` for `last_complete_month` as of 2026-05-14, 2026-04-30 and 2026-04-29 | April (04-01 to 04-30), April, March. Labels "April 2026" and "March 2026"; kind "last complete month"; `every == "month"`; previous is the month before | R-004 | P0 |
| TC-006 | Integration | `build_dashboard` on the automatic tiles at both dates | For all 11 tiles at each date: value, change and percent change equal the row of `direct(con, {metric, from, to, every: "month", compare: "previous"})`; `queries[0].sql` equals the direct result's `sql` | R-012, N-2 | P0 |
| TC-007 | Integration | The page of E2E-001, read with `read_page` | 11 tiles. Each has a title, a value formatted by unit (currency: two decimals, thousands separators, no symbol; percent: one decimal and "%"; count: whole), the period "April 2026 (last complete month)" and "As of 2026-05-14". Each value equals the formatted `direct` value | R-005, R-002 | P0 |
| TC-008 | Integration | The header of the pages as of 05-14 and 04-30 | Holds the as-of date, "2026-04-30" as the last arrival day, "11 of 11 tiles shown" and the command | R-010, D-8 | P0 |
| TC-009 | Unit | Read the four dashboard modules as text and as syntax trees | No `SELECT` in any case; no `duckdb.connect`; imports are the standard library and `harness.config`, `lake`, `metrics`, `metric_query`, `metric_data`, `sql_runner` and each other only; nothing from `loop`, `tools`, `app`, `models`, `pydantic_agent` or a package outside the standard library except `duckdb` types. Each of the four files is at most 300 lines | D-1, N-2, I-6, I-9, D-16 | P0 |
| TC-010 | Integration | SHA-256 and size of the curated file before and after a build; a spy on `sql_runner.connect` | Unchanged; the file was opened through `sql_runner.connect` once | N-3, F-9 | P0 |
| TC-011 | Integration | Build twice; read `.gitignore` | The path is `<root>/dashboards/as_of=2026-05-14.html`; the second build replaces it and leaves one file and no `.tmp`; the page is UTF-8 bytes; `.gitignore` has a `dashboards/` line | D-10 | P0 |
| TC-012 | Unit | The page of E2E-001, every tag and attribute | `<meta charset="utf-8">` is the first element of `<head>`. No element is `link`, `img`, `iframe`, `object`, `embed`, `base`, `form` or `a`. No attribute is named `src`, `href`, `srcset`, `action`, `style` or starts with `on`. The style block holds no `url(`, `@import` or `@font-face` | N-1, SA-10, D-16 | P0 |
| TC-013 | Integration | A `harness.toml` that is not TOML, and a missing one; run `ask "q"` and `eval` through `harness.__main__.main()` and through `pydantic_agent` | Each exits 2 with one stderr line starting with the version's name and `error:` that names the file; no traceback; `open_session` and `open_model` (replaced to refuse) were never called | PA-3, D-2 | P0 |

### T-002: periods, change, states and order

| ID | Type | Sets up / does | Asserts | Covers | Pri |
|---|---|---|---|---|---|
| TC-020 | Unit | `resolve_period` for each kind as of 2026-05-14 | The design's table: quarter 01-01 to 03-31 against October to December 2025, `every == "quarter"`; month to date 05-01 to 05-14 against 04-01 to 04-14, no `every`; quarter to date 04-01 to 05-14 against 01-01 to 02-14. Labels "January to March 2026", "1 to 14 May 2026", "1 April to 14 May 2026", "1 January to 14 February 2026" | R-004, D-3 | P0 |
| TC-021 | Unit | To-date periods at month ends: as of 2026-03-31, 2026-03-30, 2026-05-31; quarter kinds as of 2026-04-30 | Month to date as of 03-31 and 03-30 both compare with 02-01 to 02-28 (held to the month's last day); quarter to date as of 05-31 compares with 01-01 to 02-28; as of 04-30 it is 04-01 to 04-30 against 01-01 to 01-30 | D-3 | P0 |
| TC-022 | Unit | Fixed `from` and `to`: March; January to March; 1 to 15 March; February to March | One month: `every == "month"`, previous February. One quarter: `every == "quarter"`. Part of a month and two months: no `every`, no previous, the label is the dates | D-9, R-004 | P0 |
| TC-023 | Integration | To-date tiles built on real data: quarter to date as of 05-14 and month to date as of 04-30, for `completed_orders`, `net_revenue`, `refund_rate` | Value equals `direct` for the period; previous equals `direct` for the same days before; change is value minus previous; percent is 100 × change ÷ previous. Two queries are recorded in that order; neither request had `every` or `compare` | R-012, D-3 | P0 |
| TC-024 | Unit | The change of (110, 100); (5, 0); (5, None) | (10, 10.0); change 5 and no percent; neither | D-3 | P1 |
| TC-025 | Integration | Change badges on the page as of 05-14; hand-built results: a metric with `good_when = "down"` that rose 8.9%; a rate that rose 0.8 points; a change of exactly 0 | A currency or count tile reads "▲ N.N% · better" or "▼ N.N% · worse" by its `good_when`. `refund_rate` and `cancellation_rate` read in points, the number equal to the direct row's `change` to one decimal ("▼ 2.1 points · better" for refund rate as of 05-14). The hand-built ones read "▲ 8.9% · worse" and "▲ 0.8 points · worse". The zero change reads "no change" with no arrow, no "%" or "points" and no better or worse. Each ranked tile has "vs March 2026". A metric without `good_when` (temporary `metrics.toml`) shows the arrow and number and no word | R-005, A-2, A-6, D-5, PA-5 | P0 |
| TC-026 | Integration | A `last_complete_quarter` tile as of 05-14; a fixed 1 to 15 March tile | Each shows its value, the text "no comparison" with a reason, no "%" or "points" in the badge, no "vs" line, and no rank | R-005, D-9 | P0 |
| TC-027 | Unit | Hand-built results with percent changes −8.6, +14.7, +2.9; two equal sizes; a zero change; an incomplete one at −31.5; one each of no comparison, `refused`, `no_rows`, `failed`, `not_yet`; a rate with a small point change and a large percent change | Order +14.7, −8.6, +2.9 with ranks "#1 · largest change", "#2", "#3". Equal sizes keep the configured order. The zero change is ranked last among the ranked. The incomplete tile has no rank and sits after every ranked tile. The unranked ones follow in the configured order. The rate is placed by its percent change | R-006, D-6 | P0 |
| TC-028 | Integration | The page as of 05-14 and 04-30, automatic tiles | Tile order equals the `direct` percent changes sorted by size, largest first; ranks run 1 to 11 with no gap | R-006, R-012 | P0 |
| TC-029 | Integration | A quarter-to-date tile as of 05-14 | `incomplete`; the value and change are shown; the note reads "Incomplete period" and holds the metric layer's warning word for word; no rank | R-008 | P0 |
| TC-030 | Integration | A month-to-date tile as of 05-14 | `refused`; the note's heading is "No data for this period", followed by the sentence of the `QueryRejected` a direct call raises; no value; no query recorded | R-008, D-23, PA-8 | P0 |
| TC-031 | Unit | `run_metric` (as the dashboard module sees it) replaced to return no rows; a row whose value is `None` | `no_rows`; the note reads "No rows for this period"; no value element; the page does not show 0 for it | D-21 | P0 |
| TC-032 | Integration | `metric_query.run_query` replaced for one metric to raise `QueryRejected("IOException: ... /abs/path") from duckdb.IOException(...)`; again from `duckdb.InterruptException` | That tile is `failed`: "The query failed" and the kind of error only (the cause's type name). The other 10 tiles have values. Exit 0, "1 tile has a problem". The full message is on stderr, on one line, with no non-printable character; none of it is in the page | SA-4, PA-7, N-4, UF-007 | P0 |
| TC-033 | Integration | `run_metric` replaced to raise `RuntimeError("boom")` for one tile; `KeyError` for another; for a to-date tile, only its second query raises | All three are `failed` with the kind of error; the other tiles build; the page is written; exit 0 | SA-4, PA-6, I-12, N-4 | P0 |
| TC-034 | Unit | The printed count for 0, 1 and 2 problem tiles, with one `incomplete` and one `not_yet` tile present | No line; "1 tile has a problem"; "2 tiles have a problem". `refused`, `no_rows` and `failed` are counted; `incomplete` and `not_yet` are not | R-008, A-5, PA-4 | P1 |
| TC-035 | Unit | `resolve_period` and `build_dashboard` with as-of 2026-01-20 (`last_complete_month`), 2026-03-15 (`last_complete_quarter`) and 2026-02-01 (`last_complete_month`), on a connection stand-in that fails the test if a query runs | The first two are `not_yet` with "No complete month yet" and "No complete quarter yet": no value, no rank, no query. As of 2026-02-01 January is complete and the tile is built | PA-2 | P0 |

### T-003: `dashboard.toml`

| ID | Type | Sets up / does | Asserts | Covers | Pri |
|---|---|---|---|---|---|
| TC-040 | Integration | Entry `metric = "net_revenue"`, `title = "Net revenue, EMEA"`, `where = { region = "EMEA" }` | 12 tiles: the 11 automatic ones in `metrics.toml` order, then the extra, `source == "dashboard.toml"`. Its value equals `direct` with `where: {region: "EMEA"}`. The automatic net revenue tile is still there | R-003 | P0 |
| TC-041 | Integration | Entry without a title: `metric = "average_order_value"`, `period = "last_complete_quarter"` | Still 11 tiles; that tile keeps its place, has the quarter period and `source == "dashboard.toml"` | R-003 | P0 |
| TC-042 | Unit | An entry with quoted `from` and `to`; a file with a `[monitor]` table and no tiles; an empty file | The fixed-date tile has those dates; the other two give the 11 automatic tiles and no error | R-003, R-004, data model | P1 |
| TC-043 | Unit | Whole-file problems: not TOML; `tile = "x"`; `tile = [1]`; 40 extra tiles (51 with the automatic ones) and 39; a file of 256 KB plus one byte; a folder named `dashboard.toml` | Each bad one raises `ConfigError` naming `dashboard.toml` in one line; 39 extras load. With 51 tiles through the command: exit 2 and a spy shows `run_metric` was never called. The large file is refused before `tomllib` is called (spy) | D-12, D-22, SA-5 | P0 |
| TC-044 | Integration | One invalid entry each, among valid ones: an unknown key; no `metric`; `metric = "unit_sold"`; `period = "last_week"`; `period` together with `from`; `from` without `to`; a second untitled entry for the same metric; `title = "  "` | Each is ignored: no tile for it, and one stderr line naming its position in the file and the reason. Every other tile is there with its value. Exit 0 and no "problem" line. No page text reads "could not be built" | PA-1, A-4, D-22, R-008, N-4 | P0 |
| TC-045 | Integration | Entries: `where = { region = "Atlantis" }`; `where = { category = "x" }` on a metric without that slice; fixed dates ending after the as-of date; fixed dates 2026-05-01 to 2026-05-14 as of 05-14 | The first three are ignored, each with one line holding `value_problem`'s sentence, `check_request`'s sentence, and `check_request`'s sentence. The fourth is a tile, `refused` ("No data for this period"): a refusal by `run_metric` after the checks is a state, not an ignored entry | PA-1, D-23 | P0 |
| TC-046 | Integration | `enabled = false` on an automatic tile and on an extra tile | Both sections are in the page with `hidden` and hold a computed value. The header counts them out. The ranks of the visible tiles run from 1 with no gap | R-007, D-4 | P0 |
| TC-047 | Unit | Titles of 80 and 81 characters; a title with spaces around it | 80 loads; 81 is that entry's error; the spaces are trimmed | D-12 | P1 |
| TC-048 | Integration | `where = { region = "x' OR '1'='1" }` and `where = { "region; DROP" = "x" }` | Both entries are ignored with the metric layer's sentence on stderr; no tile and no query for either; no recorded SQL of any tile holds either string; neither string is in the page; the other tiles build | SC-003, PA-1, UF-014 | P0 |
| TC-049 | Integration | Three invalid entries at positions 1, 3 and 4 of five, one of them an untitled entry for `net_revenue` with a wrong type; then a file with none invalid | Three stderr lines, in file order, naming entries 1, 3 and 4. The automatic net revenue tile is there, unchanged, `source == "automatic"`. The element `ignored` reads "3 entries in dashboard.toml were ignored"; with one it reads "1 entry in dashboard.toml was ignored"; with none the element is absent and stderr is empty. Ignored entries are not in the header's tile count | PA-1, A-4 | P0 |

### T-004: the Query pop-up and the locked-down page

| ID | Type | Sets up / does | Asserts | Covers | Pri |
|---|---|---|---|---|---|
| TC-060 | Unit | `run_query(con, sql, limits, params)`; change the list passed in afterwards; `run_query` without parameters; `QueryResult("x", [], [], False, 0.0)` | `result.params` equals the list and is a copy; `[]` without parameters; the five-value constructor still works and `params == []`; `params` is the last field | D-14, SA-9 | P0 |
| TC-061 | Integration | The dialog of every tile with a value, at both dates | Titled "<title> · as of DATE". The SQL text equals `queries[0].sql` and equals the `direct` result's `sql`. The parameters shown equal `params`. The source reads `as_of=2026-05-14.duckdb` only. The table's columns equal the result's and its first row holds the tile's value. The request shows the metric and the resolved `from` and `to` | R-009, N-2, D-14, D-24 | P0 |
| TC-062 | Integration | The dialog of a to-date tile | Two queries, each with its own SQL, parameters and rows, in the order they ran | R-009, D-3 | P1 |
| TC-063 | Integration | The dialogs of a `refused`, a `failed` and a `not_yet` tile | Each says no query ran and gives the tile's reason; the copy button has `disabled`; no SQL block | R-009 | P0 |
| TC-064 | Unit | `render_page` on a hand-built result whose query returned 25 rows; 20 rows | 20 rows and the line "5 more"; 20 rows and no such line | D-12 | P1 |
| TC-065 | Unit | Every tile and dialog of the full page | Each tile has one Query button with `aria-haspopup="dialog"` whose `aria-controls` names an existing dialog; each dialog has a heading it is labelled by, a Copy query button and a Close button; ids are unique | R-009, R-011 | P0 |
| TC-066 | Unit | The page's style and script blocks; `dashboard_page.css`; `dashboard_page.js` | Exactly one `style` and one `script` element. Their text equals the two files with line ends normalised. The CSS holds the sage values `#F7F8F5`, `#DAEADF`, `#23624F`, `#202923`, a `:focus-visible` rule and a `max-width` media rule. The script file is under 300 lines and holds no tile title, metric name or number from the page | D-17, D-18, R-011 | P0 |
| TC-067 | Unit | The full page built with a title that mentions `https://example.test` | The checks of TC-012 pass on the full page: they read parsed tags, attributes and the style block, so the address in a title does not fail them. Inline `svg` elements carry no `xmlns`, `href` or `style` | N-1, SA-10, SA-3 | P0 |

### T-005: Configure, the info icon, the README

| ID | Type | Sets up / does | Asserts | Covers | Pri |
|---|---|---|---|---|---|
| TC-080 | Integration | The Configure panel of a page with one tile switched off in the file and one ignored entry | One checkbox per tile, hidden ones included, each with a label "Show <title>" and its source; `checked` matches `enabled`; the toggle button has `aria-expanded="false"` and the panel has `hidden`. The element `ignored` is inside the panel, with a line saying the paste lines leave ignored entries out. No switch exists for the ignored entry | R-007, D-4, PA-1 | P0 |
| TC-081 | Integration | The paste block and the switches' prepared lines: no `dashboard.toml`; then `gross_revenue` off in the file | With no file and every tile on, the paste block holds no `[[tile]]`. With gross revenue off it holds `[[tile]]`, `metric = "gross_revenue"`, `enabled = false`. Net revenue's `data-lines-off` holds `metric = "net_revenue"` and `enabled = false`; its `data-lines-on` is empty. An extra tile's `data-lines-on` holds its whole entry | R-007, D-11, D-17 | P0 |
| TC-082 | Integration | A project with an EMEA extra, a quarter override, a fixed-date tile, and a title holding `"` and `\`. Join each switch's lines for its built state; then every switch's off lines | Each text parses with `tomllib.loads`. Written as `dashboard.toml`, `load_tiles` gives tiles equal to the built ones (title, metric, `where`, period or dates, enabled); from the off lines, every tile is disabled | D-11, review's code-review note | P0 |
| TC-083 | Integration | Info icons on the full page | Every tile with a known metric has one `button.info` in its title band with `aria-label="Definition of <title>"`, `aria-describedby="definition"` and `data-definition` equal to the metric's description in `metrics.toml`. There is exactly one `role="tooltip"` element, hidden and empty. Every tile has one, since an entry with an unknown metric is no longer a tile | A-3, D-5 | P0 |
| TC-084 | Unit | Every control of the full page | `<html lang="en">`; a viewport meta; every `button` and `input` has text, a `label` or an `aria-label`; every card is labelled by its heading; no control has `tabindex="-1"`; better and worse are words beside the arrow | R-011 | P1 |
| TC-085 | Unit | `dashboard_page.js` as text | It holds the fixed lines "Copied" and "Could not copy; the query is selected, press Ctrl or Cmd+C"; it uses `showModal`, listens for `keydown` and for `click`, and returns focus with `.focus()` | R-009, R-011 | P2 |
| TC-086 | Unit | `README.md` | A "Dashboard" section names `python -m pydantic_agent dashboard`, `--as-of`, `dashboards/`, `dashboard.toml` and each of its keys, the four period names, and that hidden tiles are still in the file. The existing README tests pass unedited | R-013, DA-1, SA-8 | P0 |
| TC-087 | Unit | `docs/architecture.md`; the docstring of `harness/__main__.py` | Rows for the four dashboard modules with what they may depend on; `dashboard` in the `__main__.py` row; the data stores `dashboard.toml` and `dashboards/`; the docstring names `dashboard`. The existing architecture tests pass unedited | D-13, architecture changes | P1 |
| TC-088 | Integration | The pages of E2E-010 at both dates | Every tile with a value shows the formatted `direct` value for its own request and date, and its dialog's rows hold that value. At least the header's as-of date differs between the two pages | R-012, G-2 | P0 |

## Security cases

From the security review's hand-off, adopted as given. TC-SEC-02 is split so each half belongs to the task that first writes that text into the page.

| ID | Finding | Sets up / does | Asserts | Task | Pri |
|---|---|---|---|---|---|
| TC-SEC-01 | F-1 (CWE-79), SA-1 | Read `harness/dashboard_page.js` | It holds none of `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval(`, `Function(`, `setAttribute("on`, `setAttribute("style`; no `querySelector` call built from a template string or `+`; none of `localStorage`, `sessionStorage`, `document.cookie`, `fetch(`, `XMLHttpRequest`, `WebSocket` (D-11, N-1) | T-004 | P0 |
| TC-SEC-02a | F-1, F-2 (CWE-79, CWE-116), SA-2, PA-1 | (a) Build with each `HOSTILE` string as the title of a valid entry (cut to 80). (b) `render_page` on hand-built results whose row values, column names, warning, refusal sentence and failure kind are `HOSTILE` strings. (c) Build with each `HOSTILE` string as a `where` value, a metric name, a period and an unknown key | Parsed with `html.parser`: the only `script` and `style` elements are the two hashed blocks; every tag and attribute name is on the test's allow-list of what the template writes; no attribute starts with `on`. (a) and (b): each string appears as text equal to the input, in the title, the rows table or the note. (c): the entries are ignored; none of the strings is anywhere in the page; each stderr line holds its string only in the quoted form `metric_data.show` gives, on one line, with no raw control character | T-004 | P0 |
| TC-SEC-02b | F-1, F-2, SA-1, SA-2 | A temporary `metrics.toml` whose descriptions are `HOSTILE` strings; hostile titles on tiles with switches | The same allow-list holds. Each `data-definition` value equals the input. Each switch's prepared lines hold the title as a TOML string that `tomllib` reads back equal to the input | T-005 | P0 |
| TC-SEC-03 | F-2 (CWE-838), SA-1, SA-2 | The full page; the `.css` and `.js` files | The first element of `<head>` is the charset meta, then the policy, then the title, style and script. `<title>` holds fixed words and the as-of date only. Every id matches `t\d+(-[a-z-]+)?` or is one of the fixed ids of the page contract. The `.css` and `.js` hold no `</style`, `</script` or `<!--` | T-004 | P0 |
| TC-SEC-04 | F-3 (CWE-693), SA-3, D-19 | The policy meta of the built page; a `.css` fixture with CRLF line ends | The policy equals exactly `default-src 'none'; script-src 'sha256-…'; style-src 'sha256-…'; base-uri 'none'; form-action 'none'`, with each hash recomputed in the test from the parsed block's text (SHA-256, standard base64). The CRLF fixture gives the same hash as its LF form. The policy meta comes before the style and the script | T-004 | P0 |
| TC-SEC-05 | F-4 (CWE-20, CWE-843), SA-4, SA-5, PA-1 | Entries: `title = 5`; `enabled = "no"`; `from = 2026-04-01` unquoted; `from` as a date with a time; `where = "x"`; `where = { region = 5 }`; `where = { "region; DROP" = "x" }`; `metric = 7`. A spy on `metric_data.value_problem` | Each entry is ignored with one stderr line; the page is written with the other tiles; exit 0. `value_problem` was never called for an entry that the entry's own checks or `check_request` refused | T-003 | P0 |
| TC-SEC-06 | F-4 (CWE-117), SA-5, PA-1 | A title with `\u001b`; with a right-to-left override; of 81 characters. An entry key holding `\u001b`. A file that is not UTF-8. A file holding a NUL | The four entries are ignored. Their stderr lines, stdout and the page hold no raw escape character or right-to-left override; each line is at most one line long. The non-UTF-8 file and the NUL file exit 2 with one stderr line and no page | T-003 | P0 |
| TC-SEC-07 | F-5 (CWE-22, CWE-59, CWE-377), SA-6 | `dashboards` as a link to another folder; `dashboards` as a file; `render_page` replaced to raise after an earlier good build; no `--as-of` | Link and file: exit 1, one line, the link's target is empty. Failed render: exit 1, the old page's bytes are unchanged and no `.tmp` file is left. The written name is `as_of=<date>.html` for the date `curated_file` returned | T-001 | P0 |
| TC-SEC-08 | F-6 (CWE-200, CWE-209), SA-7 | The failing-query stub of TC-032, run through the command with `--config <full path>` | The page's text and attributes hold none of the project root, the lake root or the home folder. The header's command has no `--config` | T-002 | P0 |
| TC-SEC-09 | F-7 (CWE-200), SA-8 | The Configure panel; the README | The panel holds the line "Hidden tiles are still in this file". The README's Dashboard section says the same | T-005 | P1 |
| TC-SEC-10 | F-8, SA-9 | `Toolbox.query_metric` on a valid request; an offline scripted `ask` and its trace file | The tool output's keys are exactly `query_id`, `metric`, `columns`, `row_count`, `truncated`, `preview`, `warnings`, `seconds`. The trace file holds no `params` | T-004 | P0 |

F-9 (exhaustion) is covered by TC-043 (cap before any query) and TC-010 (one connection through `sql_runner.connect`). F-10 (dependencies) by TC-009. F-11 (later readers) needs no test here; it is carried to the monitor's review.

## Manual cases at verify

Done by the user, with the orchestrator, in a real browser on the page opened from disk (`file://`). No server. Reason they are manual: no browser test tool is installed and none may be added (I-9, OQ-1).

**Set-up, once.** In the project folder, with no key set:

1. `python -m harness init-lake --as-of 2026-04-30` and `python -m harness init-lake --as-of 2026-05-14`. The curated file as of 2026-04-30 now on disk is older than the current lake code: `units_sold` fails on it with a database error. Rebuild both first.
2. Write the sample `dashboard.toml` of E2E-010 (it includes the typo entry), plus one extra tile titled `<b>bold</b> & "quoted"`.
3. `python -m pydantic_agent dashboard --as-of 2026-05-14`, then `--as-of 2026-04-30`. Each prints a path and exits 0, with one line saying the typo entry was ignored and why.
4. Open `dashboards/as_of=2026-05-14.html` by double-clicking it. Open the browser's console.

| ID | Level | Steps | Expected | Covers |
|---|---|---|---|---|
| M-01 | Visual/UX | Turn the network off. Reload the page. Look at the console | Sage title bands, white cards, the same layout as prototype v4's cards. The console shows no blocked request and no policy violation. The title `<b>bold</b> & "quoted"` shows as those characters | R-011, N-1, SA-3, UF-011, UF-013 |
| M-02 | Exploratory | Click Query on Net revenue. Close with the Close button. Open again; press Escape. Open again; click the dimmed area outside | The dialog opens with the tile's title and the as-of date. Each of the three ways closes it. After each, the focus ring is on that tile's Query button | R-009, UF-009 |
| M-03 | Exploratory | In the dialog, click "Copy query". Paste into a text editor | Either the line "Copied" and the pasted text is the SQL with its parameters; or the query is selected and the line reads "Could not copy; the query is selected, press Ctrl or Cmd+C", and that key press then copies it. Note which happened | R-009, spec O-6, OQ-1 |
| M-04 | Visual/UX | Click Query on the month-to-date tile ("No data for this period") | It says no query ran and why. "Copy query" is greyed and cannot be pressed. No card on the page is for the typo entry | R-009, PA-1, UF-009, UF-015 |
| M-05 | Exploratory | Click "Configure tiles". Switch "Show Net revenue" off. Switch a tile that was hidden on. Reload the page | Off: the tile leaves at once, the header count drops by one, the ranks renumber with no gap, and the paste block gains `metric = "net_revenue"` and `enabled = false`. On: the tile appears in its place in the order. The panel shows "Hidden tiles are still in this file" and "1 entry in dashboard.toml was ignored", with the note that the paste lines leave it out. After reload the page is as built | R-007, D-4, D-11, SA-8, UF-008 |
| M-06 | Visual/UX | Copy the paste block into `dashboard.toml`, replacing its `[[tile]]` entries. Build again and open the new page | The tiles switched off in M-05 are hidden in the new page; nothing else changed; exit 0 | R-007, D-11, UF-008 |
| M-07 | Visual/UX | Point at the info icon of Net revenue. Tab to the icon of the next tile. Press Escape. Scroll so a first-row card touches the top of the window and point again | One line, the metric's description, sits just above that card, lined up with its left edge, and covers nothing inside any card. Escape, moving away and scrolling hide it. At the top edge it is still readable | A-3, UF-010, monitor O-7 |
| M-08 | Visual/UX | Reload. Use only Tab, Shift+Tab, Enter, Space and Escape: open Configure, flip a switch, reach an info icon, open a dialog, copy, close | Every control is reached, each with a visible focus ring. Inside the dialog, Tab stays in the dialog. Nothing needs the mouse | R-011, UF-011 |
| M-09 | Visual/UX | Narrow the window to about 375 px. Then view the page in greyscale (or print preview in black and white) | Cards stack in one column with no sideways scroll. Each change still reads "better" or "worse" with its arrow | R-011, UF-011 |
| M-10 | Cross-browser | Repeat M-02, M-03 and M-07 in a second browser (Safari if the first was Chrome, or the other way round). Repeat M-01's console check there | The same results. Copy may take the other route of M-03; either is a pass | R-009, R-011, SA-3 |
| M-11 | Visual/UX | Open `dashboards/as_of=2026-04-30.html` beside the first page. The user says which tile moved most as of 2026-05-14 and why, timed | Under one minute. The answer is tile "#1 · largest change". The two pages show different as-of dates and at least one different value | Spec success metric, R-006, R-012 |

## Checks that are commands, not tests

| ID | Command | Expect | Covers |
|---|---|---|---|
| CK-1 | `.venv/bin/python -m pytest -q` after every task | All green; the count is the existing tests plus the new ones; no existing test file edited | I-1, I-2, R-013 |
| CK-2 | `python -m pydantic_agent dashboard --as-of 2026-05-14`, `--as-of 2026-04-30`, and `python -m harness dashboard`, with no key set | Each prints a path and exits 0 | G-1, DA-1, verify |
| CK-3 | `git diff --stat main -- harness/loop.py harness/tools.py harness/answer_gate.py harness/answer_figures.py harness/evals.py evals/golden.toml metrics.toml pydantic_agent/` | Empty | N-3, I-4 |
| CK-4 | `git diff --name-only main` | Only the four new modules, `dashboard_page.css`, `dashboard_page.js`, `harness/__main__.py`, `config.py`, `sql_runner.py`, `metric_data.py`, `.gitignore`, `README.md`, `docs/architecture.md`, new files under `tests/`, and this feature's `.sdlc` records | I-8, D-13 |
| CK-5 | `wc -l harness/dashboard*.py harness/dashboard_page.js`; grep the four modules for an f-string that builds markup without the escape function | Each at most 300 lines; no such f-string | I-3, I-10, review's code-review note |
| CK-6 | `git status --short dashboards/` after a build | Nothing listed: the folder is ignored | D-10 |

## Failure categories

| Category | Cases | Count |
|---|---|---|
| Not allowed (5a) | Not applicable: one local user, no sign-in, no roles | 0 |
| Not there (5b) | E2E-003, TC-002, TC-042 | 3 |
| Bad input (5c) | E2E-006, E2E-007, E2E-008, TC-013, TC-043, TC-044, TC-045, TC-047, TC-049, TC-SEC-05, TC-SEC-06 | 11 |
| Wrong moment (5d) | TC-SEC-07 (a failed build keeps the old page) | 1 |
| Something it depends on fails (5e) | TC-032, TC-033, TC-SEC-08 (the database); no outside service exists | 3 |
| Feature flags (5f) | Not applicable: no flag | 0 |
| Limits (5g) | TC-043 (50 tiles, 256 KB), TC-047 (80 characters), TC-064 (20 rows) | 3 |
| Awkward data (5h) | TC-024, TC-031, TC-035, E2E-011, TC-048, TC-SEC-02a, TC-SEC-02b, TC-082 | 8 |
| Events and metrics (5i) | Not applicable: none in the MVP | 0 |
| Security (5j) | TC-SEC-01 to TC-SEC-10 (11 cases) | 11 |
| Known bugs (5k) | Not applicable: no knowledge base is loaded | 0 |
| Combinations (5l) | The six statuses × ranked or not are covered in full by TC-027 | 1 |

## Coverage

### Requirements and must-nots

| Requirement | Cases | Coverage |
|---|---|---|
| R-001 | E2E-001, E2E-002, E2E-003, E2E-005 | Full |
| R-002 | TC-004, E2E-001, TC-007 | Full |
| R-003, A-4 | TC-040, TC-041, TC-042, TC-044, TC-049, E2E-007, E2E-008 | Full |
| R-004 | TC-005, TC-020, TC-021, TC-022 | Full |
| R-005, A-6 | TC-007, TC-025, TC-026 | Full |
| R-006 | TC-027, TC-028 | Full |
| R-007 | E2E-009, TC-046, TC-080, TC-081, TC-082; M-05, M-06 | Full; the switch acting on the open page is manual |
| R-008, A-5 | TC-029 to TC-035, E2E-011, TC-044, E2E-007 | Full |
| R-009 | TC-061 to TC-065, TC-085; M-02, M-03, M-04 | Full; copy, closing and focus return are manual |
| R-010 | TC-008, E2E-005 | Full |
| R-011 | TC-012, TC-066, TC-067, TC-084; M-01, M-08, M-09 | Full; keyboard use, focus and the look are manual |
| R-012 | TC-006, TC-023, TC-028, TC-088 | Full |
| R-013 | TC-086, CK-1 | Full |
| A-2 | TC-025 | Full |
| A-3 | TC-083, TC-SEC-02b; M-07 | Full; the tooltip's position is manual |
| N-1 | E2E-004, TC-012, TC-067, TC-SEC-01; M-01 | Full |
| N-2 | TC-009, TC-006, TC-061 | Full |
| N-3 | TC-010, CK-3 | Full |
| N-4 | TC-032, TC-033, TC-044, E2E-007 | Full |

### Design decisions and amendments

| Decision | Cases | | Decision | Cases |
|---|---|---|---|---|
| D-1 | TC-009 | | D-16 | TC-009, TC-012, TC-SEC-02a |
| D-2 | TC-001, TC-002, E2E-004 | | D-17 | TC-066, TC-081, TC-SEC-01 |
| D-3 | TC-020, TC-021, TC-023, TC-024 | | D-18 | TC-066 |
| D-4 | TC-046, TC-080, E2E-009 | | D-19 | TC-SEC-04, TC-012 |
| D-5 | TC-025, TC-083 | | D-20 | TC-004 |
| D-6 | TC-027 | | D-21 | TC-031 |
| D-7 | E2E-008, TC-043 | | D-22 | TC-043, TC-044, TC-049 |
| D-8 | TC-003, TC-008 | | D-23 | TC-030, TC-045, TC-SEC-05 |
| D-9 | TC-022, TC-026 | | D-24 | TC-061, TC-SEC-08 |
| D-10 | TC-011, TC-SEC-07, CK-6 | | D-25 | E2E-005 |
| D-11 | TC-081, TC-082, TC-SEC-01; M-05, M-06 | | DA-1 | E2E-001, E2E-005, TC-086 |
| D-12 | TC-043, TC-047, TC-064 | | SA-1 | TC-SEC-01, TC-SEC-03 |
| D-13 | TC-001, TC-003, TC-060, TC-087, CK-4 | | SA-2 | TC-SEC-02a, TC-SEC-02b, TC-SEC-03 |
| D-14 | TC-060, TC-061 | | SA-3 | TC-SEC-04, TC-067; M-01 |
| D-15 | TC-003 | | SA-4 | TC-032, TC-033, TC-SEC-05 |
| SA-5 | TC-043, TC-SEC-05, TC-SEC-06 | | SA-6 | TC-SEC-07 |
| SA-7 | E2E-005, TC-SEC-08 | | SA-8 | TC-SEC-09, TC-086 |
| SA-9 | TC-060, TC-SEC-10 | | SA-10 | TC-012, TC-067 |
| PA-1 | E2E-007, TC-044, TC-045, TC-048, TC-049, TC-080, TC-SEC-02a, TC-SEC-05, TC-SEC-06 | | PA-2 | TC-035, E2E-011 |
| PA-3 | TC-013, TC-001 | | PA-4 | TC-034, E2E-010, E2E-011 |
| PA-5 | TC-025, TC-027 | | PA-6 | E2E-011, TC-033, TC-023 |
| PA-7 | TC-032, TC-SEC-08 | | PA-8 | TC-030 |

### Security findings and callouts

| Finding | Severity | Cases |
|---|---|---|
| F-1 | Medium | TC-SEC-01, TC-SEC-02a, TC-SEC-02b |
| F-2 | Low | TC-SEC-02a, TC-SEC-02b, TC-SEC-03 |
| F-3 | Low | TC-SEC-04; M-01 |
| F-4 | Low | TC-SEC-05, TC-SEC-06, TC-043, TC-044, TC-048, TC-049 |
| F-5 | Low | TC-SEC-07 |
| F-6 | Low | TC-SEC-08, TC-032, E2E-005 |
| F-7 | Low | TC-SEC-09 |
| F-8 | Info | TC-SEC-10, TC-060 |
| F-9 | Info | TC-043, TC-010 |
| F-10 | Info | TC-009 |
| F-11 | Info | None here; carried to the monitor's review |
| SC-001 | | TC-SEC-01 to TC-SEC-04 |
| SC-002 | | TC-SEC-08, TC-SEC-09, TC-061 |
| SC-003 | | TC-048, TC-SEC-05, TC-043 |

LLM01 to LLM10: not applicable. The review found no AI surface; E2E-004 proves no model is opened.

### Flows

| Flow | Cases | Coverage |
|---|---|---|
| UF-001 | E2E-001, E2E-002, TC-006 to TC-008 | Full |
| UF-002 | E2E-003 | Full |
| UF-003 | E2E-006, E2E-008, TC-043, TC-SEC-06 | Full |
| UF-004 | TC-SEC-07 | Full |
| UF-005 | TC-040 to TC-042, TC-046, E2E-009, E2E-010 | Full |
| UF-006 | TC-007, TC-025 to TC-028 | Full |
| UF-007 | TC-029 to TC-035, E2E-011 | Full |
| UF-008 | TC-080 to TC-082, TC-SEC-09; M-05, M-06 | Full with the manual cases |
| UF-009 | TC-061 to TC-065; M-02 to M-04 | Full with the manual cases |
| UF-010 | TC-083; M-07 | Full with the manual case |
| UF-011 | TC-012, TC-067, TC-084; M-01, M-08, M-09 | Full with the manual cases |
| UF-012 | E2E-005 | Full |
| UF-013 | TC-SEC-01 to TC-SEC-04; M-01 | Full |
| UF-014 | TC-048, TC-SEC-05 | Full |
| UF-015 | E2E-007, TC-044, TC-045, TC-049, TC-080, TC-SEC-05, TC-SEC-06 | Full |

## Automation strategy

| Manual level | Cases | Could it be automated? | How | Worth it? |
|---|---|---|---|---|
| Visual/UX | 7 | Yes, with a browser test tool (M-11 stays the user's own reading) | Playwright on the `file://` page | Not now: it is a new dependency (I-9). Revisit when the page moves to the portal the user expects |
| Exploratory | 3 | Yes, the same way | Dialog, copy and switch tests | The same |
| Cross-browser | 1 | Yes, a browser matrix | Playwright projects | Only if a browser difference is found at verify |

Order: each task writes its own cases first and sees them fail. Security cases are written with the task that first writes the text they attack. The manual cases run once, at verify, after T-005.

## Gaps

| Gap | Why | What to do |
|---|---|---|
| Browser behaviour has no automated test: copy, focus return, Escape, switches, renumbering, the tooltip's place | No browser test tool; none may be installed | M-01 to M-10 at verify. A defect found there is fixed before review |
| An ignored entry is dropped by the paste block | PA-1: the panel says so in words; whether the user reads it is seen at M-05 | None beyond M-05 |
| A real "no rows" result and a real database failure | The sample data gives neither on demand | Stubbed in TC-031 and TC-032 |
| The 100-query worst case (50 tiles, each timing out) | 1,000 seconds of waiting proves nothing a unit test does not | The cap and the timeout are each tested (TC-043; the existing `run_query` tests) |
