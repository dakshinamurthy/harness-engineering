"""Finds the monitor's rows: what moved between the last complete month and the month before.

Design: .sdlc/monitor/technical-design.md D-2 to D-7, ADR 0005, ADR 0008; plan P-9, P-10. Every number comes
through the `run` function the caller gives (the metric layer's `run_metric`); this module writes no query,
opens nothing and imports no `metric_query`, so a test can stand in for the metric layer.
"""

from dataclasses import dataclass
from typing import Callable

from harness.dashboard_periods import Period
from harness.metrics import Metric
from harness.monitor_settings import MonitorSettings
from harness.monitor_shape import Row
from harness.sql_runner import QueryRejected

# P-10 f: a slice value is saved as printable text of at most this many characters.
MAX_VALUE_CHARACTERS = 80


@dataclass(frozen=True)
class Found:
    """The kept rows, heaviest first, and the counts the saved file records (D-6, P-8; arbiter A-3).

    `raw_values` holds each row's slice value as the data holds it, in the rows' order ("" for a whole metric).
    It is never saved: whether a value may be sent to the agent is decided on it, not on the cleaned text
    (P-10 f, SA-1; arbiter A-2), since two raw values can clean to the same text.
    """
    rows: list
    candidates: int
    new_values_left_out: int
    raw_values: list
    blank_values_left_out: int = 0


@dataclass(frozen=True)
class Months:
    """One metric's two months, by slice value ("" for the whole metric): {value: {"previous": row, "value": row}}.

    `blank` counts the slice values the data holds as NULL or empty, which are left out (arbiter A-3).
    """
    metric: Metric
    slice: str
    values: dict
    blank: int = 0


def find_rows(run: Callable, metrics: dict[str, Metric], period: Period, settings: MonitorSettings) -> Found:
    """One request per metric and per allowed slice (D-2), then the rule, the order and the caps (D-4 to D-7)."""
    candidates, new_values, blank = [], 0, 0  # each candidate is (row, its slice value as the data holds it)
    for metric in metrics.values():
        whole = _months(run, metric, "", period)
        whole_previous = whole.values.get("", {}).get("previous")
        for months in [whole] + [_months(run, metric, name, period) for name in metric.slice_by]:
            found, new = _candidates(months, whole_previous, settings)
            candidates += found
            new_values += new
            blank += months.blank
    kept = _kept(candidates, settings)
    return Found([row for row, _ in kept], len(candidates), new_values, [raw for _, raw in kept], blank)


def _months(run: Callable, metric: Metric, slice_name: str, period: Period) -> Months:
    # D-2: no `compare`, so a value with no rows this month is still seen the month before (D-6).
    request = {"metric": metric.name, "from": period.previous_start.isoformat(), "to": period.end.isoformat(),
               "every": "month"}
    if slice_name:
        request["slice_by"] = [slice_name]
    result = run(request)
    if result.warnings:
        # P-10 c: a month the data does not yet hold in full would show a fall that is only late arrivals.
        raise QueryRejected(result.warnings[0])
    if result.truncated:
        # Review CR-1: the rows come ordered by month, so a cut drops the later month's values, and each would be
        # read as a fall to nothing. As dashboard_trends does, a cut result stops the command.
        raise QueryRejected(f"{metric.name} has more rows than max_rows_fetched allows; raise max_rows_fetched "
                            "under [limits] in harness.toml")
    values, blank = {}, set()
    for row in result.rows:
        named = dict(zip(result.columns, row))
        value_of_slice = named[slice_name] if slice_name else ""
        if slice_name and value_of_slice in (None, ""):
            blank.add(value_of_slice)
            continue
        which = "previous" if named["period"] == period.previous_start else "value"
        values.setdefault(value_of_slice, {})[which] = named
    return Months(metric, slice_name, values, len(blank))


def _candidates(months: Months, whole_previous, settings: MonitorSettings) -> tuple[list, int]:
    """The rows of one request that pass the size rule and the threshold, each with its raw slice value, and how
    many values were new."""
    rows, new = [], 0
    for value_of_slice, pair in months.values.items():
        previous = pair.get("previous", {}).get("value")
        value = pair.get("value", {}).get("value")
        if not previous:
            # D-6: no number, or zero, the month before has no percent change; it is only counted.
            if value:
                new += 1
            continue
        if value is None and months.metric.is_ratio:
            # P-10 a: a ratio's value that fell to nothing is carried by its base metrics' rows.
            continue
        share = _share(months, pair["previous"], whole_previous)
        if share is None:
            # The whole metric had no amount the month before (its slices cancel out): no share, so no weight.
            continue
        row = _row(months, value_of_slice, pair, share)
        if _passes(row, months.metric, settings):
            rows.append((row, value_of_slice))
    return rows, new


def _share(months: Months, previous: dict, whole_previous) -> float | None:
    """1 for a whole metric; else the value's amount the month before over the whole metric's (D-4, D-5).

    None when the whole metric has no amount, or zero, the month before: a share of nothing is undefined.
    """
    if not months.slice:
        return 1
    # P-9: a ratio is weighed by the amount it is divided by, which its own request already returns.
    part = "denominator" if months.metric.is_ratio else "value"
    whole = (whole_previous or {}).get(part)
    if not whole:
        return None
    return previous[part] / whole


def _row(months: Months, value_of_slice: str, pair: dict, share) -> Row:
    metric = months.metric
    # Review CR-5: the metric layer may give a Decimal, which the saved file's JSON cannot hold.
    previous, value = float(pair["previous"]["value"]), pair.get("value", {}).get("value")
    value = None if value is None else float(value)
    # A vanished value is a fall to nothing: -100% (D-6).
    change = (value or 0) - previous
    percent_change = 100 * change / previous
    # D-4: a metric in percent moves by points; any other by its percent change.
    size = abs(change) if metric.unit == "percent" else abs(percent_change)
    return Row(metric=metric.name, unit=metric.unit, slice=months.slice, value_of_slice=_cleaned(value_of_slice),
               value=value, previous_value=previous, change=change, percent_change=percent_change,
               share=float(share), weight=size * float(share))


def _cleaned(value_of_slice):
    """P-10 f: printable and cut, so the saved file and the printed line hold plain text; the numbers are kept."""
    if not isinstance(value_of_slice, str):
        return value_of_slice
    printable = "".join(character if character.isprintable() else " " for character in value_of_slice)
    return printable[:MAX_VALUE_CHARACTERS]


def _passes(row: Row, metric: Metric, settings: MonitorSettings) -> bool:
    """The size rule (D-5) and the threshold on the row's own change (D-7); an unchanged value never moved."""
    if row.change == 0:
        # Review CR-13: with a threshold of 0 an unchanged value would pass and be asked about as a "fall".
        return False
    if row.slice and 100 * row.share < settings.min_share_percent:
        return False
    if metric.unit == "percent":
        return abs(row.change) >= settings.threshold_points
    return abs(row.percent_change) >= settings.threshold_percent


def _kept(candidates: list, settings: MonitorSettings) -> list:
    """Heaviest first; at most `rows_per_metric` per metric and `max_rows` in all (D-7). Pairs of (row, raw value)."""
    kept, per_metric = [], {}
    # sorted() keeps equal weights in metrics.toml order, so the cut is the same on every run.
    for row, raw in sorted(candidates, key=lambda candidate: -candidate[0].weight):
        if len(kept) == settings.max_rows:
            break
        if per_metric.get(row.metric, 0) < settings.rows_per_metric:
            per_metric[row.metric] = per_metric.get(row.metric, 0) + 1
            kept.append((row, raw))
    return kept
