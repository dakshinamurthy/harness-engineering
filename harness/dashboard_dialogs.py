"""The Query and Trend pop-ups of each tile, the one function every value passes through to enter the page, and a
value's format.

Design: .sdlc/dashboard-tile/technical-design.md D-12, D-14, D-17, D-24, SA-2, BA-9, BA-10, RA-4; spec R-009;
ADR 0005. The Trend pop-up: .sdlc/chart-output/technical-design.md D-6, SA-6; plan decision P-2; spec R-003.
Each pop-up is complete HTML at build time: the SQL and parameters are the ones recorded when the query ran,
never rebuilt. `text` lives here because this module is the lowest of the three that write the page
(dashboard_page and dashboard_panel import it), so there is one copy of it (SA-2).
"""

import html
import json
from decimal import Decimal

from harness.dashboard import Dashboard, TileResult
from harness.sql_runner import QueryResult

# D-12: the pop-up shows this many rows of each query, then how many more there were.
ROWS_SHOWN = 20
# BA-10: decimal values in the rows are rounded for reading; the tile's number and the copied query are not.
DECIMAL_PLACES = 2
ROUNDED = f"Values are rounded to {DECIMAL_PLACES} decimal places for display."


def text(value) -> str:
    """The one way a value enters the page (SA-2): safe as element text and inside a double-quoted attribute."""
    return html.escape(str(value), quote=True)


def format_value(value, unit: str) -> str:
    """A metric's value by its unit (R-005): currency with two decimals and no symbol, percent with one, count whole.

    It lives here, beside `text`, so the page and the chart module share one copy (chart-output P-2).
    """
    if unit == "currency":
        return f"{_rounded(value, 2):,.2f}"
    if unit == "percent":
        return f"{_rounded(value, 1):.1f}%"
    return f"{_rounded(value, 0):,.0f}"


def change_words(size: float, rose: bool, unit: str, good_when: str) -> tuple[str, str]:
    """A change badge's words and tone ("good", "bad" or "flat") for a size already rounded to one decimal.

    Shared by a tile's badge and a What moved row's badge, so the two never read differently (monitor P-5).
    """
    if size == 0:
        # PA-5, RA-1: no arrow and no better or worse for a change that would read 0.0.
        return "no change", "flat"
    # A-2: a rate's change is the difference in points, not a percent of a percent.
    words = f"{'▲' if rose else '▼'} {size:.1f}{' points' if unit == 'percent' else '%'}"
    if not good_when:
        return words, "flat"
    better = rose == (good_when == "up")
    return f"{words} · {'better' if better else 'worse'}", "good" if better else "bad"


def _rounded(value, places: int):
    # Review CR-11: a small negative value rounds to "-0.00"; adding zero drops that sign, as the pop-up's rows do.
    return round(value, places) + 0


def dialog(number: int, result: TileResult, dashboard: Dashboard, state_heading: str) -> str:
    """One tile's Query pop-up, complete at build time (D-17): the script only opens, closes and copies it.

    `state_heading` is the heading of the tile's own note ("No data for this period"), or "" when it has none.
    """
    dialog_id = text(f"t{number}-query")
    heading = f"{result.tile.title} · as of {dashboard.as_of.isoformat()}"
    # R-009: with no query there is nothing to copy.
    disabled = "" if result.queries else " disabled"
    return "\n".join([
        f'<dialog id="{dialog_id}" aria-labelledby="{dialog_id}-title">',
        f'<h2 id="{dialog_id}-title">{text(heading)}</h2>',
        *_query_lines(result, dashboard.curated_name, state_heading),
        "<h3>Request</h3>",
        f'<pre class="request">{text(_request_words(result))}</pre>',
        '<p class="status" role="status"></p>',
        f'<p class="actions"><button class="copy" type="button"{disabled}>Copy query</button> '
        '<button class="close" type="button">Close</button></p>',
        "</dialog>",
    ])


def trend_dialog(number: int, result: TileResult, dashboard: Dashboard, body: list[str]) -> str:
    """A drawn trend's pop-up (chart-output R-003), complete at build time as the Query pop-up is.

    `body` is the full chart and the table of points, already escaped: dashboard_page gets it from
    dashboard_charts, which imports this module, so this module cannot ask for it itself (P-2).
    """
    dialog_id = text(f"t{number}-trend")
    heading = f"{result.tile.title} by month · as of {dashboard.as_of.isoformat()}"
    # A trend built by the dashboard always carries its query; one handed in without it has nothing to copy.
    queries = () if result.trend.query is None else (result.trend.query,)
    disabled = "" if queries else " disabled"
    # Review CR-3: the request is the one the trend recorded when it ran, so the range rule lives in
    # dashboard_trends only. Like the query, a trend handed in without one has none to show.
    request = "" if result.trend.request is None else _as_json(result.trend.request, indent=2)
    # SA-6: exactly one `queries` element and one `status` line, because the script's copy and open code
    # use the first of each in a dialog.
    return "\n".join([
        f'<dialog id="{dialog_id}" aria-labelledby="{dialog_id}-title">',
        f'<h2 id="{dialog_id}-title">{text(heading)}</h2>',
        *body,
        # D-6: the trend's own query, in the Query pop-up's form. Its rows are the points in the table above.
        *_query_block([[] for _ in queries], queries, dashboard.curated_name),
        "<h3>Request</h3>",
        f'<pre class="request">{text(request)}</pre>',
        '<p class="status" role="status"></p>',
        f'<p class="actions"><button class="copy" type="button"{disabled}>Copy query</button> '
        '<button class="close" type="button">Close</button></p>',
        "</dialog>",
    ])


def _query_lines(result: TileResult, curated_name: str, state_heading: str) -> list[str]:
    """What ran for the tile (R-009): the SQL and parameters as recorded when it ran, never rebuilt (D-14)."""
    if not result.queries:
        reason = ": ".join(part for part in (state_heading, result.message) if part)
        return [f'<p class="none">No query ran for this tile. {text(reason)}</p>']
    labels = _query_labels(result)
    lines = _query_block(labels, result.queries, curated_name)
    for label, query in zip(labels, result.queries):
        lines += [*label, *_rows_table(query)]
    return [*lines, f'<p class="rounded">{text(ROUNDED)}</p>']


def _query_block(labels: list[list[str]], queries: tuple[QueryResult, ...], curated_name: str) -> list[str]:
    """The SQL and parameters of each query and the source file's name: the part both pop-ups share (D-6)."""
    # The query texts sit together in one element, so the script can copy them as one piece.
    lines = ["<h3>Query</h3>", '<div class="queries">']
    for label, query in zip(labels, queries):
        lines += [*label, f'<pre class="sql">{text(query.sql)}</pre>',
                  f'<pre class="params">Parameters: {text(_as_json(query.params))}</pre>']
    # D-24: the curated file's name only; its folder never reaches the page.
    return [*lines, "</div>", f'<p>Source: <span class="source">{text(curated_name)}</span></p>']


def _query_labels(result: TileResult) -> list[list[str]]:
    """For each query that ran, the line saying which days it is for; no line for a tile's only query.

    RA-4 (verify V-1, review CR-4): a to-date tile runs two queries, and nothing else in the pop-up
    says in words which one is the comparison. The same line stands over each query and over its rows.
    """
    if len(result.queries) < 2:
        return [[] for _ in result.queries]
    period = result.period
    return [[f'<p class="which">{text(words)}</p>']
            for words in (f"The period: {period.label}", f"The comparison: {period.previous_label}")]


def _rows_table(query: QueryResult) -> list[str]:
    """The first rows of one query's result and how many more there were (D-12)."""
    heads = "".join(f"<th>{text(column)}</th>" for column in query.columns)
    lines = ["<table>", f"<thead><tr>{heads}</tr></thead>", "<tbody>"]
    for row in query.rows[:ROWS_SHOWN]:
        lines.append("<tr>" + "".join(f"<td>{text(_for_reading(cell))}</td>" for cell in row) + "</tr>")
    lines += ["</tbody>", "</table>"]
    if len(query.rows) > ROWS_SHOWN:
        lines.append(f'<p class="more">{text(len(query.rows) - ROWS_SHOWN)} more</p>')
    return lines


def _for_reading(cell):
    """A row value as the pop-up shows it (BA-10): a decimal value is cut to 2 places, anything else is as it is."""
    if type(cell) is float:
        # Adding zero turns a rounded "-0.0" into "0.0".
        return round(cell, DECIMAL_PLACES) + 0.0
    if type(cell) is Decimal and cell.as_tuple().exponent < -DECIMAL_PLACES:
        return cell.quantize(Decimal(1).scaleb(-DECIMAL_PLACES))
    return cell


def _request_words(result: TileResult) -> str:
    """The tile's metric request, with the dates its period resolved to (R-009)."""
    request = {"metric": result.tile.metric, "where": result.tile.where}
    if result.period is not None:
        period = result.period
        request |= {"period": period.kind, "from": period.start.isoformat(), "to": period.end.isoformat()}
        if len(result.queries) > 1:
            # RA-4 (review CR-4): the days the second query asked for, so the request names both sets of dates.
            request["comparison"] = {"from": period.previous_start.isoformat(),
                                     "to": period.previous_end.isoformat()}
    return _as_json(request, indent=2)


def _as_json(value, indent: int | None = None) -> str:
    # A date parameter reads as its ISO text; the result still passes through `_text` where it is placed.
    return json.dumps(value, indent=indent, ensure_ascii=False, default=str)
