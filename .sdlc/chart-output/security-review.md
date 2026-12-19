# Security review: chart-output

> Reviewed 2026-12-19, before any code. Inputs: `feature-spec.md` (§11 SC-001, SC-002), `technical-design.md` (D-1 to D-14), `prototype/v2/index.html`, the dashboard-tile review and its amendments SA-1 to SA-10, ADR 0005, and the code the design extends. `exposure: personal`. Read-only: no test was run and no page was opened in a browser. The reviewer could not reach the user; see "For the user to decide".

## TL;DR

- Verdict **Approve with conditions**. Nothing Critical or High. The design keeps the tile's three layers: escape at build time, no data in the script, a hash policy.
- The finding that matters, **F-1 (Medium)**: the tests that enforce SA-1 read `dashboard_page.js` by name. A second script file is outside them, and the prototype it comes from uses `innerHTML`, `setAttribute` and `style`.
- Findings: 1 Medium (F-1), 4 Low (F-2 to F-5), 3 Info (F-6 to F-8).
- Checked and passed: `every: "month"` gives a tile's `where` and metric no new path into SQL (point 3); the refusal sentences hold no path (point 4).

```mermaid
flowchart LR
  T["tile: metric, where (already checked)"] -->|"F-3: only through run_metric"| M["metric_query.run_metric"]
  M -->|"rows, warning, error (F-4, F-5)"| TR["dashboard_trends"]
  TR -->|"checked numbers only (F-4)"| CH["dashboard_charts: SVG (F-2)"]
  CH --> P["page: one hashed script block (F-1)"]
  TR -->|"one printable line (F-5)"| E["stderr"]
```

## Verdict: Approve with conditions

The conditions are F-1 to F-5 taken into the design as amendments before the plan phase.

## Findings

| # | Severity | Decision | Evidence | Change to the design |
|---|---|---|---|---|
| F-1 | Medium (CWE-79, CWE-693) | D-10, D-11 | `tests/test_dashboard_security.py:31`, `:92`, `:97`, `:209` and `tests/test_dashboard_configure.py:26`, `:356` read `dashboard_page.js` only; `:92` will fail on a joined block, the others will pass without looking at the new file. `prototype/v2/index.html:255-261` (`innerHTML`), `:278-280` (`setAttribute` on the crosshair), `:284` (`style.left`). D-4 names a crosshair but D-10 does not say how it moves. | (a) The banned-names test, the block-ender test and the `setProperty` test run over each script file and over the script block parsed from a built page. (b) `dashboard_charts.js` uses no `setAttribute`, no `style`, no `querySelector`; it reads a label with `getAttribute`, writes with `textContent`, shows with `classList`. The crosshair is drawn by the build as part of each point's marker. (c) The files are joined with `"\n"`, and the hash is taken over the joined text as placed. (d) A test fails if one top-level name is declared in both files: a duplicate `const` is a syntax error that stops the whole block. |
| F-2 | Low (CWE-79, CWE-116) | D-1, D-10; SC-001 | `text` (`harness/dashboard_dialogs.py:24-26`) is right for element text (`<text>`, `<td>`, `<p>`, `<pre>`) and double-quoted attributes (`aria-label`, `data-*`). It is not a check for `d`, `points`, `transform`, `class`, `id`, `href` or `style`. The tag and attribute allow-list (`tests/test_dashboard_security.py:35-44`) has no chart names yet. `:197` asserts one `<title>` in the page. The policy blocks a `style=""` attribute; presentation attributes (`stroke`, `fill`) are not governed by it. | (a) Words go only into element text, `aria-label` and one `data-` attribute per marker. Geometry attributes, `class` and `id` hold only numbers the build formats and fixed words. (b) No SVG `<title>`; the chart's name is `aria-label`. (c) The allow-list gains a closed set (for example `line`, `text`, `g`, `tabindex`, `x`, `y`, `x1`, `x2`, `y1`, `y2`, `data-label`), and a test bans `foreignobject`, `a`, `use`, `image`, `animate`, `set`, `href`, `xlink:href`, `style` anywhere (the parser lower-cases names). (d) The hostile fixture runs through a title, a warning and a refusal on a `drawn` and a `failed` trend. (e) Markers are hidden by a class or the `hidden` attribute written by the build (`dashboard_page.css:52` matches SVG too); the script never sets `.hidden` on an SVG element, where it does nothing. |
| F-3 | Low (CWE-20, CWE-89 kept closed) | D-7, D-14 | The checks live only in `run_metric` (`harness/metric_query.py:44-52`). `build_sql` trusts them: `every` and slice names go into SQL text (`:94-95`, `:152`). A `run` that called `build_sql` and `run_query` would skip them. With `run_metric`: the `where` allow-list does not depend on `every` (`:205-208`), values are bound (`:150-153`), `every` is checked (`:228`), and the range meets the month rule (`:239-244`) because the first day of data is a month's first day (`harness/warehouse.py:30`). | `dashboard_trends.py` imports no `build_sql`, `run_query` or `duckdb`. `dashboard.py` passes one function that calls `run_metric` with the build's own connection, metrics, as-of date and limits; `tile_trend` is given that same as-of date. A test spies on `run_metric`: the request's keys are `metric`, `from`, `to`, `every` and `where` only. Both new modules join the no-SQL test (`tests/test_dashboard_readme.py:15`). |
| F-4 | Low (CWE-754, CWE-755) | D-5, D-8, D-12; N-1 | `render_page` has no catch around a tile (`harness/dashboard_page.py:43-46`). An error in `dashboard_charts` (a value that is not a finite number, a row outside the range) would lose the whole page. A row cap below 12 gives `truncated` (`harness/sql_runner.py:90`) and the missing months would read "No rows". | The whole body of `tile_trend` is inside its catch. Before returning `drawn` it checks: each value is `None` or a finite `int`, `float` or `Decimal` (not `bool`); each period is a month of the range; `truncated` is false. Anything else is `failed`. The chart module then takes checked numbers only. |
| F-5 | Low (CWE-209, CWE-150) | D-12 | The one cleaned line is written inside private `dashboard._failed` (`harness/dashboard.py:255-263`), which `dashboard_trends` cannot import (D-14). A second copy can drop the `isprintable` filter or `metric_data.show`. Refusal sentences come from `metric_query.py:169-244` and `metric_data.py:37`, `:57`: names, data values and dates, no path. | One shared function prints the failure line; `_failed` and `tile_trend` both call it. A refusal is `QueryRejected` with no cause, cut to 300 characters; anything else shows the cause's type name. Test: a `run` raising `QueryRejected(...) from duckdb.IOException("/abs/path \x1b[2J")` and one raising `OSError("/abs/path")`; the page holds no path and the stderr line is printable. |
| F-6 | Info (CWE-200) | D-6, D-13 | The trend's SQL and parameters are the same kind of text the Query pop-up shows (tile SC-002, accepted). `copyQuery` uses the dialog's first `.queries` and first `.status` (`harness/dashboard_page.js:29-39`, `:71-84`). | The Trend pop-up has one `div.queries` and one `p.status`; the reading line uses another class. Hidden tiles' trends are covered by SA-8's line. |
| F-7 | Info (CWE-400) | D-2 | Worst case 50 more queries at 10 s (`harness.toml:15`, `harness/dashboard_tiles.py:29`), about 8 minutes, with no output. Helper queries run outside the timer (`harness/metric_data.py:69`, `:80`). Only the user who ran it waits. | None. |
| F-8 | Info (OWASP A06) | D-1; SC-002 | No package; standard library only. | None. |

## Spec callout resolution

| Callout | Resolution | Finding | Reason |
|---|:-:|:-:|---|
| SC-001 markup injection in SVG, its name and the table | Resolved, with conditions | F-1, F-2 | One escape function is enough for the contexts F-2 allows; the script rule needs its tests widened |
| SC-002 chart library | Resolved | F-8 | D-1: no library |

## AI / LLM risk assessment

No AI surface: the command calls no model and builds no prompt. LLM01 to LLM10 are N/A.

## Hand-off notes

- **Test plan**: TC-SEC cases for F-1 (a) and (d), F-2 (c) and (d), F-3's spy, F-4's bad values and truncation, F-5's two stubs.
- **Verify**: browser console shows no policy violation with charts drawn; a marker's label holding `<b>` reads as text.

## For the user to decide

1. **F-1**: the crosshair is drawn once per point by the build (recommended), or the script moves one line? Moving it needs a named exception to SA-1, as BA-12 was.
2. **F-7**: accept up to about 8 more minutes of silent build in the worst case? Recommended: yes.
3. The design's header still reads "draft, awaiting the user's approval"; confirm it is the approved text.

## Verdict rationale

Not Block or Request Changes: no High, and F-1 changes tests and one script rule, not a user flow. The approval holds only if F-1 to F-5 become amendments to the design and their tests enter the test plan.
