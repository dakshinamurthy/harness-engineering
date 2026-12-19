"""The monitor's saved rows as the dashboard sees them: one of five states, read without a model.

Design: .sdlc/monitor/technical-design.md D-10, D-11, SA-3; plan P-2, P-8; ADR 0007. The file is read only
through monitor_file, against what the page itself knows: its as-of date, the two months of the tiles' rule
and the metrics of metrics.toml. A missing, unreadable or out-of-date file is a state of the card and never
stops the page (goal contract I-7).
"""

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from harness.dashboard_periods import Period, last_complete_month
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
