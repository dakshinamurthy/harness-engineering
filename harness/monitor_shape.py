"""The monitor's records: a row, its "why", and the saved file, with their JSON form.

Design: .sdlc/monitor/technical-design.md, "Data model (the saved file)", D-9, D-11, D-16; plan P-4.
`check` is the shape every saved file must pass before it is used (SA-3, monitor T-003).
"""

import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime

SCHEMA_VERSION = 1
NOT_EXPLAINED = "not_explained"


@dataclass(frozen=True)
class Why:
    """A row's explanation and its state; every row starts `not_explained` (D-16, D-17)."""
    state: str = NOT_EXPLAINED
    text: str = ""
    reason_category: str = ""
    trace: str = ""
    caveats: tuple = ()


@dataclass(frozen=True)
class Row:
    """One change that passed the rule. `slice` and `value_of_slice` are "" for a whole metric.

    `value` is None for a value that fell to nothing this month (D-6).
    """
    metric: str
    unit: str
    slice: str
    value_of_slice: str
    value: float | None
    previous_value: float
    change: float
    percent_change: float
    share: float
    weight: float
    why: Why = field(default_factory=Why)


@dataclass(frozen=True)
class Month:
    start: str
    end: str
    label: str


@dataclass(frozen=True)
class Saved:
    """Everything one monitor run saves for one as-of date (D-9, D-11)."""
    as_of: str
    ran_at: str
    period: Month
    previous: Month
    lake: dict
    settings: dict
    agent: str
    candidates: int
    new_values_left_out: int
    rows: tuple
    # Written at the first save when a row will be sent (P-14 c; design "Data model", corrected in the fix round).
    model: dict = field(default_factory=dict)
    # Arbiter A-3: slice values the data holds as NULL or empty, skipped and counted rather than stopping the run.
    blank_values_left_out: int = 0


def as_record(saved: Saved) -> dict:
    """The saved file's content, in the design's field order, ready for `json.dumps`."""
    record = asdict(saved)
    rows = record.pop("rows")
    for row in rows:
        row["why"]["caveats"] = list(row["why"]["caveats"])
    return {"schema_version": SCHEMA_VERSION, "as_of": record["as_of"], "ran_at": record["ran_at"],
            "period": record["period"], "previous": record["previous"], "lake": record["lake"],
            "settings": record["settings"], "agent": record["agent"], "model": record["model"],
            "candidates": record["candidates"], "new_values_left_out": record["new_values_left_out"],
            "blank_values_left_out": record["blank_values_left_out"], "rows": rows}


def where_words(row: Row) -> str:
    """Where a row is, as the printed line and the card both say it: "whole metric" or "country = DE"."""
    return f"{row.slice} = {row.value_of_slice}" if row.slice else "whole metric"


# --- The checks a saved file's content must pass before it is used (SA-3, D-10, P-14; monitor T-003) ---
# New code, not compare_read's (plan P-4). Every reason is a fixed phrase: none holds any text of the file.

STATES = ("explained", "declined", "failed", NOT_EXPLAINED)
# The agent's own categories (harness/tools.py REASON_CATEGORIES); copied because this module may not import
# the agent's tools (SA-3). tests/test_monitor_file.py checks the two agree.
REASON_CATEGORIES = ("not_in_data", "outside_dates", "out_of_scope")
AGENTS = ("harness", "pydantic_agent")
# The design's "Settings" table: each `[monitor]` key's lowest and highest value. The one copy: monitor_settings
# imports it (review CR-8).
SETTING_RANGES = {"threshold_percent": (0, 1000), "threshold_points": (0, 100), "min_share_percent": (0, 100),
                  "rows_per_metric": (1, 10), "max_rows": (1, 50), "explain_rows": (0, 10)}
SETTING_COUNTS = ("rows_per_metric", "max_rows", "explain_rows")
MAX_ROWS = 50
LARGEST_NUMBER = 1e15
# Text caps (P-14 b, P-10 f): the "why" text, each caveat, the slice value, the profile's name and model.
TEXT_CAP, CAVEAT_CAP, CAVEATS_CAP, VALUE_OF_SLICE_CAP, NAME_CAP = 2000, 300, 5, 80, 80
# modified_ns is nanoseconds since 1970, past 1e15 today; it is held to a 64-bit count instead.
LARGEST_STAMP = 2 ** 63 - 1
# re.ASCII: \d would otherwise take any script's digits.
RAN_AT = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", re.ASCII)
TRACE = re.compile(r"runs/[A-Za-z0-9.-]+", re.ASCII)
MODEL_TEXT = re.compile(r"[A-Za-z0-9._:/-]{1,%d}" % NAME_CAP, re.ASCII)
LAKE_NAME = re.compile(r"[A-Za-z0-9=._-]{1,%d}" % NAME_CAP, re.ASCII)

TOP_FIELDS = {"schema_version", "as_of", "ran_at", "period", "previous", "lake", "settings", "agent", "model",
              "candidates", "new_values_left_out", "blank_values_left_out", "rows"}
ROW_FIELDS = {"metric", "unit", "slice", "value_of_slice", "value", "previous_value", "change", "percent_change",
              "share", "weight", "why"}
WHY_FIELDS = {"state", "text", "reason_category", "trace", "caveats"}
NUMBERS = ("previous_value", "change", "percent_change", "share", "weight")

FIELDS, SCHEMA, DATE, PERIOD, RUN = "missing or extra field", "unknown schema version", "another date", \
    "another period", "bad run details"
METRIC, SLICE, NUMBER, ROWS = "unknown metric", "unknown slice", "bad number", "too many rows"
STATE, CATEGORY, TRACE_REASON, TEXT = "unknown state", "unknown category", "bad trace", "bad text"
# Reasons the file reader gives before any content is checked (harness/monitor_file.py).
NOT_A_FILE, LINK, TOO_LARGE, NOT_JSON = "not a regular file", "a link", "too large", "not JSON"
CANNOT_OPEN = "cannot be opened"
REASONS = frozenset({FIELDS, SCHEMA, DATE, PERIOD, RUN, METRIC, SLICE, NUMBER, ROWS, STATE, CATEGORY,
                     TRACE_REASON, TEXT, NOT_A_FILE, LINK, TOO_LARGE, NOT_JSON, CANNOT_OPEN})


@dataclass(frozen=True)
class Expected:
    """What the caller knows the file must say: its date, both months, and the metrics of metrics.toml."""
    as_of: date
    period: Month
    previous: Month
    metrics: dict


def check(record, expected: Expected) -> str:
    """"" when the parsed file may be used, else one reason from REASONS. Never raises on parsed JSON."""
    if not _has_fields(record, TOP_FIELDS):
        return FIELDS
    if type(record["schema_version"]) is not int or record["schema_version"] != SCHEMA_VERSION:
        return SCHEMA
    if record["as_of"] != expected.as_of.isoformat():
        return DATE
    if record["period"] != asdict(expected.period) or record["previous"] != asdict(expected.previous):
        return PERIOD
    return _run_problem(record) or _rows_problem(record["rows"], expected.metrics)


def from_record(record: dict) -> Saved:
    """The Saved a checked record holds; call only after `check` returned ""."""
    rows = tuple(Row(**{**row, "why": Why(**{**row["why"], "caveats": tuple(row["why"]["caveats"])})})
                 for row in record["rows"])
    return Saved(as_of=record["as_of"], ran_at=record["ran_at"], period=Month(**record["period"]),
                 previous=Month(**record["previous"]), lake=record["lake"], settings=record["settings"],
                 agent=record["agent"], candidates=record["candidates"],
                 new_values_left_out=record["new_values_left_out"], rows=rows, model=record["model"],
                 blank_values_left_out=record["blank_values_left_out"])


def _has_fields(value, fields: set) -> bool:
    return type(value) is dict and value.keys() == fields


def _run_problem(record: dict) -> str:
    """The run's own details: when, the lake's stamp, the settings, the agent and its model (P-14 b, D-11)."""
    fine = (_is_ran_at(record["ran_at"]) and _lake_fits(record["lake"]) and _settings_fit(record["settings"])
            and record["agent"] in AGENTS and _model_fits(record["model"])
            and _is_count(record["candidates"], LARGEST_NUMBER)
            and _is_count(record["new_values_left_out"], LARGEST_NUMBER)
            and _is_count(record["blank_values_left_out"], LARGEST_NUMBER))
    return "" if fine else RUN


def _lake_fits(lake) -> bool:
    return _has_fields(lake, {"name", "size", "modified_ns"}) and _matches(LAKE_NAME, lake["name"]) \
        and _is_count(lake["size"], LARGEST_STAMP) and _is_count(lake["modified_ns"], LARGEST_STAMP)


def _is_ran_at(value) -> bool:
    if not _matches(RAN_AT, value):
        return False
    try:
        datetime.fromisoformat(value)
    except ValueError:
        return False
    return True


def _matches(pattern: re.Pattern, value) -> bool:
    return type(value) is str and pattern.fullmatch(value) is not None


def _is_count(value, largest) -> bool:
    # type() rather than isinstance: a bool is an int to isinstance.
    return type(value) is int and 0 <= value <= largest


def _model_fits(model) -> bool:
    # Empty until a row is explained by a model (P-14 c).
    if model == {}:
        return True
    return _has_fields(model, {"name", "model"}) and _matches(MODEL_TEXT, model["name"]) \
        and _matches(MODEL_TEXT, model["model"])


def _settings_fit(settings) -> bool:
    if not _has_fields(settings, set(SETTING_RANGES)):
        return False
    for key, (low, high) in SETTING_RANGES.items():
        value = settings[key]
        kinds = (int,) if key in SETTING_COUNTS else (int, float)
        # The range is compared directly: NaN fails it, and a huge integer is never turned into a float.
        if type(value) not in kinds or not low <= value <= high:
            return False
    return True


def _rows_problem(rows, metrics: dict) -> str:
    if type(rows) is not list:
        return FIELDS
    if len(rows) > MAX_ROWS:
        return ROWS
    for row in rows:
        problem = _row_problem(row, metrics)
        if problem:
            return problem
    return ""


def _row_problem(row, metrics: dict) -> str:
    if not _has_fields(row, ROW_FIELDS) or not _has_fields(row["why"], WHY_FIELDS):
        return FIELDS
    metric = metrics.get(row["metric"]) if type(row["metric"]) is str else None
    if metric is None or row["unit"] != metric.unit:
        return METRIC
    if not _slice_fits(row["slice"], row["value_of_slice"], metric):
        return SLICE
    if not _numbers_fit(row):
        return NUMBER
    return _why_problem(row["why"])


def _slice_fits(slice_name, value_of_slice, metric) -> bool:
    if slice_name == "":
        return value_of_slice == ""
    return slice_name in metric.slice_by and _is_text(value_of_slice, VALUE_OF_SLICE_CAP) and value_of_slice != ""


def _numbers_fit(row: dict) -> bool:
    if not all(_is_number(row[name]) for name in NUMBERS):
        return False
    # Only a value that fell to nothing has no value this month (D-6), and that row is at -100%.
    if row["value"] is None:
        # Within a rounding step: 100 * -p / p need not be exactly -100 in floating point.
        return abs(row["percent_change"] + 100) <= 1e-9
    return _is_number(row["value"])


def _is_number(value) -> bool:
    # Compared without float(): NaN fails, and a huge integer cannot overflow (it is compared exactly).
    return type(value) in (int, float) and abs(value) <= LARGEST_NUMBER


def _why_problem(why: dict) -> str:
    if type(why["state"]) is not str or why["state"] not in STATES:
        return STATE
    if why["reason_category"] != "" and why["reason_category"] not in REASON_CATEGORIES:
        return CATEGORY
    if why["trace"] != "" and (not _matches(TRACE, why["trace"]) or ".." in why["trace"]):
        return TRACE_REASON
    return "" if _why_texts_fit(why["text"], why["caveats"]) else TEXT


def _why_texts_fit(text, caveats) -> bool:
    return _is_text(text, TEXT_CAP) and type(caveats) is list and len(caveats) <= CAVEATS_CAP \
        and all(_is_text(caveat, CAVEAT_CAP) for caveat in caveats)


def _is_text(value, cap: int) -> bool:
    """Printable text within its cap: no escape sequence, no direction override, no line break."""
    return type(value) is str and len(value) <= cap and value.isprintable()
