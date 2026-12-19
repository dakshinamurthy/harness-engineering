"""The monitor's saved rows as the dashboard sees them: one of five states, read without a model.

Design: .sdlc/monitor/technical-design.md D-10, D-11, SA-3; plan P-2, P-8; ADR 0007. The file is read only
through monitor_file, against what the page itself knows: its as-of date, the two months of the tiles' rule
and the metrics of metrics.toml. A missing, unreadable or out-of-date file is a state of the card and never
stops the page (goal contract I-7).
"""

import os
from dataclasses import dataclass, field, replace
from datetime import date
from itertools import count
from pathlib import Path

from harness.dashboard import Dashboard, TileResult
from harness.dashboard_dialogs import text
from harness.dashboard_periods import Period, last_complete_month
from harness.dashboard_tiles import stands_in_for_automatic_tile
from harness.monitor_file import NO_FILE as FILE_MISSING, UNREADABLE as FILE_UNREADABLE, read
from harness.monitor_shape import Expected, Month, Saved

# The card's data-status values (test-plan.md, "Page contract").
ROWS, EMPTY, NONE, UNREADABLE, STALE = "rows", "empty", "none", "unreadable", "stale"


@dataclass(frozen=True)
class Moved:
    """The card's state, the reader's fixed reason when unreadable, the saved rows, and the two months."""
    state: str = NONE
    reason: str = ""
    saved: Saved | None = None
    period: Period | None = None


NO_FILE = Moved()


def read_moved(root: Path, curated: Path, as_of: date, metrics: dict) -> Moved:
    """The saved rows for `as_of`, checked against the page's own months and metrics. Never raises for the file."""
    period = last_complete_month(as_of)
    expected = Expected(as_of=as_of, metrics=metrics,
                        period=Month(period.start.isoformat(), period.end.isoformat(), period.label),
                        previous=Month(period.previous_start.isoformat(), period.previous_end.isoformat(),
                                       period.previous_label))
    reading = read(root, expected)
    if reading.state == FILE_MISSING:
        return Moved(period=period)
    if reading.state == FILE_UNREADABLE:
        return Moved(UNREADABLE, reason=reading.reason, period=period)
    saved = reading.saved
    if _lake_changed(saved.lake, curated):
        # D-11: the rows stay; the card warns that the lake was rebuilt after they were saved.
        return Moved(STALE, saved=saved, period=period)
    return Moved(ROWS if saved.rows else EMPTY, saved=saved, period=period)


def printed_line(moved: Moved) -> str:
    """The one line the command prints after the page's path, or "" (P-8, test-plan "What the command prints")."""
    if moved.state == UNREADABLE:
        return f"The saved monitor rows could not be read: {moved.reason}"
    if moved.state == STALE:
        return "The saved monitor rows are older than the lake"
    return ""


def _lake_changed(lake: dict, curated: Path) -> bool:
    try:
        status = os.stat(curated)
    except OSError:
        # The page was built from this file a moment ago; if it cannot be looked at now, it is not the one saved.
        return True
    return (lake["name"], lake["size"], lake["modified_ns"]) != (curated.name, status.st_size, status.st_mtime_ns)


@dataclass(frozen=True)
class Pointers:
    """What the page's controls point at, every id from a position (D-19, SA-2).

    `rows`: a moved metric -> its row ids, "m1 m4". `tiles`: a moved metric -> (the id, the title) of the metric's
    own tile when it is shown, else of its first shown tile; a metric with no shown tile is not in it, so its rows
    get no icon.
    """
    rows: dict = field(default_factory=dict)
    tiles: dict = field(default_factory=dict)


@dataclass(frozen=True)
class TileMark:
    """A tile's additions (D-19, P-6): its extra class and tabindex, its mark in the band, its rows button."""
    classes: str = ""
    focus: str = ""
    band: str = ""
    body: tuple = ()


NO_MARK = TileMark()


def moved_first(dashboard: Dashboard, moved: Moved) -> Dashboard:
    """Tiles whose metric has a row first, by that metric's heaviest row; the rest as they were (D-20).

    P-7: a tile that has a number keeps one, and the numbers are counted again in the final order. With no rows
    the dashboard is returned as it was built.
    """
    heaviest = _heaviest(moved)
    if not heaviest:
        return dashboard
    # sorted() keeps the order the build gave tiles of one metric and of equal weights.
    first = sorted((result for result in dashboard.results if result.tile.metric in heaviest),
                   key=lambda result: -heaviest[result.tile.metric])
    rest = [result for result in dashboard.results if result.tile.metric not in heaviest]
    numbers = count(1)
    results = tuple(result if result.rank is None else replace(result, rank=next(numbers))
                    for result in (*first, *rest))
    return replace(dashboard, results=results)


def pointers(dashboard: Dashboard, moved: Moved) -> Pointers:
    """The row ids of each moved metric and the tile each row's icon points at (D-19).

    Review CR-6: the metric's own tile (its automatic place) is preferred when shown, so a row for the whole
    metric is never pointed at an extra tile of it, such as one held to a region; else the first shown tile.
    """
    rows = {}
    for number, row in enumerate(_rows(moved), start=1):
        rows.setdefault(row.metric, []).append(f"m{number}")
    tiles, own = {}, set()
    for number, result in enumerate(dashboard.results, start=1):
        tile = result.tile
        if not tile.enabled or tile.metric not in rows or tile.metric in own:
            continue
        if stands_in_for_automatic_tile(tile):
            own.add(tile.metric)
            tiles[tile.metric] = (f"t{number}", tile.title)
        else:
            tiles.setdefault(tile.metric, (f"t{number}", tile.title))
    return Pointers({metric: " ".join(ids) for metric, ids in rows.items()}, tiles)


def tile_mark(number: int, result: TileResult, pointed: Pointers) -> TileMark:
    """The class, mark and rows button of a tile whose metric has a row; NO_MARK for any other (D-19, SA-2)."""
    ids = pointed.rows.get(result.tile.metric)
    if ids is None:
        return NO_MARK
    # P-6: tabindex="-1" only on the tile a row's icon points at, so focus can be moved to it.
    shown = pointed.tiles.get(result.tile.metric, ("", ""))[0] == f"t{number}"
    rows = len(ids.split())
    words = f"{rows} row in What moved" if rows == 1 else f"{rows} rows in What moved"
    return TileMark(classes=" moved-tile", focus=' tabindex="-1"' if shown else "",
                    band='<span class="moved-mark">moved</span>',
                    body=(f'<button class="rows" type="button" data-rows="{text(ids)}">{text(words)}</button>',))


def _rows(moved: Moved) -> tuple:
    return moved.saved.rows if moved.saved is not None else ()


def _heaviest(moved: Moved) -> dict:
    found = {}
    for row in _rows(moved):
        found[row.metric] = max(found.get(row.metric, 0.0), row.weight)
    return found
