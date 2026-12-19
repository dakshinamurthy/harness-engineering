"""The monitor's six settings and their defaults.

Design: .sdlc/monitor/technical-design.md D-7, D-8, "Settings". The optional `[monitor]` table of
`dashboard.toml` that changes them is read by monitor T-002; until then the defaults hold.
"""

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class MonitorSettings:
    """What counts as a row (D-5, D-7) and how many rows are kept and explained."""
    # A row's own change must reach this many percent, or for a metric in percent this many points.
    threshold_percent: float = 10
    threshold_points: float = 1
    # A slice value under this share of its metric the month before is skipped (D-5).
    min_share_percent: float = 5
    rows_per_metric: int = 3
    max_rows: int = 10
    explain_rows: int = 5

    def as_record(self) -> dict:
        """The settings as the saved file holds them (D-9)."""
        return asdict(self)
