"""The dashboard's tiles: one stored metric request each.

Design: .sdlc/dashboard-tile/technical-design.md D-1, D-12, D-20, D-22, SA-5, PA-1; spec R-002, R-003.
Every metric in metrics.toml gets an automatic tile with no entry anywhere. The optional dashboard.toml
adds, changes and switches off tiles. That file is untrusted text: a file that is bad as a whole stops
the build, and an entry that is not well formed is kept only as its position and the reason, so the
build can report it and leave it off the page (PA-1).
"""

import sys
import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path

from harness.config import ConfigError
from harness.metric_data import show
from harness.metrics import Metric
from harness.sql_runner import QueryRejected

AUTOMATIC = "automatic"
FROM_FILE = "dashboard.toml"
# R-002: an automatic tile shows the last complete month against the month before.
DEFAULT_PERIOD = "last_complete_month"
# The periods that are one whole month or quarter already ended; before the first one ends there is none (PA-2).
LAST_COMPLETE_PERIODS = (DEFAULT_PERIOD, "last_complete_quarter")
PERIOD_NAMES = (*LAST_COMPLETE_PERIODS, "month_to_date", "quarter_to_date")
KEYS = ("metric", "title", "where", "period", "from", "to", "enabled")
# SA-5: a larger file is refused before it is parsed.
MAX_FILE_BYTES = 256 * 1024
# D-12: counting the automatic tiles and the switched-off ones.
MAX_TILES = 50
MAX_TITLE_CHARACTERS = 80
# The longest refusal a tile or its trend shows; the metric layer's sentences are far shorter.
MESSAGE_LIMIT = 300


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
    # Why the entry is not well formed, else "". An entry with a problem is never built (PA-1).
    problem: str = ""
    # The entry's place in dashboard.toml, 1 for the first [[tile]]; 0 for a tile no entry touched.
    position: int = 0


def load_tiles(path: Path, metrics: dict[str, Metric]) -> list[Tile]:
    """The tiles to build, in configured order, and after them the entries that are not well formed.

    Automatic tiles come first in metrics.toml order, each changed in place by an entry without a title;
    then every other entry of dashboard.toml in file order. ConfigError when the file is bad as a whole.
    """
    automatic = {name: automatic_tile(name) for name in metrics}
    # Review CR-15: a link to nothing is not "no file"; reading it below fails with one line and exit 2.
    if not path.exists() and not path.is_symlink():
        return list(automatic.values())
    entries = _entries(path)
    count = len(automatic) + len(entries)
    if count > MAX_TILES:
        # Plan decision P-9: every entry counts, valid or not, so the cap holds before any query runs.
        raise ConfigError(f"{path.name} at {path} gives {count} tiles with the automatic ones; "
                          f"at most {MAX_TILES} are allowed.")
    others = []
    for position, entry in enumerate(entries, start=1):
        tile = _entry_tile(entry, position)
        if tile.problem or "title" in entry or tile.metric not in automatic:
            # An unknown metric stays an entry of its own: the metric layer's check refuses it at build.
            others.append(tile)
        elif automatic[tile.metric].position:
            others.append(replace(tile, problem=f"{tile.metric} already has an entry without a title "
                                                f"(entry {automatic[tile.metric].position})."))
        else:
            automatic[tile.metric] = replace(tile, key=tile.metric)
    return [*automatic.values(), *others]


def automatic_tile(metric_name: str) -> Tile:
    """The tile a metric gets with no entry anywhere."""
    return Tile(key=metric_name, title=_automatic_title(metric_name), metric=metric_name)


def report_failure(subject: str, tile: Tile, error: Exception) -> str:
    """Print one line about a failed tile or trend on the error stream; return the kind of error for the page.

    chart-output SA-5, plan decision P-4: the one copy, here because dashboard.py and dashboard_trends.py
    both call it and the second may not import the first (D-14). `subject` is "tile" or "trend of tile".
    """
    # A failure reported by sql_runner.run_query carries the database's own error as its cause.
    cause = error.__cause__ if isinstance(error, QueryRejected) else error
    line = f"dashboard: {subject} {show(tile.title)} failed: {type(error).__name__}: {error}"
    # The detail can name a path, so the page gets the kind only (security review F-6). One printable
    # line, so it cannot redraw the terminal.
    print("".join(character if character.isprintable() else " " for character in line), file=sys.stderr)
    return type(cause).__name__


def stands_in_for_automatic_tile(tile: Tile) -> bool:
    """True for a tile in its metric's automatic place: the automatic tile itself, or an entry without a title.

    Review CR-6: the one copy of this rule. load_tiles gives such a tile its metric's name as its key,
    and every other entry the key "entry N".
    """
    return tile.key == tile.metric


def changes_automatic_tile(tile: Tile) -> bool:
    """True for an entry without a title: it stands in the place of its metric's automatic tile."""
    return tile.position > 0 and stands_in_for_automatic_tile(tile)


def _automatic_title(metric_name: str) -> str:
    # D-20: the title comes from the metric's name, so metrics.toml needs no title field.
    return metric_name.replace("_", " ").capitalize()


def read_toml(path: Path) -> dict:
    """dashboard.toml as TOML, read with a size cap; ConfigError as one printable line when it cannot be.

    Public so the monitor reads its `[monitor]` table under the same rules (monitor P-5, SA-7).
    """
    try:
        with path.open("rb") as file:
            # SA-5: one byte past the cap is enough to know, and no more is ever held.
            content = file.read(MAX_FILE_BYTES + 1)
        if len(content) > MAX_FILE_BYTES:
            raise ConfigError(f"{path.name} at {path} is larger than {MAX_FILE_BYTES // 1024} KB.")
        return tomllib.loads(content.decode("utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        # One printable line, as for harness.toml: the text goes to the terminal (security review F-4).
        line = f"{path.name} at {path} cannot be read: {error}"
        raise ConfigError("".join(character if character.isprintable() else " " for character in line)) from None


def _entries(path: Path) -> list[dict]:
    """The [[tile]] entries as written. Every other top-level table is left alone (the monitor reads its own)."""
    entries = read_toml(path).get("tile", [])
    if type(entries) is not list or any(type(entry) is not dict for entry in entries):
        raise ConfigError(f"{path.name} at {path}: tile must be a list of tables, each written as [[tile]].")
    return entries


def _entry_tile(entry: dict, position: int) -> Tile:
    """One entry as a tile of its own; with a problem it carries only its position and the reason."""
    key = f"entry {position}"
    problem = _entry_problem(entry)
    if problem:
        return Tile(key=key, title="", metric="", source=FROM_FILE, problem=problem, position=position)
    metric = entry["metric"]
    title = entry["title"].strip() if "title" in entry else _automatic_title(metric)
    # `where` is passed on as written: its shape is the metric layer's to check (SA-4).
    return Tile(key=key, title=title, metric=metric, where=entry.get("where", {}),
                period=entry.get("period", DEFAULT_PERIOD), start=entry.get("from", ""), end=entry.get("to", ""),
                enabled=entry.get("enabled", True), source=FROM_FILE, position=position)


def _entry_problem(entry: dict) -> str:
    """The first problem the entry shows by itself, as one sentence, or "" (PA-1)."""
    unknown = [key for key in entry if key not in KEYS]
    if unknown:
        # SA-5: a key is echoed only through `show`, so no control character reaches the terminal.
        return f"Unknown key {show(unknown[0])}. Keys: {', '.join(KEYS)}."
    return _type_problem(entry) or _period_problem(entry) or _title_problem(entry)


def _type_problem(entry: dict) -> str:
    # `type(x) is`, never isinstance or str(): TOML has its own date types, and a date with a time is
    # a subclass of a date (security review F-4b).
    if "metric" not in entry:
        return "metric is missing."
    for key in ("metric", "title", "period"):
        if type(entry.get(key, "")) is not str:
            return f"{key} must be a string."
    for key in ("from", "to"):
        value = entry.get(key, "unset")
        # An empty string would read as "no dates", so it is refused here too.
        if type(value) is not str or not value:
            return f'{key} must be a quoted date, "YYYY-MM-DD".'
    if type(entry.get("enabled", True)) is not bool:
        return "enabled must be true or false."
    return ""


def _period_problem(entry: dict) -> str:
    dated = "from" in entry or "to" in entry
    if dated and "period" in entry:
        return "period cannot be used together with from and to."
    if dated and not ("from" in entry and "to" in entry):
        return "from and to must be given together."
    period = entry.get("period", DEFAULT_PERIOD)
    if period not in PERIOD_NAMES:
        return f"period must be one of {', '.join(PERIOD_NAMES)}; got {show(period)}."
    return ""


def _title_problem(entry: dict) -> str:
    if "title" not in entry:
        return ""
    title = entry["title"].strip()
    if not title:
        return "title is empty."
    if len(title) > MAX_TITLE_CHARACTERS:
        return f"title is longer than {MAX_TITLE_CHARACTERS} characters."
    if not title.isprintable():
        # SA-5: no control or direction-changing character in a title.
        return "title must hold printable characters only."
    return ""
