"""Turns a metric request into one parameterised SELECT on the curated file.

Design: .sdlc/metric-layer/technical-design.md D-2, D-11, "Tool contract: query_metric";
security review F-2 (types), F-5 (allow-list and bind). The only text this module puts into
SQL is a name from metrics.toml (checked at load) or from SLICES below; every value the model
sends, and every date, goes in as a `?` parameter (N-2, I-4).
"""

from datetime import date, timedelta

import duckdb

from harness import metric_data
from harness.config import Limits
from harness.lake import LakeError, parse_as_of
from harness.metric_data import show as _show
from harness.metrics import FILTER, MEASURE, Metric
from harness.sql_runner import QueryRejected, QueryResult, run_query
from harness.warehouse import START

FIELDS = ("metric", "from", "to", "slice_by", "where", "every", "compare", "share_of_total")
REQUIRED = ("metric", "from", "to")
PERIODS = ("day", "week", "month", "quarter")
MAX_WHERE_VALUES = 50  # F-2: caps an IN list; approved with the plan (2026-12-10)

# Slice name -> (the dimension it needs, its SQL column). `f` is the metric's fact view.
SLICES = {
    "region": ("customer", "c.region"),
    "country": ("customer", "c.country"),
    "segment": ("customer", "c.segment"),
    "channel": ("fact", "f.channel"),
    "category": ("product", "p.category"),
}
JOINS = {
    "customer": "JOIN dim_customer AS c ON c.customer_id = f.customer_id",
    "product": "JOIN dim_product AS p ON p.product_id = f.product_id",
}


# limit: five parameters, the signature the approved design names (technical-design.md, Backend table).
def run_metric(con: duckdb.DuckDBPyConnection, request, metrics: dict[str, Metric], as_of: date,
               limits: Limits) -> QueryResult:
    """Check the request, then run its SQL under the usual timeout and row cap; QueryRejected otherwise."""
    problem = check_request(request, metrics, as_of)
    if problem:
        raise QueryRejected(problem)
    metric = metrics[request["metric"]]
    # Issues 0002, 0003: the names are allowed; now ask the curated file whether it holds what they point at.
    late, incomplete = metric_data.arrival_gap(con, request, metric, metrics)
    problem = metric_data.value_problem(con, request.get("where", {})) or late
    if problem:
        raise QueryRejected(problem)
    sql, params = build_sql(request, metric, metrics)
    result = run_query(con, sql, limits, params)
    result.warnings = [incomplete] if incomplete else []
    return result


def check_request(request, metrics: dict[str, Metric], as_of: date) -> str:
    """The first problem with the request as one line naming what is allowed, or "" when it is fine."""
    if not isinstance(request, dict):
        return "A metric request must be an object."
    return (_field_problem(request) or _type_problem(request) or _name_problem(request, metrics)
            or _date_problem(request, as_of) or _option_problem(request, metrics[request["metric"]]))


def build_sql(request: dict, metric: Metric, metrics: dict[str, Metric] | None = None) -> tuple[str, list]:
    """One SELECT and its parameters for a checked request; a ratio needs `metrics` for its parts."""
    every, slices = request.get("every"), request.get("slice_by", [])
    keys = (["period"] if every else []) + slices
    start = _day(request["from"])
    if request.get("compare"):
        # D-3: start one period early so the first asked-for period has a previous value.
        start = _period_start(start - timedelta(days=1), every)
    if metric.is_ratio:
        body, params = _ratio_sql(request, metric, metrics or {}, start)
        columns = ["value", "numerator", "denominator"]
    else:
        body, params = _part_sql(request, metric, start)
        columns = ["value"]
    selected = keys + columns + _extra_columns(request, keys)
    sql = f"WITH body AS ({body}) SELECT {', '.join(selected)} FROM ({_window_sql(request, keys)}) AS shaped"
    if request.get("compare"):
        sql += " WHERE period >= ?"
        params.append(_day(request["from"]))
    return sql + (f" ORDER BY {', '.join(keys)}" if keys else ""), params


def _part_sql(request: dict, metric: Metric, start: date) -> tuple[str, list]:
    """One base metric grouped by period and slices."""
    every, slices = request.get("every"), request.get("slice_by", [])
    conditions, params = _conditions(request, metric, start)
    dimensions = sorted({SLICES[name][0] for name in [*slices, *request.get("where", {})]} - {"fact"})
    period = [f"date_trunc('{every}', f.{metric.time})::DATE AS period"] if every else []
    selected = period + [f"{SLICES[name][1]} AS {name}" for name in slices] + [f"{_measure(metric)} AS value"]
    positions = ", ".join(str(position) for position in range(1, len(selected)))
    grouped = f" GROUP BY {positions}" if positions else ""
    # HAVING keeps an empty selection at zero rows instead of one row of NULL (GD-009).
    sql = (f"SELECT {', '.join(selected)} FROM {metric.table} AS f "
           + "".join(f"{JOINS[dimension]} " for dimension in dimensions)
           + f"WHERE {' AND '.join(conditions)}{grouped} HAVING COUNT(*) > 0")
    return sql, params


def _ratio_sql(request: dict, metric: Metric, metrics: dict[str, Metric], start: date) -> tuple[str, list]:
    # D-3: a ratio is its parts, each grouped alike; a missing numerator group counts as zero.
    top, top_params = _part_sql(request, metrics[metric.numerator], start)
    bottom, bottom_params = _part_sql(request, metrics[metric.denominator], start)
    keys = (["period"] if request.get("every") else []) + request.get("slice_by", [])
    joined = f"USING ({', '.join(keys)})" if keys else "ON TRUE"
    scale = "100.0 * " if metric.unit == "percent" else ""
    sql = (f"SELECT {''.join(f'd.{key}, ' for key in keys)}"
           f"CASE WHEN d.value = 0 THEN NULL ELSE {scale}COALESCE(n.value, 0) / d.value END AS value, "
           "COALESCE(n.value, 0) AS numerator, d.value AS denominator "
           f"FROM ({bottom}) AS d LEFT JOIN ({top}) AS n {joined}")
    return sql, bottom_params + top_params


def _window_sql(request: dict, keys: list) -> str:
    """compare and share_of_total over the grouped body, before the early period is dropped."""
    added = []
    if request.get("compare"):
        slices = request.get("slice_by", [])
        window = (f"PARTITION BY {', '.join(slices)} " if slices else "") + "ORDER BY period"
        # Only the period exactly one before counts as previous; a gap gives null (arbiter P-2, edge).
        added.append(f"CASE WHEN LAG(period) OVER ({window}) = period - INTERVAL 1 {request['every']} "
                     f"THEN LAG(value) OVER ({window}) END AS previous_value")
    if request.get("share_of_total"):
        total = "PARTITION BY period" if "period" in keys else ""
        added.append(f"100.0 * value / SUM(value) OVER ({total}) AS share_of_total")
    return f"SELECT *{''.join(', ' + column for column in added)} FROM body"


def _extra_columns(request: dict, keys: list) -> list:
    columns = []
    if request.get("compare"):
        columns += ["previous_value", "value - previous_value AS change",
                    "100.0 * (value - previous_value) / NULLIF(previous_value, 0) AS percent_change"]
    if request.get("share_of_total"):
        columns.append("share_of_total")
    return columns


def _conditions(request: dict, metric: Metric, start: date) -> tuple[list, list]:
    conditions, params = [f"f.{metric.time} BETWEEN ? AND ?"], [start, _day(request["to"])]
    if metric.filter:
        column, value = FILTER.fullmatch(metric.filter).groups()
        conditions.append(f"f.{column} = ?")
        params.append(value)
    for key, value in request.get("where", {}).items():
        values = [value] if isinstance(value, str) else value
        conditions.append(f"{SLICES[key][1]} IN ({', '.join('?' for _ in values)})")
        params.extend(values)
    return conditions, params


def _measure(metric: Metric) -> str:
    found = MEASURE.fullmatch(metric.measure)
    if found.group(1):
        return f"SUM(f.{found.group(1)})"
    if found.group(2):
        return f"COUNT(DISTINCT f.{found.group(2)})"
    return "COUNT(*)"


def _field_problem(request: dict) -> str:
    unknown = [name for name in request if name not in FIELDS]
    if unknown:
        return f"Unknown field: {_show(unknown[0], quoted=False)}. Fields: {', '.join(FIELDS)}."
    missing = [name for name in REQUIRED if name not in request]
    return f"Missing field: {missing[0]}." if missing else ""


def _type_problem(request: dict) -> str:
    for name in ("metric", "every", "compare"):
        if name in request and not isinstance(request[name], str):
            return f"{name} must be a string."
    for name in ("from", "to"):
        if not isinstance(request[name], str):
            return f"{name} must be a string date, YYYY-MM-DD."
    slices = request.get("slice_by", [])
    if not _is_string_list(slices) or len(set(slices)) != len(slices):
        return "slice_by must be a list of unique strings."
    if "share_of_total" in request and type(request["share_of_total"]) is not bool:
        return "share_of_total must be true or false."
    return _where_type_problem(request.get("where", {}))


def _where_type_problem(where) -> str:
    if not isinstance(where, dict):
        return "where must be an object of slice names to values."
    for key, value in where.items():
        if isinstance(value, str):
            continue
        if not _is_string_list(value) or not 1 <= len(value) <= MAX_WHERE_VALUES:
            return (f"where value for {_show(key)} must be a string "
                    f"or a list of 1 to {MAX_WHERE_VALUES} strings.")
    return ""


def _name_problem(request: dict, metrics: dict[str, Metric]) -> str:
    metric = metrics.get(request["metric"])
    if metric is None:
        return f"No metric {_show(request['metric'])}. Metrics: {', '.join(metrics)}."
    for name in [*request.get("slice_by", []), *request.get("where", {})]:
        if name not in metric.slice_by:
            return (f"{metric.name} cannot be sliced by {_show(name)}. "
                    f"Allowed: {', '.join(metric.slice_by)}.")
    return ""


def _date_problem(request: dict, as_of: date) -> str:
    for text in (request["from"], request["to"]):
        if _day(text) is None:
            return f"{_show(text)} is not a date; use YYYY-MM-DD."
    start, end = _day(request["from"]), _day(request["to"])
    if start < START:
        return f"from {start} is before the first day of data, {START}."
    if end > as_of:
        return f"to {end} is after the as-of date {as_of}; the data stops there."
    if start > end:
        return f"from {start} is after to {end}."
    return ""


def _option_problem(request: dict, metric: Metric) -> str:
    every, compare = request.get("every"), request.get("compare")
    if every is not None and every not in PERIODS:
        return f"every must be one of {', '.join(PERIODS)}; got {_show(every)}."
    if compare is not None and compare != "previous":
        return f"compare must be 'previous'; got {_show(compare)}."
    if compare is not None and every is None:
        return f"compare needs every (one of {', '.join(PERIODS)})."
    if request.get("share_of_total") and metric.is_ratio:
        return f"share_of_total does not apply to the ratio {metric.name}."
    return _boundary_problem(every, _day(request["from"]), _day(request["to"])) if every else ""


def _boundary_problem(every: str, start: date, end: date) -> str:
    # D-2: with every, the range must hold whole periods; name the nearest boundaries.
    first, last = _period_start(start, every), _period_end(end, every)
    if (start, end) == (first, last):
        return ""
    return f"with every={every}, from must start a {every} ({first}) and to must end one ({last})."


def _period_start(day: date, every: str) -> date:
    if every == "week":
        return day - timedelta(days=day.weekday())
    if every == "month":
        return day.replace(day=1)
    if every == "quarter":
        return date(day.year, 3 * ((day.month - 1) // 3) + 1, 1)
    return day


def _period_end(day: date, every: str) -> date:
    start = _period_start(day, every)
    if every == "week":
        return start + timedelta(days=6)
    if every in ("month", "quarter"):
        months = start.month - 1 + (1 if every == "month" else 3)
        return date(start.year + months // 12, months % 12 + 1, 1) - timedelta(days=1)
    return day


def _day(text: str) -> date | None:
    """A date by lake.parse_as_of's strict round trip; days before the data parse too, for a clear message."""
    try:
        return parse_as_of(text)
    except LakeError:
        pass
    try:
        early = date.fromisoformat(text)
    except ValueError:
        return None
    return early if early.isoformat() == text else None


def _is_string_list(value) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)
