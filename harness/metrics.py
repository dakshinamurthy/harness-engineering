"""Business metrics as data: load metrics.toml, check every entry, describe them for the prompt.

Design: .sdlc/metric-layer/technical-design.md D-1, D-13; security review F-6; ADR 0002.
The file is trusted, but its names reach SQL and its descriptions reach the system prompt,
so every field is matched in full against a closed shape before anything uses it.
"""

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from harness.config import ConfigError

# The curated columns a metric may name, per fact view (D-13: table and columns must exist).
TABLE_COLUMNS = {
    "fact_orders": ("order_id", "customer_id", "order_date", "channel", "status",
                    "gross_amount", "refunded_amount", "net_amount"),
    "fact_order_lines": ("order_line_id", "order_id", "product_id", "quantity", "unit_price",
                         "line_revenue", "order_date", "status", "channel", "customer_id"),
}

# The slices each fact view can be cut by; metric_query.SLICES holds how each one joins.
ALLOWED_SLICES = {
    "fact_orders": ("region", "country", "segment", "channel"),
    "fact_order_lines": ("region", "country", "segment", "channel", "category"),
}

UNITS = ("currency", "count", "percent")
GOOD_WHEN = ("up", "down")
NAME = re.compile(r"[a-z][a-z0-9_]*")
MEASURE = re.compile(r"SUM\(([a-z_]+)\)|COUNT\(\*\)|COUNT\(DISTINCT ([a-z_]+)\)")
FILTER = re.compile(r"([a-z_]+) = '([A-Za-z_]+)'")
MAX_DESCRIPTION = 200

BASE_FIELDS = {"description", "table", "measure", "filter", "time", "slice_by", "unit", "good_when"}
RATIO_FIELDS = {"description", "numerator", "denominator", "unit", "good_when"}
OPTIONAL_FIELDS = {"filter", "good_when"}


@dataclass(frozen=True)
class Metric:
    name: str
    description: str
    unit: str
    good_when: str = ""
    table: str = ""
    measure: str = ""
    filter: str = ""
    time: str = ""
    slice_by: tuple = ()
    numerator: str = ""
    denominator: str = ""

    @property
    def is_ratio(self) -> bool:
        return bool(self.numerator)


def load_metrics(path: Path) -> dict[str, Metric]:
    """Every metric in the file, in file order, or a ConfigError naming the first bad one."""
    try:
        entries = tomllib.loads(path.read_text())
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise ConfigError(f"metrics.toml at {path} cannot be read: {error}".replace("\n", " ")) from None
    base = {}
    for name, entry in entries.items():
        problem = _entry_problem(name, entry)
        if problem:
            raise ConfigError(f"metrics.toml: metric {name!r} {problem}")
        if "numerator" not in entry:
            base[name] = _base_metric(name, entry)
    # Ratios are built from base metrics only, so a ratio of a ratio is refused (D-13).
    ratios = {name: _ratio_metric(name, entry, base) for name, entry in entries.items() if "numerator" in entry}
    return {name: base.get(name) or ratios[name] for name in entries}


def describe_metrics(metrics: dict[str, Metric]) -> str:
    """One prompt line per metric, in D-12's shape."""
    lines = []
    for metric in metrics.values():
        judged = f", {metric.good_when} is good" if metric.good_when else ""
        lines.append(f"- {metric.name} ({metric.unit}{judged}): {metric.description}. "
                     f"Slices: {', '.join(metric.slice_by)}")
    return "\n".join(lines)


def _entry_problem(name: str, entry) -> str:
    if not NAME.fullmatch(name):
        return "has a bad name; use lower-case letters, digits and _"
    if not isinstance(entry, dict):
        return "is not a table"
    allowed = RATIO_FIELDS if "numerator" in entry else BASE_FIELDS
    unknown = sorted(set(entry) - allowed)
    if unknown:
        return f"has unknown fields: {', '.join(unknown)}"
    missing = sorted(allowed - OPTIONAL_FIELDS - set(entry))
    if missing:
        return f"is missing fields: {', '.join(missing)}"
    return _shared_problem(entry) or ("" if "numerator" in entry else _base_problem(entry))


def _shared_problem(entry: dict) -> str:
    description = entry["description"]
    if not isinstance(description, str) or not description.strip():
        return "needs a text description"
    if "\n" in description or "\r" in description or len(description) > MAX_DESCRIPTION:
        return f"description must be one line of at most {MAX_DESCRIPTION} characters"
    if entry["unit"] not in UNITS:
        return f"unit must be one of {', '.join(UNITS)}"
    if entry.get("good_when", "up") not in GOOD_WHEN:
        return f"good_when must be one of {', '.join(GOOD_WHEN)}"
    return ""


def _base_problem(entry: dict) -> str:
    table = entry["table"]
    if table not in TABLE_COLUMNS:
        return f"table must be one of {', '.join(TABLE_COLUMNS)}"
    columns = TABLE_COLUMNS[table]
    if not _measure_is_known(entry["measure"], columns):
        return f"measure must be SUM(col), COUNT(*) or COUNT(DISTINCT col) with a column of {table}"
    if "filter" in entry and not _filter_is_known(entry["filter"], columns):
        return f"filter must be col = 'word' with a column of {table}"
    if entry["time"] not in columns:
        return f"time must be a column of {table}"
    slices = entry["slice_by"]
    allowed = ALLOWED_SLICES[table]
    if not isinstance(slices, list) or not set(slices) <= set(allowed) or len(set(slices)) != len(slices):
        return f"slice_by must list distinct slices from {', '.join(allowed)}"
    return ""


def _measure_is_known(measure, columns: tuple) -> bool:
    found = MEASURE.fullmatch(measure) if isinstance(measure, str) else None
    if not found:
        return False
    column = found.group(1) or found.group(2)
    return column is None or column in columns


def _filter_is_known(filter_, columns: tuple) -> bool:
    found = FILTER.fullmatch(filter_) if isinstance(filter_, str) else None
    return bool(found) and found.group(1) in columns


def _base_metric(name: str, entry: dict) -> Metric:
    return Metric(name=name, description=entry["description"], unit=entry["unit"],
                  good_when=entry.get("good_when", ""), table=entry["table"], measure=entry["measure"],
                  filter=entry.get("filter", ""), time=entry["time"], slice_by=tuple(entry["slice_by"]))


def _ratio_metric(name: str, entry: dict, base: dict[str, Metric]) -> Metric:
    parts = [entry["numerator"], entry["denominator"]]
    if not all(isinstance(part, str) and part in base for part in parts):
        raise ConfigError(f"metrics.toml: metric {name!r} numerator and denominator must name "
                          f"non-ratio metrics: {', '.join(base)}")
    numerator, denominator = (base[part] for part in parts)
    shared = tuple(slice_ for slice_ in numerator.slice_by if slice_ in denominator.slice_by)
    return Metric(name=name, description=entry["description"], unit=entry["unit"],
                  good_when=entry.get("good_when", ""), slice_by=shared,
                  numerator=numerator.name, denominator=denominator.name)
