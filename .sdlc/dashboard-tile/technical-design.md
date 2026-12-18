# Dashboard tile — technical design

> Status: approved by the user on 2026-12-18 ("Approve"). Spec: `feature-spec.md` (approved 2026-12-17, amended 2026-12-18). Prototype: `prototype/v4`. Decisions marked "user" were answered by the user in the grill of 2026-12-18 (`conversation-design.md`); the research behind them was done by a read-only subagent and spot-checked against the code and the lake.

## TL;DR

- `python -m harness dashboard [--as-of DATE]` writes `dashboards/as_of=DATE.html`: one file, no model, no key, no network.
- Four new modules, one step each, as `compare` is split: read the tiles, resolve periods, compute results through the metric layer, render the page. Six existing files change by a few lines each.
- Every number comes from `run_metric`. A whole month or quarter is one metric request; a to-date tile is two requests and the dashboard works out the change.
- Every tile and pop-up is written as HTML at build time, with every value escaped. The page's script holds no data, and a content security policy blocks anything from outside.
- Amendments A-2 (rates change in points) and A-3 (info icon with the definition) are built now (user). A-1 (moved tiles first) waits for the monitor.

## MVP scope

In: requirements R-001 to R-013, amendments A-2 and A-3. Deferred, as in the spec: a server or browser memory for switches, the rows layout, sliced tiles, charts, the monitor's table and order (A-1).

## Decision log

| ID | Decision | Chosen | Rejected | Why | By |
|---|---|---|---|---|---|
| D-1 | Module split | `dashboard_tiles.py`, `dashboard_periods.py`, `dashboard.py`, `dashboard_page.py` | One module | The 300-line limit; compute returns plain data so tests assert on numbers, as `harness/compare.py:1-5` does | obvious |
| D-2 | Settings without a model | `dashboard` is dispatched before `load_config`, like `compare` (`harness/__main__.py:139-142`); a new `config.load_settings(path)` returns root, lake root and limits; `--model` is ignored | Calling `load_config` | It stops on an unset key for a profile such as `gemini` (`harness/config.py:169-170`); spec O-3, N-1 | obvious |
| D-3 | To-date comparison | Two requests without `every`: the period, and the same days of the previous period; the dashboard computes change and percent with the metric layer's formula (`harness/metric_query.py:138`) | No comparison on to-date tiles; extending `compare` | `every` refuses a part month (`metric_query.py:239-244`); extending `compare` would change the agent's tool, which N-3 forbids; the prototype shows it | user: "Yes, two requests" |
| D-4 | Switched-off tiles | Computed and written into the page hidden; a switch shows or hides them at once | Not computed until the next build | Matches the prototype; a few small queries | user: "Yes, compute and hide" |
| D-5 | Amendments A-2 and A-3 | Both built now | With the monitor | The metric layer already returns the point change (`change`) and the description (`harness/metrics.py:107`); avoids reworking the tile | user: "Both now" |
| D-6 | Ranking with points | Every ranked tile is ordered by the size of its percent change, rates included, until the monitor settles its O-1 | Ranking rates by points | One comparable number today | follows D-5 |
| D-7 | Bad `dashboard.toml` | Exit 2, as for a bad `metrics.toml` (`__main__.py:126-128`); spec R-003 amended | Exit 1 as first written | One convention for config errors | user: "Yes, exit 2" |
| D-8 | Header's arrival day | The orders' last arrival day | The latest of any table; both | The tiles' own notes use it (`harness/metric_data.py:28`, `:50`) | user: "The orders' day" |
| D-9 | Fixed-date tiles | Compared only when the range is exactly one calendar month or quarter; otherwise "no comparison" | An equal-length range before it; never | Unlike periods mislead | user: "Only whole months or quarters" |
| D-10 | Output | `dashboards/as_of=DATE.html` under the project root; `dashboards/` added to `.gitignore`; written to a temporary file, then moved into place | `runs/`; kept in git | Built output; the monitor's rows can sit beside it | user: "dashboards/, ignored by git" |
| D-11 | Keeping a switch | The Configure panel shows the lines to paste into `dashboard.toml`; the page remembers nothing | Browser memory | Could not be verified for a file opened from disk; spec A-1 | user: "Paste the shown lines" |
| D-12 | Limits | At most 50 tiles (counting switched-off ones); the pop-up shows the first 20 rows and "N more"; a title is at most 80 characters | Higher or no cap | Mirrors `MAX_WHERE_VALUES` (`metric_query.py:24`) and `preview_rows` | user: "Yes, 50 tiles and 20 rows" |
| D-13 | Existing files that change | `__main__.py`, `config.py`, `sql_runner.py`, `metric_data.py`, `.gitignore`, `README.md` (and `docs/architecture.md`) | Rebuilding the parameters by a second `build_sql` call | The pop-up shows what was recorded when the query ran | user: "Yes, all six" |
| D-14 | The SQL in the pop-up | `QueryResult` gains `params: list` (default empty), set by `run_query` (`harness/sql_runner.py:71-88`); the page shows `result.sql`, `result.params` and the curated file's name | Reconstructing them | "The query that ran" is recorded, not rebuilt (N-2) | user (D-13) |
| D-15 | Reading the arrival day | New public `metric_data.last_arrival(con, source)`, used by `arrival_gap` too | SQL in the dashboard | The dashboard writes no SQL (N-2) | user (D-13) |
| D-16 | Producing HTML | Python string building; every value passes through `html.escape`; no template package | Jinja | Not installed; no new dependency (definition of done) | user: shared view |
| D-17 | Data and script | Tiles, pop-ups and the paste lines are complete HTML at build time; the script only shows, hides, renumbers and copies | A JSON blob rendered by script | Keeps data out of executable script (SC-001) | user: shared view |
| D-18 | Styles and script | `harness/dashboard_page.css` and `dashboard_page.js`, read at build and copied into the page; the kit's `tokens.css` values are copied into the CSS file | Linking the kit's files; `components.mjs` | One file opened from disk; the kit's module needs a server | user: shared view |
| D-19 | Content security policy | A meta tag: `default-src 'none'`, with a SHA-256 hash for the one style block and the one script block, `base-uri 'none'`, `form-action 'none'`; no `style=""` or `on…=""` attributes anywhere | No policy | Blocks anything from outside and any injected script (N-1, SC-001) | user: shared view |
| D-20 | Automatic titles | `name.replace("_", " ").capitalize()`: "Net revenue" | A title field in `metrics.toml` | No change to `metrics.toml` (spec 7c) | user: shared view |
| D-21 | Empty result | A query that returns no row, or a null value, is its own state: "No rows for this period" | Showing 0 | A null is not zero (`metric_query.py:98-113`) | user: shared view |
| D-22 | What a bad entry is | The file as a whole (not TOML, wrong shape, over 50 tiles) stops the build (exit 2). One entry's problem (unknown key, wrong type, unknown metric, bad period, a refused request) is that tile's error | Stopping on any entry problem | R-008, N-4 | follows spec |
| D-23 | Telling an entry problem from a data refusal | The dashboard calls the metric layer's own checks first (`check_request`, `metric_data.value_problem`): a problem there is "Tile could not be built". A refusal from `run_metric` after that is "No data for this period", with the metric layer's text | Matching on message text | No text matching; both checks are public | obvious |
| D-24 | Path shown | The curated file's name only (SC-002) | Its path | `lake.py:76` puts the absolute folder in its error; that goes to the terminal, never the page | user: shared view |
| D-25 | Second agent version | `python -m pydantic_agent dashboard` works too, because both share `main` (ADR 0004); it builds the same page | Hiding it there | No extra code | obvious |

### Open questions

| # | Question | Owner | Blocks |
|---|---|---|---|
| OQ-1 | Copy, focus return and keyboard use cannot be proven in pytest (no browser tool is installed). They are checked in a real browser at verify. | verify, with the user | Nothing in build |
| OQ-2 | How a percent change and a point change are ranked against each other. | monitor design (its O-1) | Nothing here (D-6) |

## How it works

The command reads the settings, finds the curated file for the date, loads the metrics and the tiles, and opens the file read-only. For each tile it resolves the period, asks the metric layer, and records a result. It ranks the results, renders one HTML string and writes it.

```mermaid
flowchart LR
    CLI["__main__: dashboard"] --> S[config.load_settings]
    CLI --> T["dashboard_tiles.load_tiles (metrics.toml + dashboard.toml)"]
    CLI --> B[dashboard.build_dashboard]
    B --> P[dashboard_periods.resolve_period]
    B --> M["metric_query.run_metric (existing)"]
    M --> C[(curated as_of=DATE.duckdb, read-only)]
    B --> R[dashboard_page.render_page]
    R --> F[dashboards/as_of=DATE.html]
```

*Caption: the new modules in order; only `run_metric` touches the data.*

```mermaid
sequenceDiagram
    participant B as build_dashboard
    participant Q as metric layer
    B->>Q: check_request, value_problem (entry all right?)
    alt entry problem
        B-->>B: status bad_entry
    else whole month or quarter
        B->>Q: run_metric(every, compare previous)
    else to date
        B->>Q: run_metric(period)
        B->>Q: run_metric(same days, previous period)
    end
    Q-->>B: QueryResult (sql, params, rows, warnings) or QueryRejected
    B-->>B: status, value, change, rank
```

*Caption: one tile; a rejection becomes that tile's state and the loop goes on.*

## Changes by layer

### Data model

**`dashboard.toml`** (project root, optional):

| Key | Type | Default | Rule |
|---|---|---|---|
| `[[tile]]` | array of tables | none | At most 50 with the automatic tiles |
| `metric` | string | required | A name in `metrics.toml` |
| `title` | string | absent | Present: an extra tile. Absent: changes the automatic tile of `metric`. 1 to 80 characters |
| `where` | table of string or list of strings | `{}` | The metric request's own rules |
| `period` | string | `last_complete_month` | One of `last_complete_month`, `last_complete_quarter`, `month_to_date`, `quarter_to_date` |
| `from`, `to` | date strings | absent | Both or neither; not together with `period` |
| `enabled` | boolean | `true` | |

Any other top-level table (the monitor's future `[monitor]`) is ignored. A second entry without a title for the same metric is that entry's error.

**In memory** (frozen dataclasses):

| Type | Fields |
|---|---|
| `Tile` | `key`, `title`, `metric`, `where`, `period`, `start`, `end`, `enabled`, `source` ("automatic" or "dashboard.toml"), `problem` (an entry's own error, else "") |
| `Period` | `start`, `end`, `kind`, `label`, `every` ("month", "quarter" or ""), `previous_start`, `previous_end`, `previous_label` (the last three empty when there is nothing to compare with) |
| `TileResult` | `tile`, `period`, `status`, `value`, `change`, `percent_change`, `message`, `queries` (the `QueryResult`s that ran), `rank` |
| `Dashboard` | `as_of`, `last_arrival`, `curated_name`, `results` (in display order) |

`status` is one of `ok`, `incomplete`, `no_rows`, `refused`, `bad_entry`. A tile is ranked when it is `ok` and has a change.

**Periods** (`resolve_period`), for as of 2026-05-14:

| Kind | Period | Previous | Requests |
|---|---|---|---|
| `last_complete_month` | 2026-04-01 to 04-30 | March | One, `every: month`, `compare: previous` |
| `last_complete_quarter` | 2026-01-01 to 03-31 | Q4 2025 (no data: "no comparison") | One, `every: quarter`, `compare: previous` |
| `month_to_date` | 05-01 to 05-14 | 04-01 to 04-14 | Two, no `every` |
| `quarter_to_date` | 04-01 to 05-14 | 01-01 to 02-14 | Two, no `every` |
| fixed | as written | The month or quarter before, only when the range is exactly one | One |

The previous end of a to-date period is its end moved back one month or one quarter, held to that month's last day.

### Command contract

| Case | Exit | Output |
|---|---|---|
| Built | 0 | The page's path; then "N tiles have a problem" when N > 0 |
| No curated file for the date | 1 | `LakeError`'s line naming `init-lake --as-of DATE` (`harness/lake.py:76`); nothing written |
| The page cannot be written, or the database fails to open | 1 | One line with the error type, as `__main__.py:107-111` does |
| Bad `harness.toml`, `metrics.toml` or `dashboard.toml` | 2 | `harness: error: <file>: <what>`, with the line for a TOML error |

### Backend

| File | Change |
|---|---|
| `harness/dashboard_tiles.py` (new) | `Tile`; `load_tiles(path, metrics) -> list[Tile]`: automatic tiles in `metrics.toml` order, then extras in file order; raises `ConfigError` for the whole-file problems of D-22 |
| `harness/dashboard_periods.py` (new) | `Period`; `resolve_period(tile, as_of) -> Period`. Pure date arithmetic |
| `harness/dashboard.py` (new) | `TileResult`, `Dashboard`, `BuildContext` (`as_of`, `limits`, `curated_name`); `build_dashboard(con, tiles, metrics, context) -> Dashboard`; the ranking |
| `harness/dashboard_page.py` (new), `dashboard_page.css`, `dashboard_page.js` | `render_page(dashboard, metrics) -> str` |
| `harness/__main__.py` | A `dashboard` subparser with `--as-of`; `_dashboard(name, args)` called before `load_config`; about 25 lines |
| `harness/config.py` | `Settings` (`root`, `lake_root`, `limits`) and `load_settings(path)`; `load_config` uses it for the same three values |
| `harness/sql_runner.py` | `QueryResult.params: list = field(default_factory=list)`, set in `run_query` |
| `harness/metric_data.py` | `last_arrival(con, source) -> date | None`; `arrival_gap` calls it |
| `.gitignore`, `README.md`, `docs/architecture.md` | `dashboards/`; a "Dashboard" section; the module rows and the two new data stores |

| Requirement | Lands in |
|---|---|
| R-001 | `__main__.py`, `config.py`, `dashboard_page.py` (writing the file) |
| R-002, R-003 | `dashboard_tiles.py` |
| R-004 | `dashboard_periods.py` |
| R-005, A-2 | `dashboard.py` (value, change), `dashboard_page.py` (format) |
| R-006, R-008, R-012 | `dashboard.py` |
| R-007, R-009, R-011, A-3 | `dashboard_page.py`, `.css`, `.js`; `sql_runner.py` (R-009's parameters) |
| R-010 | `metric_data.py`, `dashboard.py`, `dashboard_page.py` |
| R-013 | `tests/test_dashboard*.py`, `README.md` |

The dashboard modules import `metrics`, `metric_query`, `metric_data`, `sql_runner`, `lake` and `config`. They import nothing from `loop`, `tools`, `app`, `models` or `pydantic_agent`.

### Frontend (the page)

One HTML document, built by `render_page`:

| Part | Content |
|---|---|
| Head | Title, the policy meta tag (D-19), one `<style>`, one `<script>` |
| Header | As-of date, orders' last arrival day, "N of M tiles shown", the command |
| Configure panel | One switch per tile with its source; the paste lines |
| Tile card | Title band with rank and the info icon (A-3); value by unit; change badge (percent, or points for a rate, A-2) with "better" or "worse" when the metric has `good_when`; "vs" label; period; note for `incomplete`, `no_rows`, `refused`, `bad_entry`; "As of"; Query button |
| Query dialog (one per tile) | Each query's SQL, parameters and file name; Copy query; first 20 rows; the request |
| Tooltip | One element, placed above the hovered or focused card |

The script (static, under 300 lines): open and close dialogs, copy with the selection fallback of prototype v4, toggle tiles and rebuild the paste lines from each switch's prepared text, renumber the visible ranks, place the tooltip, Escape handling. Formatting: currency two decimals with separators and no symbol; percent one decimal and "%"; count whole; change one decimal.

## Architecture changes

`docs/architecture.md`: add rows for the four dashboard modules ("may depend on": config, lake, metrics, metric_query, metric_data, sql_runner), add "dashboard" to the `__main__.py` row, and add two data stores: `dashboard.toml` (optional, read by the dashboard) and `dashboards/` (written only by the dashboard).

ADR added on approval: **0005, "The dashboard is a static page built from metric requests"** (D-1, D-16 to D-19: no model, numbers only through `run_metric`, data never in script, nothing loaded from outside). No ADR is superseded; ADR 0002 and 0003 are followed as they are.

## Security, reliability, performance (MVP only)

- **SC-001 (markup injection):** every value from `dashboard.toml`, the data and error texts is escaped for text or attribute context by one helper; no data inside `<script>`; D-19's policy. A test feeds a title holding `<script>`.
- **SC-002 (paths):** only the curated file's name appears in the page (D-24).
- **SC-003 (new input):** every tile goes through `check_request` and `run_metric` unchanged, so values stay bound parameters (ADR 0002); 50-tile cap; 80-character titles.
- **Reliability:** a tile's failure is its own state (D-22, D-23); the page is written to a temporary file and moved, so a failed build leaves the old page.
- **Performance:** at most 100 small local queries (50 tiles, two each), each under `query_timeout_seconds` (10) and `max_rows_fetched` (`harness.toml`). No target beyond that.

## Testing approach

Offline, in `tests/test_dashboard*.py`, using the session fixture that builds both as-of dates (`tests/conftest.py:22-26`).

- **Numbers (R-012):** for every tile at both dates, the result equals a direct `run_metric` call; to-date tiles against two calls.
- **Periods (R-004, D-9):** table-driven, including month ends and the first quarter of the data.
- **Tiles file (R-002, R-003, D-22):** automatic tiles, overrides, extras, each whole-file and per-entry problem.
- **States and order (R-006, R-008):** one bad entry among good ones; an incomplete tile unranked; exit 0 and the printed count.
- **Page (R-005, R-007, R-009 to R-011):** parsed with the standard library's `html.parser`: tile count and order, texts, dialog content equal to `QueryResult.sql` and `params`, no `src`, `href`, `url(`, `@import` or `http`, policy hashes equal to the blocks.
- **Must-not rules:** sockets patched to raise and `load_config` and `open_session` stubbed to refuse (as `tests/test_compare.py:151-158`); a test that the dashboard modules hold no `SELECT`; the existing suite passes with no edited expectation.
- **Left to verify (OQ-1):** copy, focus and keyboard, in a real browser.

No real-model run is needed: the feature changes nothing the model sees.

## Rollout

No flag. The command is new and nothing calls it. Merged to `main` when verified and reviewed, on the user's word.

## Source control

| Field | Value |
|:------|:------|
| **Feature Branch** | `feature/dashboard-tile` |
| **Base Branch** | `main` |
| **Created At (`build` pre-flight)** | 2026-12-18, worktree `../data-agent-harness-dashboard-tile` |

### Repositories touched

| # | Repository root | Reason in scope | Pre-implement action |
|---|---|---|---|
| 1 | `/Users/dakshinamurthybm/harness-engineering/data-agent-harness` | The four dashboard modules, the six small changes, tests and records | `pending` |

### Stacks in scope

| Stack name | Role | Language / framework | Why in scope |
|---|---|---|---|
| `backend` | backend | python / none | Every change lands in `harness/` and `tests/` |

Out of scope: none; one stack is configured.

## Amendment approved after the design (2026-12-18)

The user: "Make sure this is being built against pydanticAI and not the local harness", then "Shared code, run as pydantic_agent (Recommended)" and "Yes, PydanticAI is the agent (Recommended)".

| # | Changes | Before | After |
|---|---|---|---|
| DA-1 | D-25, R-001, R-013 | The command is `python -m harness dashboard`; it also works as `python -m pydantic_agent dashboard`. | The dashboard is run, documented and verified as `python -m pydantic_agent dashboard [--as-of DATE]`. The README section and the page header's "built by" line show that form (the header shows the name of the version that built it). The command-line tests drive `pydantic_agent.__main__`; one test keeps `python -m harness dashboard` working, since both share `main` (ADR 0004). |

Nothing else moves: the dashboard modules stay in `harness/`, where data-reading code has its one copy, and nothing in `harness/` imports `pydantic_agent` (ADR 0004). The dashboard uses no agent, so no PydanticAI code runs when it is built.

## Amendments from the security review (2026-12-18)

Review: `security-review.md` (approve with conditions; 0 Critical, 0 High, 1 Medium, 6 Low, 4 Info). The user's answers: "Yes, add it (Recommended)" for the failed-query state, "Yes, adopt all (Recommended)" for the other conditions, and on switched-off tiles: "This will be a static html for some time. It will eventually move to a portal which is dynamically handled".

| # | Finding | Changes | After |
|---|---|---|---|
| SA-1 | F-1 (Medium) | D-17, D-18 | The page's script sets text and visibility only (`textContent`, `hidden`, `classList`); it never builds markup. Element ids come from a tile's position (`t1`, `t2`, ...), never from a title or metric name. A test refuses `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write` and `eval` in the script. |
| SA-2 | F-2 | D-16 | One escape function (`html.escape` with quotes); attributes always double-quoted; no value inside a script, a style, a comment, a tag name, an attribute name or a URL attribute; `<meta charset="utf-8">` first in the head; a fixed `<title>`; the CSS and JS files hold no `</style`, `</script` or `<!--`. |
| SA-3 | F-3 | D-19 | The policy string is exactly `default-src 'none'; script-src 'sha256-…'; style-src 'sha256-…'; base-uri 'none'; form-action 'none'`. Hashes are taken over the text exactly as placed, with line ends normalised. Head order: character set, policy, style, script. System fonts and inline SVG only. |
| SA-4 | F-4, design point 1 | D-23, the status list | Order per tile: the entry's own checks, then `check_request`, and only then `value_problem` (it raises on an unknown slice otherwise). A sixth status, `failed` ("The query failed"), covers a timeout or database error, told apart from a refusal by the error's cause; its message is cut to 300 characters. Any other exception in one tile is caught and shown as `failed`, so the rest still build (N-4). |
| SA-5 | F-4 | D-12, D-22 | `dashboard.toml`: at most 256 KB; a file that is not UTF-8 exits 2; `from` and `to` must be quoted date strings (TOML's own date types are that entry's error); a title holds printable characters only; values echoed in messages pass through `metric_data.show`. |
| SA-6 | F-5 | D-10 | The output path is built from the `date` object only. A `dashboards/` that is a link is refused, as `harness/lake.py` refuses unsafe folders. The temporary file is made in the same folder and moved with `os.replace`. |
| SA-7 | F-6 | R-010, D-24 | The header's command is rebuilt from the parsed as-of date and the version's name; it never shows `--config` or anything from the command line as typed. A test checks the page holds no project-root or home path. |
| SA-8 | F-7 | D-4 | Switched-off tiles stay in the file, as decided. The Configure panel and the README say so in one line. Accepted for the static page; the user expects a later portal to handle this. (Orchestrator's reading of the user's answer: keep them, with the note.) |
| SA-9 | F-8 | D-14 | `QueryResult.params` holds a copy. A test pins the fields the agent's tool output names, so the new field cannot reach the model or a trace. |
| SA-10 | design point 4 | Testing approach | The "nothing from outside" test checks parsed attributes and CSS, not the substring `http`. |

The test plan adopts the review's cases TC-SEC-01 to TC-SEC-10.

## Amendments approved with the plan (2026-12-18)

The user's answers when the plan was put to them. Where one differs from an earlier decision or amendment, it holds.

| # | Changes | Before | After | The user |
|---|---|---|---|---|
| PA-1 | D-22, D-23, SA-4, SA-5, the status list; spec R-008 | An entry with a problem became a tile reading "Tile could not be built". | **An invalid entry is ignored and reported.** Any entry rejected before a query runs (an unknown key, a wrong type, a missing or unknown metric, an unknown slice or value, a bad period, a bad title, a second untitled entry for one metric) is left off the page. The command prints one line per ignored entry: its position in the file and the reason. The page says "N entries in dashboard.toml were ignored" in the Configure panel. Ignored entries are not tiles and not problems. The status `bad_entry` is removed. The whole-file problems of D-22 still exit 2. | "Ignore such entries while reading dashboard.toml. Only well formed entries must be considered." then "All invalid entries, reported (Recommended)" |
| PA-2 | The status list, `resolve_period` | With no complete month or quarter before the as-of date, the tile had no valid period. | A new status `not_yet`: the tile shows no number and the note "No complete month yet" (or quarter). It is not ranked and not a problem. | "'No complete month yet' (Recommended)" |
| PA-3 | D-2 | `load_settings` serves the dashboard. | `load_config` uses it too, so a missing or malformed `harness.toml` is a one-line error with exit 2 for `ask` and `eval` as well, where it was a traceback. | "Yes, one line everywhere (Recommended)" |
| PA-4 | R-008's printed count | Not defined. | "N tiles have a problem" counts `refused`, `no_rows` and `failed`. It does not count `incomplete` or `not_yet`. | "Everything but incomplete (Recommended)" |
| PA-5 | D-5, the badge | Not defined for a change of zero. | A change of exactly zero shows a neutral badge reading "no change", with no arrow and no better or worse. | "'no change', no arrow (Recommended)" |
| PA-6 | D-3 | Not defined when the previous days hold no data. | A to-date tile whose previous period has no data shows its value and "no comparison". If either of its two queries fails, the tile is `failed`. | "Its value and 'no comparison' (Recommended)" |
| PA-7 | SA-4 | The failed tile's message was cut to 300 characters. | The tile shows "The query failed" and the kind of error only. The full message goes to the terminal, where the error is caught. | "Kind on the tile, detail in terminal (Recommended)" |
| PA-8 | D-23's wording | "No data yet" in the prototype. | The note's heading is "No data for this period", followed by the metric layer's sentence. | "'No data for this period' (Recommended)" |

| PA-9 | The data model | `Dashboard` holds `as_of`, `last_arrival`, `curated_name`, `results`. | It also holds `ignored`: the position and reason of each ignored entry, because some entries are only found invalid when their request is checked at build time. The lines are printed to the error stream, so the first line of normal output stays the page's path. | Follows from PA-1; recorded by the orchestrator and reported to the user. |

The statuses are now: `ok`, `incomplete`, `no_rows`, `refused`, `failed`, `not_yet`.

Known and accepted: `harness/lake.py:76` names `python -m harness init-lake` in its message whichever version ran; `lake.py` is not among the files this feature may change.

## Deviations approved in the build phase (2026-12-18, T-001)

Arbiter verdicts in `progress.yaml` (`autonomy_log`); the user's answers quoted.

| # | Changes | Before | After | The user |
|---|---|---|---|---|
| BA-1 | D-2, PA-3 | `load_config` calls `load_settings`. | Both use the same private helpers (`_read`, `_settings`) in `harness/config.py`. PA-3's behaviour is unchanged and tested (TC-013); existing error messages keep their wording and order. | "Accept (Recommended)" |
| BA-2 | The Backend table | `render_page(dashboard, metrics) -> str`. | `render_page(dashboard, metrics, version) -> str`: the version's name, for the header's command (DA-1, SA-7). | "Accept both (Recommended)" |
| BA-3 | D-10 | The page file's mode was not stated. | The page is written with mode 0600 (readable by its owner only). | "Accept both (Recommended)" |
| BA-4 | D-13 | Six existing files may change. | Also `tests/test_pydantic_cli.py`, only the expected list of commands in the usage line, now and when a later approved feature adds a command. | "Yes, and for later commands too (Recommended)" |

Also from T-001, ruled inside by the arbiter: a new exception `dashboard_page.PageError` for an unsafe `dashboards` folder (exit 1); counts shown with thousands separators; `lake` or `limits` written as a non-table in `harness.toml` is a one-line error.

Interim state after T-001: a tile whose query is refused or fails stops the build with one line and exit 1. T-002 makes it that tile's own state (I-7, I-12).

### T-002 (2026-12-18)

| # | Changes | After | The user |
|---|---|---|---|
| BA-5 | T-001's tests TC-006, TC-007, TC-012 | They no longer pin the `metrics.toml` order of tiles, which ranking (R-006) replaces. The ranked order and the configured order of unranked tiles are pinned by TC-027 and TC-028. | "Accept (Recommended)" |
| BA-6 | Ranking (plan wording) | A tile is ranked when it is `ok` and has a percent change. A previous value of zero gives no percent: the tile is unranked and reads "no comparison · <previous period> was zero". | "Yes, correct the wording (Recommended)" |
| BA-7 | "No comparison" reasons | "no data for <previous period>", "the dates are not one whole month or quarter", "<previous period> was zero". | "Keep them (Recommended)" |

Ruled inside by the arbiter: `not_yet` is decided in `dashboard.py` from the data's first day (`harness.lake.START`), so `resolve_period` stays pure date arithmetic; a failed tile's detail line on the error stream starts with `dashboard:`; `TileResult.period` is `None` when resolving the period itself fails.

Heads-up for T-004 and T-005: `harness/dashboard_page.py` is at 193 of 300 lines. If a task projects it past 300, the build stops and asks before any module is added.

### T-003 (2026-12-18)

| # | Changes | After | The user |
|---|---|---|---|
| BA-8 | PA-4, the printed count | "N tiles have a problem" counts only tiles that are shown. A switched-off tile with a problem is not counted. Fixed by the orchestrator, test first, after the build. | "Count only tiles that are shown (Recommended)" |

Ruled inside by the arbiter: `load_tiles` returns an entry that is not well formed as a `Tile` holding only its position and problem, and `build_dashboard` turns those, and entries the metric layer's checks refuse, into `Dashboard.ignored`; `Tile.position`, `automatic_tile`, `changes_automatic_tile` and `IgnoredEntry` are new names in the approved modules; an unknown metric is found at build time, so its line carries the metric layer's sentence; a named period is checked with the as-of day as stand-in dates; the terminal line is `<version>: dashboard.toml entry N ignored: <reason>`, printed by `__main__.py`.

For T-005: the script renumbers the visible ranks when a switch is flipped, and the "N entries were ignored" line moves from under the header into the Configure panel.

### T-004 (2026-12-18)

| # | Changes | After | The user |
|---|---|---|---|
| BA-9 | D-1, "four modules" | Six dashboard modules. The Query pop-up markup moves, unchanged in behaviour, from `dashboard_page.py` to a new `harness/dashboard_dialogs.py`; the Configure panel and paste lines go in a new `harness/dashboard_panel.py`. `dashboard_page.py` keeps the document, header and cards. Both new modules follow the dashboard modules' import rule and are added to the tests' module list. Done at the start of T-005. | "Two small modules by concept (Recommended)" |
| BA-10 | D-12, the pop-up's rows | Decimal values in the rows are shown rounded to at most 2 places, with a line saying values are rounded for display. The tile's number and Copy query are unaffected. Done in T-005. | "Rounded for reading (Recommended)" |

Ruled inside by the arbiter: parameters shown as "Parameters: " plus a JSON list; a to-date tile's two queries shown in one block; the request shown as JSON with `metric`, `where`, `period`, `from`, `to`; Escape left to the dialog's own behaviour, with focus returned by a `close` listener; T-001's TC-012 now expects exactly one script. Checked by the orchestrator in a real browser on the real page: Query opens the pop-up, Copy query shows "Copied", Escape closes it and focus returns to the tile's button, and the console is clean under the policy.

### T-005 (2026-12-18)

No verdict outside the contract; nothing needed the user's decision. Recorded for the checkpoint:

| # | Changes | After |
|---|---|---|
| BA-11 | The ranking rule | `dashboard.is_ranked` is public and `dashboard_page.py` uses it, so "would this tile be ranked" has one copy. The builder had repeated the rule in the page module; the arbiter ruled the duplicate edge and the fix inside. Done by the orchestrator; suite green. |
| BA-12 | SA-1's wording, I-11 | The script also places the tooltip with `style.setProperty` for `left` and `top` only (a test pins those two names) and sets `aria-expanded` on the Configure button. Neither builds markup. The content security policy does not govern such calls; seen working in a real browser with a clean console. |
| BA-13 | Architecture map | Six dashboard module rows, following BA-9. |

Ruled inside by the arbiter: the one escape function lives in `dashboard_dialogs.py` and the other page modules import it; paste lines are prepared at build as TOML text in `data-` attributes and joined with `textContent`; the Configure button has no `aria-controls` (its name and `aria-expanded` carry it); switches carry `autocomplete="off"` so a reload restores nothing; the panel lists tiles in configured order; the security test's allow-lists gained 7 tags and 18 attributes for the new markup, none of which can carry script or load anything.

Checked by the orchestrator in a real browser on a page built with a `dashboard.toml`: the info icon's tooltip shows the one-line definition above the card; switching a hidden tile on shows it with its rank; switching a tile off hides it and renumbers the rest; the paste lines follow; the panel's three notes are present; the console is clean.

## Amendments from the code review (2026-12-18)

Review: `review-code.md` (approve with follow-ups; 0 Critical, 0 Major, 6 Minor, 10 Nit), by a different model. The user's answers:

| # | Finding | Changes | After | The user |
|---|---|---|---|---|
| RA-1 | CR-1 | PA-5 | A change that would display as 0.0 (points for a rate, percent otherwise) reads "no change", with no arrow and no better or worse, and the tile is not ranked. | "Yes (Recommended)" |
| RA-2 | CR-2 | D-3, the periods table | When a to-date period ends on the last day of its month or quarter, it is compared with the whole previous month or quarter. On every other day it is compared with the same days of the previous period, as before. | "Yes, whole against whole (Recommended)" |
| RA-3 | CR-3 | BA-6, A-2 | A rate whose previous value was zero shows its change in points. The tile stays unranked, because it has no percent change. A metric that is not a rate still reads "no comparison · <previous period> was zero". | "Yes, show points, unranked (Recommended)" |
| RA-4 | CR-4 to CR-16, V-1, V-2 | Fix round scope | All of it: the comparison is labelled in a to-date pop-up and its dates shown in the request (V-1, CR-4); the tooltip never covers its own card (V-2, CR-5); "this tile stands in for its metric's automatic tile" has one copy (CR-6); and the nits CR-8 to CR-16. CR-7 is left: `main` behaves the same way today. | "All of it (Recommended)" |

Fix round built on 2026-12-18 (suite 1594 passed). Arbiter: eight items inside, one edge, no violation. Notes for the checkpoint:

- **Open, not decided by the user:** on a tile that ran two queries, Copy query also copies the two label lines ("The period: ...", "The comparison: ..."), which are not SQL. The user was asked once and did not answer; it is left as built. Options on record: write the labels (and the parameter lines) as `-- ` comments in the copied text, or leave the labels out of the copy.
- The tooltip goes above its card when the whole line fits in the window there, otherwise just under the card's bottom edge. A card taller than the window can leave it out of sight.
- `ask` and `eval` now print `harness.toml: lake must be a table...`, with the file name (CR-14).
- CR-7 left as it is on `main`. S-2 needs a browser and is still open; S-3's wording is unchanged.
