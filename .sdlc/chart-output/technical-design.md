# Chart output: technical design

> Status: approved by the user on 2026-12-18 ("Approve"). Written 2026-12-18 from the approved spec (`feature-spec.md`, 2026-12-17) and the signed-off prototype v2.
> Baseline: `dashboard-tile` as merged into `main` (`34524a2`). Its design (`.sdlc/dashboard-tile/technical-design.md`) and ADR 0005 still bind this feature; their decision numbers are cited as "tile D-n", "tile SA-n".

## TL;DR

- Each tile that has a number gets one more metric request: its metric by month, over up to 12 complete months. A new module, `harness/dashboard_trends.py`, turns the answer into a `Trend` (points, or the reason there is no line).
- A new module, `harness/dashboard_charts.py`, writes the small line and the full chart as SVG at build time. No library. The Trend pop-up is added to `harness/dashboard_dialogs.py` and shows the chart, the table of points and the trend's query.
- The page's script still holds no data and builds no markup. Every point and its label is already in the page; a small new script file only shows one point at a time.
- A trend that fails is its own state on its tile. The number, change, rank and order are computed before any trend and are never touched.
- No change to the metric layer, `metrics.toml`, `dashboard.toml`, the agent or the evals.

## MVP scope

In: R-001 to R-010 of the spec. Deferred, as in the spec: a chart in the agent's answer, other grains, slices, a zero-based scale, a comparison line. Also deferred here: "nice" rounded axis ticks (D-9), a build-time progress line (D-2).

## Decision log

| # | Decision | Chosen | Rejected | Why | Settled by |
|---|---|---|---|---|---|
| D-1 | Drawing (spec O-1) | SVG written by Python at build time | A chart library bundled into the page | No new package; the page's policy and script rules stay as they are (tile D-17, D-19) | user: "Our own SVG" |
| D-2 | Requests (spec O-2) | One extra request per tile for the line. The headline request is untouched. The build prints nothing when slow; each query keeps the usual timeout | One request for number and line | A failed trend cannot change a number (N-1, R-008); to-date tiles need their own request anyway | user: "Its own request" |
| D-3 | A month that has ended but whose data has not fully arrived (spec O-3) | Drawn. The metric layer's warning ("…the period to DATE is incomplete") is shown under the line and in the pop-up | Leaving it off like the open month | The user's choice | user: "Draw it" |
| D-4 | Colours (spec O-4) | Line and latest point both `#1a8062`. Grid `#e3e9e4`, axis text and crosshair `#526158` (the page's muted text) | Grey line with a green point, as in prototype v2 | The colour check found grey and green hard to tell apart; one series needs one colour, and the latest point stands out by being a dot. `#1a8062` passes 3:1 against white | user: "One green for both" |
| D-5 | A month in the range with no rows, or a null value | A gap: the line breaks there, the month keeps its place on the axis and the table row reads "No rows". A line needs at least two months with a value, else the tile shows the "not enough months" note (R-005) | Joining across; drawing zero | A missing value is not zero (tile D-21) | user: "A gap, 'No rows'" |
| D-6 | The trend's query | Shown in the Trend pop-up below the table: the request, the SQL, its parameters, the source file's name and Copy query, in the Query pop-up's form. The Query pop-up is unchanged | In the Query pop-up; not shown | The user's choice; keeps the Query pop-up's tests as they are (R-008) | user: "In the Trend pop-up" |
| D-7 | The range | `to` is the last day of the last complete month as of the date. `from` is the first day of the month 11 months before it, but never before the first day of data (`harness/warehouse.py:30`), because the metric layer refuses an earlier `from` (`harness/metric_query.py:218`). The request is `{metric, where, from, to, every: "month"}`, with no `compare` | Asking for 12 months and handling the refusal | One request that the metric layer accepts | obvious |
| D-8 | Where the trend lives | `TileResult` gains `trend: Trend \| None`. `None` means the tile has no number (R-007). `Trend.status` is `drawn`, `too_short` or `failed` | A second list beside the results | The page reads one result per tile | obvious |
| D-9 | Scale and ticks | The vertical scale runs from the lowest to the highest value with a small margin; equal values give a flat line in the middle. The pop-up's axis prints three values: lowest, middle, highest, formatted by the metric's unit. Months are spaced evenly | Rounded "nice" ticks | The three printed values are the data's own, so nothing is invented; less code | obvious |
| D-10 | Reading a point (R-004) under tile SA-1 | Every point's marker and its label ("Feb 2026: 806,774.50") are in the page. The script adds a class to one marker and copies that label's text into a line under the chart with `textContent`. It works out the nearest point from the markers' positions on screen | Building labels in the script from numbers | Keeps data out of the script and the script from building markup | obvious |
| D-11 | Script file | A new `harness/dashboard_charts.js`; the build joins it to `dashboard_page.js` in the page's one script block, hashed as one | Adding to `dashboard_page.js` | That file is 223 lines; the limit is 300 | obvious |
| D-12 | Failure wording and count | A refusal by the metric layer shows its sentence; any other error shows its kind only, with the detail on the error stream (as tile PA-7, security F-6). The command prints "1 trend could not be drawn" or "N trends could not be drawn" after the tile-problem line, counting shown tiles only (as tile BA-8), and exits 0 | Showing error detail on the page | One convention with the tiles | follows tile design |
| D-13 | Switched-off tiles | Their trends are built and written into the page hidden, like their numbers (tile D-4) | Skipping them | A switch shows the tile at once | follows tile D-4 |
| D-14 | No import cycle | `tile_trend(run, tile, as_of)` takes `run`, a function from a metric request to its `QueryResult`. `harness/dashboard.py` passes its own call of `run_metric`. `dashboard_trends.py` imports nothing from `dashboard.py` | Moving `BuildContext` | `dashboard.py` must import the `Trend` type; the reverse import would be a cycle. It also keeps the function to three parameters | obvious |

### Open questions

| # | Question | Owner | Blocks |
|---|---|---|---|
| OQ-1 | Spec O-5: keyboard use of the line on a real key press. | Verify phase, in the Browser pane | Nothing in build |

## How it works

For each tile that ended with a number, the build asks the metric layer for that metric by month and keeps the answer as a `Trend`. The page module then draws it twice from the same points: small in the card, full in the Trend pop-up.

```mermaid
sequenceDiagram
    participant B as dashboard.build_dashboard
    participant T as dashboard_trends.tile_trend
    participant M as metric_query.run_metric
    participant P as dashboard_page / charts / dialogs
    B->>B: tile results and ranks (unchanged)
    loop each result with a value
        B->>T: run, tile, as_of
        T->>M: {metric, where, from, to, every: "month"}
        M-->>T: rows (period, value) and warnings, or QueryRejected
        T-->>B: Trend(drawn | too_short | failed)
    end
    B->>P: Dashboard
    P->>P: small line in the card, Trend pop-up with chart, table, query
```

*Caption: the trend is asked for after the tiles are ranked, so it cannot change them.*

## Changes by layer

### Data model (in memory only; nothing is stored)

`harness/dashboard_trends.py` (new):

| Name | Fields | Notes |
|---|---|---|
| `TrendPoint` | `month: date` (first day), `value: object` (`None` for a gap) | One per month of the range, in order |
| `Trend` | `status: str`; `points: tuple[TrendPoint, ...] = ()`; `open_month: date \| None = None`; `message: str = ""`; `query: QueryResult \| None = None` | `open_month` is set when the as-of date is not a month's last day. `message` is the incomplete warning for `drawn`, the reason for `failed` |
| Constants | `DRAWN`, `TOO_SHORT`, `FAILED`; `MAX_MONTHS = 12`; `MIN_POINTS = 2` | |

`tile_trend(run, tile, as_of) -> Trend`:

1. Work out the range (D-7). With fewer than two complete months since the first day of data, return `too_short` without a query.
2. Call `run(request)`. A `QueryRejected` without a cause is a refusal: `failed` with its sentence, cut to 300 characters. Any other error: `failed` with the error's kind, and one printable line on the error stream.
3. Lay the rows over the months of the range; a month with no row or a null value is a gap. Fewer than two values: `too_short`; it has no pop-up, so no query is kept.
4. Otherwise `drawn`, with the result's first warning as `message`.

`harness/dashboard.py`: `TileResult.trend`; `build_dashboard` adds a trend to each ranked result whose `value` is not `None`; `trend_failure_count(results)`.

`harness/dashboard_periods.py`: `last_complete_start` becomes public; a short month label ("Jan 2026") is added beside the long one.

### Command contract

`python -m pydantic_agent dashboard [--as-of DATE]` is unchanged except for one more line on standard output when a shown tile's trend failed (D-12). Exit codes are unchanged.

### Page

| Part | Module | What it writes |
|---|---|---|
| Card | `dashboard_page.py` calls `dashboard_charts.small_line` | `drawn`: an `<svg role="img" tabindex="0" aria-label="Net revenue by month, 3 points, latest 806,774.50">`, the reading line, the caption, the warning if any, and a `Trend` button (`aria-controls="tN-trend"`). `too_short`: "Not enough complete months for a trend". `failed`: "Trend could not be drawn" and the reason. No trend: nothing |
| Chart SVG | `harness/dashboard_charts.py` (new) | `chart(points, unit, size)` for both sizes. Coordinates are numbers formatted by the module; every word passes through `dashboard_dialogs.text`. One path per unbroken run of months; a lone month is a dot. A hidden marker per point carrying its label. The full size adds three grid lines with values and the month labels |
| Trend pop-up | `dashboard_dialogs.py`, `trend_dialog` | `<dialog id="tN-trend">` titled "<tile> by month · as of DATE": the full chart, the reading line, "The scale fits the data and does not start at zero.", the table (Month, Value; "No rows" for a gap), then the query block and Copy query (D-6), Close. The existing query-block lines are reused for one query |
| Styles | `dashboard_page.css` | Chart classes and one colour variable (D-4). No `style=""` attribute |
| Script | `dashboard_page.js`, `dashboard_charts.js` (new) | The click handler opens a `trend` button's pop-up with the existing `openDialog`; Close, Escape, outside click, focus return and Copy query already work for any dialog. The new file handles pointer move, focus, left and right arrows and leaving (D-10) |

States of the line area: drawn, drawn with a warning, too short, failed, none. There is no loading state: the page is complete when written.

### Existing files that change

`harness/dashboard.py`, `dashboard_periods.py`, `dashboard_page.py`, `dashboard_dialogs.py`, `dashboard_page.css`, `dashboard_page.js`, `harness/__main__.py` (the one printed line), `README.md`, `docs/architecture.md`, and the tests' list of dashboard modules. No existing test's expected value changes (R-008).

## Architecture changes

`docs/architecture.md` gains two rows and one edit:

- `harness/dashboard_trends.py`: a tile's metric by complete month, as points or the reason there is no line; depends on dashboard_tiles, dashboard_periods, sql_runner, warehouse.
- `harness/dashboard_charts.py` (with `dashboard_charts.js`): the small line and the full chart as SVG; depends on dashboard_trends, dashboard_periods, dashboard_dialogs.
- `dashboard_dialogs.py`: "the Query and Trend pop-ups".

ADR written on approval: **0006, "Charts are SVG written at build time, with no chart library"** (D-1, D-10). No ADR is superseded; ADR 0004 and 0005 are followed.

## Security, reliability, performance

- **SC-001 (markup injection):** the SVG holds numbers the build formats itself and words that pass through the one escape function. No `<script>`, `foreignObject`, link or `style` attribute inside the SVG. Ids come from the tile's position. The hostile-title test is extended to the chart's name and the Trend pop-up.
- **SC-002 (packages):** none added (D-1).
- **Script:** the new file is held to tile SA-1's rule and its test (no `innerHTML`, `eval` and the like); it sets classes and text only.
- **Policy:** the same policy string; the script hash covers both files joined.
- **Reliability:** a trend's error is caught in `tile_trend` and never reaches the tile (N-1). The page is still written through a temporary file.
- **Limits:** at most 12 months, so at most 12 rows per trend; one more query per tile, at most 50 tiles; the usual timeout and row cap apply.

## Testing approach

All offline, no model, key or network.

- **Trends (new test file):** the range, table-driven (2026-02-10, 2026-04-16, 2026-04-30, 2026-05-14, 14 months of data); gaps; too short; a refusal; a failing `run`; R-009 against the metric layer's own answer for both sample dates; the latest point of a last-complete-month tile equals its headline value.
- **Page (new test file):** the card's parts for each state, the caption wording, the chart's name, the table rows against the points, the pop-up's query block, no Trend button without a line, the hostile title, the policy hashes.
- **Command:** the printed count, exit 0, a failed trend leaves every tile's value and rank as they were (R-006, R-008).
- **Existing dashboard tests:** run unchanged.
- **Verify:** real clicks and key presses on the built pages (OQ-1), 375 px width.

## Rollout

No flag. The next `dashboard` build writes pages with lines. Old pages are unchanged until rebuilt.

## Source control

| Field | Value |
|:------|:------|
| **Feature Branch** | `feature/chart-output` |
| **Base Branch** | `main` |
| **Created At (`build` pre-flight)** | `pending — set by orchestrator` |

### Repositories touched

| # | Repository root | Reason in scope | Pre-implement action |
|---|---|---|---|
| 1 | `/Users/dakshinamurthybm/harness-engineering/data-agent-harness` | Dashboard modules, page files, tests, README | `pending` |

### Stacks in scope

| Stack name | Role | Language / framework | Why in scope |
|---|---|---|---|
| `backend` | backend | python / none | New and changed modules under `harness/`, tests under `tests/` |

## Grill record (2026-12-18)

| Question | The user's answer |
|---|---|
| O-1: how the charts are drawn | "Our own SVG (Recommended)" |
| O-2: a request of its own for the line | "Its own request (Recommended)" |
| O-3: a month that has ended but whose data has not fully arrived | "Draw it" (the recommendation was to leave it off) |
| O-4: colours | "One green for both (Recommended)" |
| A month with no rows | "A gap, "No rows" (Recommended)" |
| Showing the trend's query | "In the Trend pop-up (Recommended)" |

## Amendments from the security review (2026-12-19)

Verdict: approve with conditions (`security-review.md`: 0 Critical, 0 High, 1 Medium, 4 Low, 3 Info). The conditions tighten the design; none changes what the user sees. Recorded by the orchestrator; the user has not been asked to rule on any of them.

| # | Finding | Amends | The design now says |
|---|---|---|---|
| SA-1 | F-1 (Medium) | D-10, D-11 | The script tests (banned names, block enders, `setProperty`) run over each script file and over the script block of a built page. `dashboard_charts.js` uses no `setAttribute`, `style` or `querySelector`. The build draws the crosshair as part of each point's marker; the script moves nothing. The two files are joined with one line break and hashed as placed. A test checks that no top-level name is declared in both files. |
| SA-2 | F-2 (Low) | D-1, D-10 | Words go only into element text, `aria-label` and one `data-` attribute per marker. Geometry, `class` and `id` hold numbers the build formats and fixed words. No SVG `<title>`. The page test's allow-list of tags and attributes gains a closed SVG set and refuses `foreignObject`, `a`, `use`, `image`, `animate`, `set`, `href` and `style`. Markers are hidden by a class; the script never sets `.hidden` on an SVG element. The hostile-text test covers a title, a warning and a refusal, on a drawn and a failed trend. |
| SA-3 | F-3 (Low) | D-7, D-14 | `dashboard_trends.py` imports no `build_sql`, `run_query` or `duckdb`. `dashboard.py` passes one function that calls `run_metric` with the build's own connection, metrics, as-of date and limits. A test pins the request's keys to `metric`, `from`, `to`, `every` and `where`. Both new modules join the no-SQL test. |
| SA-4 | F-4 (Low) | D-5, D-8 | The whole body of `tile_trend` is inside its catch. Before `drawn` it checks that each value is `None` or a finite number, each period is a month of the range, and the result was not cut by the row cap; anything else is `failed`. So the chart module only ever receives clean points. |
| SA-5 | F-5 (Low) | D-12 | One shared function prints the cleaned, one-line error to the error stream; the tile's `_failed` and `tile_trend` both call it. A test raises errors that carry a path and a terminal control sequence: no path on the page, a printable line on the error stream. |
| SA-6 | F-6 (Info) | D-6 | The Trend pop-up holds exactly one `.queries` element and one `.status` line, because the existing copy and open code use the first of each; the reading line has its own class. |

Accepted without change: F-7 (in the worst case, 50 tiles at a 10-second timeout each, the build could run about 8 minutes longer with no output; D-2 already says the build prints nothing when slow) and F-8 (no package added).
