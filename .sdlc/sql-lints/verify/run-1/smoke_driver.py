"""Smoke-flow helper for verify run-1 of sql-lints (plan P-5). Not a test and not production code.

Calls the real `checks.lint_sql`, `metric_query.build_sql` and `Toolbox.run_sql`. No model is called.
Usage, from the worktree root:

    PYTHONPATH=. python smoke_driver.py cases
    PYTHONPATH=. python smoke_driver.py metrics
    PYTHONPATH=. python smoke_driver.py broken
    PYTHONPATH=. python smoke_driver.py toolbox CURATED_FILE
    PYTHONPATH=. python smoke_driver.py sentences
"""

import json
import sys
from datetime import date
from pathlib import Path

from harness import checks
from harness.config import Limits
from harness.metric_query import build_sql, check_request
from harness.metrics import load_metrics
from harness.sql_runner import connect
from harness.tools import Toolbox

MAY_14 = date(2026, 5, 14)
STATUS = "fact_orders.status is never filtered."
FAN_OUT = "Possible fan-out: fact_order_lines"

# The six cases of feature-spec.md section 3, with the curated table names, and the "Required" column.
CASES = {
    "C-1": ("SELECT SUM(quantity) AS fact_refunds FROM fact_order_lines", "none"),
    "C-2": ("SELECT 'fact_orders' AS source, COUNT(*) FROM dim_customer", "none"),
    "C-3": ("SELECT SUM(l.revenue) - SUM(r.refunded) FROM "
            "(SELECT order_id, SUM(line_revenue) AS revenue FROM fact_order_lines "
            "WHERE status = 'completed' GROUP BY order_id) AS l "
            "LEFT JOIN (SELECT order_id, SUM(amount) AS refunded FROM fact_refunds GROUP BY order_id) AS r "
            "USING (order_id)", "none"),
    "C-5": ("SELECT COUNT(*) FROM fact_orders -- status not filtered", "status"),
    "C-6": ("SELECT status, order_id FROM fact_orders", "status"),
    "C-7": ("SELECT a.revenue, a.refunded, b.customers FROM "
            "(SELECT SUM(l.line_revenue) AS revenue, SUM(r.amount) AS refunded "
            "FROM fact_order_lines l JOIN fact_refunds r USING (order_id)) AS a "
            "CROSS JOIN (SELECT COUNT(*) AS customers FROM dim_customer) AS b", "fan-out"),
}
BROKEN = ["SELEC 1", "SELECT FROM WHERE", "SELECT (1"]
# Not broken SQL: text with no statement parses to an empty tree. Shown, not judged (see the report).
EMPTY = ["", "-- only a comment"]


def kind(warnings: list) -> str:
    """The warnings as the spec's table names them: none, status, fan-out, or the text itself."""
    names = []
    for warning in warnings:
        if warning.startswith(STATUS):
            names.append("status")
        elif warning.startswith(FAN_OUT):
            names.append("fan-out")
        else:
            names.append(repr(warning))
    return " + ".join(names) or "none"


def show_cases() -> int:
    wrong = 0
    for name, (sql, required) in CASES.items():
        warnings = checks.lint_sql(sql)
        held = kind(warnings) == required
        wrong += not held
        print(f"{name}  required: {required:8} got: {kind(warnings):8} {'HELD' if held else 'WRONG'}")
        print(f"     sql: {sql}")
        for warning in warnings:
            print(f"     warning: {warning}")
    print(f"{len(CASES) - wrong} of {len(CASES)} cases as required")
    return 1 if wrong else 0


def metric_requests(metric) -> dict:
    """Plain and one request per option; the slice is `region` when the metric allows it, else its first slice."""
    base = {"metric": metric.name, "from": "2026-03-01", "to": "2026-04-30"}
    name = "region" if "region" in metric.slice_by else metric.slice_by[0]
    value = "EMEA" if name == "region" else "x"
    return {
        "plain": base,
        "every": {**base, "every": "month"},
        "compare": {**base, "every": "month", "compare": "previous"},
        "slice_by": {**base, "slice_by": [name]},
        "where": {**base, "where": {name: value}},
    }


def show_metrics() -> int:
    metrics = load_metrics(Path("metrics.toml"))
    wrong = 0
    for name, metric in metrics.items():
        required = "status" if name == "all_orders" else "none"
        got = {}
        for option, request in metric_requests(metric).items():
            problem = check_request(request, metrics, MAY_14)
            if problem:
                got[option] = f"REQUEST REFUSED: {problem}"
                continue
            sql, _ = build_sql(request, metric, metrics)
            warnings = checks.lint_sql(sql)
            # all_orders must give exactly the one status warning (R-004).
            got[option] = kind(warnings) if len(warnings) <= 1 else f"{len(warnings)} warnings: {warnings}"
        held = all(result == required for result in got.values())
        wrong += not held
        print(f"{name:20} required: {required:7} {'HELD' if held else 'WRONG'}  "
              + "  ".join(f"{option}={result}" for option, result in got.items()))
    print(f"{len(metrics)} metrics, {len(metrics) - wrong} as required")
    sql, _ = build_sql(metric_requests(metrics["all_orders"])["plain"], metrics["all_orders"], metrics)
    print(f"all_orders plain SQL: {sql}")
    print(f"all_orders warnings: {checks.lint_sql(sql)}")
    return 1 if wrong else 0


def show_broken() -> int:
    wrong = 0
    for sql in BROKEN:
        warnings = checks.lint_sql(sql)  # an exception here ends the step with a traceback: a failure
        held = len(warnings) == 1 and warnings[0].startswith("SQL lints were skipped: ")
        wrong += not held
        print(f"{sql!r:22} -> {warnings} {'HELD' if held else 'WRONG'}")
    for sql in EMPTY:
        print(f"observed, not judged: {sql!r:22} -> {checks.lint_sql(sql)}")
    return 1 if wrong else 0


def show_toolbox(curated_file: Path) -> int:
    """run_sql as the model calls it; the toolbox is built as tests/test_agent_as_of.py builds it."""
    limits = Limits(max_steps=8, max_tool_errors=3, max_submit_attempts=2,
                    query_timeout_seconds=2, max_rows_fetched=100, preview_rows=5)
    connection = connect(curated_file)
    wrong = 0
    try:
        toolbox = Toolbox(connection, limits, load_metrics(Path("metrics.toml")), MAY_14)
        for name, purpose in (("C-5", "count orders"), ("C-1", "units"), ("C-7", "revenue and refunds")):
            sql, required = CASES[name]
            outcome = toolbox.call("run_sql", {"sql": sql, "purpose": purpose})
            body = json.loads(outcome.content)
            lint = [w for w in body["warnings"] if w.startswith((STATUS, FAN_OUT, "SQL lints were skipped"))]
            held = not outcome.is_error and kind(lint) == required
            wrong += not held
            print(f"{name}  required lint warning: {required}  got: {kind(lint)}  {'HELD' if held else 'WRONG'}")
            print(f"     the result the model reads: {outcome.content}")
        for sql in EMPTY:
            outcome = toolbox.call("run_sql", {"sql": sql, "purpose": "nothing"})
            print(f"observed, not judged: run_sql({sql!r}) -> is_error={outcome.is_error}: {outcome.content}")
    finally:
        connection.close()
    return 1 if wrong else 0


def show_sentences() -> int:
    """Both sentences as this checkout's lint_sql returns them; run on main's code too and compared by the script."""
    print(checks.lint_sql("SELECT SUM(net_amount) FROM fact_orders")[0])
    print(checks.lint_sql("SELECT 1 FROM fact_order_lines l JOIN fact_refunds r USING (order_id)")[0])
    return 0


if __name__ == "__main__":
    command = sys.argv[1]
    if command == "toolbox":
        sys.exit(show_toolbox(Path(sys.argv[2])))
    sys.exit({"cases": show_cases, "metrics": show_metrics, "broken": show_broken,
              "sentences": show_sentences}[command]())
