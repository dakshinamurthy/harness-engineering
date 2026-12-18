"""Computes the dashboard: one result per tile, every number from the metric layer.

Design: .sdlc/dashboard-tile/technical-design.md D-1, D-8; ADR 0005; spec N-2. This module writes no
query of its own and opens nothing: the caller hands it a read-only connection. It returns plain data,
so tests assert on numbers and the page module only formats them.
"""

from dataclasses import dataclass
from datetime import date

from harness import metric_data
from harness.config import Limits
from harness.dashboard_periods import Period, resolve_period
from harness.dashboard_tiles import Tile
from harness.metric_query import run_metric
from harness.metrics import Metric
from harness.sql_runner import QueryResult

OK = "ok"
# D-21: a query that gives no row, or a null value, is its own state; a null is not zero.
NO_ROWS = "no_rows"


@dataclass(frozen=True)
class TileResult:
    """What one tile shows: its value and change, or the state that explains why it has none."""
    tile: Tile
    period: Period
    status: str
    value: object = None
    change: object = None
    percent_change: object = None
    message: str = ""
    # The results of the queries that ran for this tile, in the order they ran.
    queries: tuple[QueryResult, ...] = ()
    rank: int | None = None


@dataclass(frozen=True)
class Dashboard:
    as_of: date
    # D-8: the orders' last arrival day, the day the tiles' own notes name.
    last_arrival: date | None
    # D-24: the curated file's name only; its folder never reaches the page.
    curated_name: str
    # In display order.
    results: tuple[TileResult, ...]


@dataclass(frozen=True)
class BuildContext:
    """What every tile of one build shares."""
    as_of: date
    limits: Limits
    curated_name: str


def build_dashboard(con, tiles: list[Tile], metrics: dict[str, Metric], context: BuildContext) -> Dashboard:
    """One result per tile, in the configured order, read through `con` (a read-only connection)."""
    results = tuple(_tile_result(con, tile, metrics, context) for tile in tiles)
    # D-15: the day is read by the metric layer's module, for a table name that module holds.
    last_arrival = metric_data.last_arrival(con, metric_data.SOURCE_TABLES["fact_orders"])
    return Dashboard(as_of=context.as_of, last_arrival=last_arrival, curated_name=context.curated_name,
                     results=results)


def _tile_result(con, tile: Tile, metrics: dict[str, Metric], context: BuildContext) -> TileResult:
    period = resolve_period(tile, context.as_of)
    result = run_metric(con, _request(tile, period), metrics, context.as_of, context.limits)
    row = dict(zip(result.columns, result.rows[0])) if result.rows else {}
    value = row.get("value")
    if value is None:
        return TileResult(tile=tile, period=period, status=NO_ROWS, queries=(result,))
    # R-012: the change and the percent change are the metric layer's own columns, not worked out again here.
    return TileResult(tile=tile, period=period, status=OK, value=value, change=row.get("change"),
                      percent_change=row.get("percent_change"), queries=(result,))


def _request(tile: Tile, period: Period) -> dict:
    """The metric request for a tile whose period is one whole calendar period."""
    request = {"metric": tile.metric, "from": period.start.isoformat(), "to": period.end.isoformat(),
               "every": period.every, "compare": "previous"}
    if tile.where:
        request["where"] = tile.where
    return request
