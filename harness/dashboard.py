"""Computes the dashboard: one result per tile, every number from the metric layer.

Design: .sdlc/dashboard-tile/technical-design.md D-1, D-3, D-4, D-6, D-8, SA-4, PA-1, PA-2, PA-4 to PA-9,
RA-1, RA-3; ADR 0005; spec N-2, N-4. This module writes no query of its own and opens nothing: the caller
hands it a read-only connection. It returns plain data, so tests assert on numbers and the page module only
formats them.
"""

from dataclasses import dataclass, replace
from datetime import date
from itertools import count

from harness import metric_data, metric_query
from harness.config import Limits
from harness.dashboard_periods import Period, resolve_period
from harness.dashboard_tiles import (LAST_COMPLETE_PERIODS, MESSAGE_LIMIT, Tile, automatic_tile,
                                     changes_automatic_tile, report_failure)
from harness.dashboard_trends import FAILED as TREND_FAILED
from harness.dashboard_trends import Trend, tile_trend
from harness.lake import START
from harness.metric_query import check_request, run_metric
from harness.metrics import Metric
from harness.sql_runner import QueryRejected, QueryResult

OK = "ok"
# The period runs past the last arrival day: the value is shown with the metric layer's warning.
INCOMPLETE = "incomplete"
# D-21: a query that gives no row, or a null value, is its own state; a null is not zero.
NO_ROWS = "no_rows"
# D-23: the metric layer refused the request; its sentence is the tile's note.
REFUSED = "refused"
# SA-4: a timeout, a database error or any other error while building the tile.
FAILED = "failed"
# PA-2: no month or quarter of data has ended yet.
NOT_YET = "not_yet"
# PA-4: the states the command counts as problems.
PROBLEMS = (REFUSED, NO_ROWS, FAILED)


@dataclass(frozen=True)
class TileResult:
    """What one tile shows: its value and change, or the state that explains why it has none."""
    tile: Tile
    # None only when the period itself could not be worked out; the tile is then `failed`.
    period: Period | None
    status: str
    value: object = None
    change: object = None
    percent_change: object = None
    # The note under the value: the warning, the refusal, the kind of error or "No complete month yet".
    message: str = ""
    # The results of the queries that ran for this tile, in the order they ran.
    queries: tuple[QueryResult, ...] = ()
    rank: int | None = None
    # chart-output D-8: the tile's metric by complete month; None exactly when the tile has no number.
    trend: Trend | None = None


@dataclass(frozen=True)
class IgnoredEntry:
    """A dashboard.toml entry that is not well formed: it gets no tile and is reported (PA-1)."""
    # 1 for the first [[tile]] in the file.
    position: int
    reason: str


@dataclass(frozen=True)
class Dashboard:
    as_of: date
    # D-8: the orders' last arrival day, the day the tiles' own notes name.
    last_arrival: date | None
    # D-24: the curated file's name only; its folder never reaches the page.
    curated_name: str
    # In display order; a switched-off tile is computed too and written into the page hidden (D-4).
    results: tuple[TileResult, ...]
    # PA-9: in file order. Some entries are only found invalid here, against the as-of date and the data.
    ignored: tuple[IgnoredEntry, ...] = ()


@dataclass(frozen=True)
class BuildContext:
    """What every tile of one build shares."""
    as_of: date
    limits: Limits
    curated_name: str


def build_dashboard(con, tiles: list[Tile], metrics: dict[str, Metric], context: BuildContext) -> Dashboard:
    """One result per well-formed tile, largest change first, read through `con` (a read-only connection)."""
    results, ignored = [], []
    for tile in tiles:
        try:
            problem = _entry_problem(con, tile, metrics, context.as_of)
        except Exception as error:  # I-12: an error while checking one entry is that tile's own state.
            results.append(_failed(tile, None, error))
            continue
        if problem:
            ignored.append(IgnoredEntry(tile.position, problem))
            if not changes_automatic_tile(tile):
                continue
            # Plan decision P-8: an invalid entry without a title leaves its metric's automatic tile as it was.
            tile = automatic_tile(tile.metric)
        results.append(_tile_result(con, tile, metrics, context))
    # D-15: the day is read by the metric layer's module, for a table name that module holds.
    last_arrival = metric_data.last_arrival(con, metric_data.SOURCE_TABLES["fact_orders"])
    return Dashboard(as_of=context.as_of, last_arrival=last_arrival, curated_name=context.curated_name,
                     results=_with_trends(con, rank_results(results, metrics), metrics, context),
                     ignored=tuple(sorted(ignored, key=lambda entry: entry.position)))


def rank_results(results: list[TileResult], metrics: dict[str, Metric]) -> tuple[TileResult, ...]:
    """Display order (R-006, D-6): ranked tiles by size of percent change, then the rest as configured."""
    # sorted() keeps the configured order of equal sizes.
    ranked = sorted((result for result in results if is_ranked(result, metrics)),
                    key=lambda result: -abs(result.percent_change))
    # Plan decision P-4: a switched-off tile keeps its place in the order, and the numbers count shown tiles only.
    numbers = count(1)
    numbered = [replace(result, rank=next(numbers)) if result.tile.enabled else result for result in ranked]
    return (*numbered, *(result for result in results if not is_ranked(result, metrics)))


def _with_trends(con, results: tuple[TileResult, ...], metrics: dict[str, Metric],
                 context: BuildContext) -> tuple[TileResult, ...]:
    """Each tile that has a number, with its trend. Called on ranked results, so no trend can change a
    value, change, rank or place (chart-output R-008, N-1); a switched-off tile gets its trend too (D-13)."""
    def run(request: dict) -> QueryResult:
        # chart-output plan decision P-1: a trend reaches the metric layer by the module's attribute and a
        # tile's own requests by the imported name, so the existing tests that replace the imported name
        # still see the tiles' requests only. SA-3: the build's own connection, metrics, date and limits.
        return metric_query.run_metric(con, request, metrics, context.as_of, context.limits)

    return tuple(result if result.value is None else replace(result, trend=tile_trend(run, result.tile, context.as_of))
                 for result in results)


def problem_count(results) -> int:
    """How many shown tiles have a problem the command reports (PA-4): not incomplete ones, not `not_yet` ones.

    A switched-off tile is not on the page, so its problem is not counted (BA-8).
    """
    return sum(1 for result in results if result.tile.enabled and result.status in PROBLEMS)


def trend_failure_count(results) -> int:
    """How many shown tiles have a trend that could not be drawn (chart-output D-12); as BA-8, shown tiles only."""
    return sum(1 for result in results
               if result.tile.enabled and result.trend is not None and result.trend.status == TREND_FAILED)


def change_between(value, previous) -> tuple:
    """(change, percent change) by the metric layer's formula (D-3): no percent of zero, nothing without a previous."""
    if previous is None:
        return None, None
    change = value - previous
    # Review S-1: a whole-number 100, so exact decimals from the data divide like floats do.
    return change, (100 * change / previous if previous else None)


def no_comparison_reason(result: TileResult) -> str:
    """Why a tile with a value has no percent change to show (R-005)."""
    period = result.period
    if not period.previous_label:
        # D-9: only a whole month or quarter has a like period before it.
        return "the dates are not one whole month or quarter"
    if result.change is None:
        return f"no data for {period.previous_label}"
    return f"{period.previous_label} was zero"


def change_size(result: TileResult, metric: Metric):
    """The size of the change as the badge shows it, to one decimal; None when there is no change to show.

    A-2: a rate's change is the difference in points, any other metric's is the percent change.
    RA-3: so a rate that was zero before still has a size, and any other metric that was zero has none.
    RA-1: a size of 0 reads "no change" and is not ranked; the badge and the ranking both ask here,
    so they cannot disagree about what "would display as 0.0" means.
    """
    shown = result.change if metric.unit == "percent" else result.percent_change
    return None if shown is None else round(abs(shown), 1)


def is_ranked(result: TileResult, metrics: dict[str, Metric]) -> bool:
    # R-006: only a complete period with a percent change has a size to be ordered by.
    if result.status != OK or result.percent_change is None:
        return False
    # RA-1: a tile that reads "no change" has not moved, so it takes no rank.
    return change_size(result, metrics[result.tile.metric]) != 0


def _entry_problem(con, tile: Tile, metrics: dict[str, Metric], as_of: date) -> str:
    """Why a dashboard.toml entry is not built, or "" (PA-1). A tile no entry touched is not checked."""
    if tile.problem or not tile.position:
        return tile.problem
    # A named period's dates come from the as-of date, not from the entry, so the as-of day stands in
    # for them here and only what the entry itself wrote is judged.
    day = as_of.isoformat()
    request = {"metric": tile.metric, "from": tile.start or day, "to": tile.end or day, "where": tile.where}
    # SA-4: the metric layer's check first; value_problem puts the slice name into its query and is safe
    # only for a `where` that check has passed.
    return check_request(request, metrics, as_of) or metric_data.value_problem(con, tile.where)


def _tile_result(con, tile: Tile, metrics: dict[str, Metric], context: BuildContext) -> TileResult:
    """One tile's result; whatever goes wrong while building it becomes its own state (I-7, I-12, N-4)."""
    period = None
    try:
        period = resolve_period(tile, context.as_of)
        if _nothing_complete_yet(tile, period):
            return TileResult(tile, period, NOT_YET, message=f"No complete {period.every} yet")
        return _answered(tile, period, _run_requests(con, _requests(tile, period), metrics, context))
    except QueryRejected as error:
        if error.__cause__ is not None:
            return _failed(tile, period, error)
        # Security review F-6: a refusal carries no cause; its text is the metric layer's own sentence.
        return TileResult(tile, period, REFUSED, message=str(error)[:MESSAGE_LIMIT])
    except Exception as error:  # I-12: one tile's error, whatever it is, must not stop the others.
        return _failed(tile, period, error)


def _nothing_complete_yet(tile: Tile, period: Period) -> bool:
    # Review CR-9: decided from what the tile asks for, never from the words the page shows for a period.
    # A tile with fixed dates carries the default period name, so its dates are looked at first.
    last_complete = not tile.start and tile.period in LAST_COMPLETE_PERIODS
    # PA-2: the first day of data is the lake's own constant, not written again here.
    return last_complete and period.start < START


def _requests(tile: Tile, period: Period) -> list[dict]:
    """The metric requests for one tile: one for a whole month or quarter, two for a to-date period (D-3)."""
    base = {"metric": tile.metric}
    if tile.where:
        base["where"] = tile.where
    current = {**base, "from": period.start.isoformat(), "to": period.end.isoformat()}
    if period.every:
        return [{**current, "every": period.every, "compare": "previous"}]
    if period.previous_start is None:
        return [current]
    # `every` refuses a part month, so the same days before are asked for on their own.
    return [current, {**base, "from": period.previous_start.isoformat(), "to": period.previous_end.isoformat()}]


def _run_requests(con, requests: list[dict], metrics: dict[str, Metric],
                  context: BuildContext) -> tuple[QueryResult, ...]:
    current = run_metric(con, requests[0], metrics, context.as_of, context.limits)
    if len(requests) == 1:
        return (current,)
    try:
        return (current, run_metric(con, requests[1], metrics, context.as_of, context.limits))
    except QueryRejected as error:
        if error.__cause__ is not None:
            raise
        # PA-6: the metric layer refuses days it holds no data for; the tile keeps its value and
        # reads "no comparison" (no_comparison_reason). A query that fails is raised above.
        return (current,)


def _answered(tile: Tile, period: Period, queries: tuple[QueryResult, ...]) -> TileResult:
    row = _first_row(queries[0])
    value = row.get("value")
    if value is None:
        return TileResult(tile, period, NO_ROWS, queries=queries)
    if period.every:
        # R-012: the change and the percent change are the metric layer's own columns, not worked out again here.
        change, percent_change = row.get("change"), row.get("percent_change")
    else:
        previous = _first_row(queries[1]).get("value") if len(queries) > 1 else None
        change, percent_change = change_between(value, previous)
    warnings = [warning for query in queries for warning in query.warnings]
    return TileResult(tile, period, INCOMPLETE if warnings else OK, value=value, change=change,
                      percent_change=percent_change, message=" ".join(warnings), queries=queries)


def _first_row(result: QueryResult) -> dict:
    return dict(zip(result.columns, result.rows[0])) if result.rows else {}


def _failed(tile: Tile, period: Period | None, error: Exception) -> TileResult:
    """The tile reads "The query failed" with the kind of error; the detail goes to the error stream (PA-7)."""
    # Printed where the error is caught, so it is never lost; chart-output SA-5 shares the line with the trends.
    return TileResult(tile, period, FAILED, message=report_failure("tile", tile, error))
