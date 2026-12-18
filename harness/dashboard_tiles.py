"""The dashboard's tiles: one stored metric request each.

Design: .sdlc/dashboard-tile/technical-design.md D-1, D-20; spec R-002. Every metric in metrics.toml
gets an automatic tile with no entry anywhere. Entries from dashboard.toml are task T-003.
"""

from dataclasses import dataclass, field
from pathlib import Path

from harness.metrics import Metric

AUTOMATIC = "automatic"
# R-002: an automatic tile shows the last complete month against the month before.
DEFAULT_PERIOD = "last_complete_month"


@dataclass(frozen=True)
class Tile:
    """One card of the dashboard: a metric, the slices it is held to and the period it shows."""
    key: str
    title: str
    metric: str
    where: dict = field(default_factory=dict)
    period: str = DEFAULT_PERIOD
    # Fixed dates as text, YYYY-MM-DD; both empty when `period` names a period relative to the as-of date.
    start: str = ""
    end: str = ""
    enabled: bool = True
    source: str = AUTOMATIC
    problem: str = ""


def load_tiles(path: Path, metrics: dict[str, Metric]) -> list[Tile]:
    """The tiles to build, in configured order: one automatic tile per metric, in metrics.toml order.

    `path` is where dashboard.toml sits. Nothing reads it yet: entries that add, change and switch off
    tiles come with T-003, and until then the page holds the automatic tiles only.
    """
    return [_automatic_tile(name) for name in metrics]


def _automatic_tile(metric_name: str) -> Tile:
    # D-20: the title comes from the metric's name, so metrics.toml needs no title field.
    return Tile(key=metric_name, title=metric_name.replace("_", " ").capitalize(), metric=metric_name)
