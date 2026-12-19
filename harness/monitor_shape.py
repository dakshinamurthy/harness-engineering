"""The monitor's records: a row, its "why", and the saved file, with their JSON form.

Design: .sdlc/monitor/technical-design.md, "Data model (the saved file)", D-9, D-11, D-16; plan P-4.
The checks a saved file's content must pass before it is used are added by monitor T-003.
"""

from dataclasses import asdict, dataclass, field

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
    # Empty until a row is explained by a model (design, "Data model"; P-14 c).
    model: dict = field(default_factory=dict)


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
            "rows": rows}
