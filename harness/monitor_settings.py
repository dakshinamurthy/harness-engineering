"""The monitor's six settings and their defaults.

Design: .sdlc/monitor/technical-design.md D-7, D-8, "Settings", SA-7. The optional `[monitor]` table of
`dashboard.toml` changes them; only the monitor reads it, so a bad table never stops a dashboard build.
"""

from dataclasses import asdict, dataclass
from pathlib import Path

from harness.config import ConfigError
from harness.dashboard_tiles import read_toml
from harness.metric_data import show

TABLE = "monitor"
# The design's "Settings" table: each key's lowest and highest value.
RANGES = {"threshold_percent": (0, 1000), "threshold_points": (0, 100), "min_share_percent": (0, 100),
          "rows_per_metric": (1, 10), "max_rows": (1, 50), "explain_rows": (0, 10)}
COUNTS = ("rows_per_metric", "max_rows", "explain_rows")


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


def load_monitor_settings(path: Path) -> MonitorSettings:
    """The settings from the `[monitor]` table of dashboard.toml, the defaults where it is silent.

    ConfigError naming the key for an unknown key or a bad value (D-8): a mistyped threshold must stop the
    command rather than silently change what is watched.
    """
    # As load_tiles: a link to nothing is not "no file"; reading it fails with one line.
    if not path.exists() and not path.is_symlink():
        return MonitorSettings()
    table = read_toml(path).get(TABLE, {})
    if type(table) is not dict:
        raise ConfigError(f"{path.name} at {path}: {TABLE} must be a table, written as [{TABLE}].")
    for key, value in table.items():
        problem = _problem(key, value)
        if problem:
            raise ConfigError(f"{path.name} at {path}: [{TABLE}] {problem}")
    return MonitorSettings(**table)


def _problem(key: str, value) -> str:
    """Why this key and value cannot be a setting, or "". The key is shown safely: it is untrusted text (SA-7)."""
    if key not in RANGES:
        return f"has no setting {show(key)}. Settings: {', '.join(RANGES)}."
    low, high = RANGES[key]
    if key in COUNTS:
        # type() rather than isinstance: a bool is an int to isinstance (SA-7).
        fits, kind = type(value) is int, "a whole number"
    else:
        # The range is compared before anything turns the value into a float: a huge TOML integer
        # would make a float conversion raise OverflowError, and nan and inf already fail the range.
        fits, kind = type(value) in (int, float), "a finite number"
    if fits and low <= value <= high:
        return ""
    return f"{key} must be {kind} from {low} to {high}; got {show(value)}."
