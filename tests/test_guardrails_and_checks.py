import json
from dataclasses import replace

import duckdb
import pytest

from harness import checks
from harness.sql_runner import QueryRejected, QueryResult, run_query
from tests.conftest import warehouse_toolbox
from tests.legacy_metric_sql import METRICS

# These tests pin the warehouse's lints and tools through the test-only table map (D-9).
pytestmark = pytest.mark.usefixtures("warehouse_tables")


@pytest.mark.parametrize("sql", [
    "DELETE FROM orders",
    "SELECT 1; SELECT 2",
    "DROP TABLE orders",
    "SELEC oops",
])
def test_only_single_select_runs(con, limits, sql):
    with pytest.raises(QueryRejected):
        run_query(con, sql, limits)


def test_connection_itself_is_read_only(con):
    # Even if the statement check were bypassed, the database refuses writes.
    with pytest.raises(duckdb.Error):
        con.execute("DELETE FROM orders")


def test_slow_query_is_stopped(con, limits):
    slow = "SELECT COUNT(*) FROM range(100000000) a, range(100000) b"
    with pytest.raises(QueryRejected, match="stopped"):
        run_query(con, slow, replace(limits, query_timeout_seconds=0.2))


def test_rows_are_capped(con, limits):
    result = run_query(con, "SELECT * FROM order_lines", limits)
    assert result.truncated and len(result.rows) == limits.max_rows_fetched


def test_lint_flags_missing_status_filter_and_fan_out():
    sql = "SELECT SUM(l.quantity * l.unit_price) - SUM(r.amount) FROM orders o JOIN order_lines l USING (order_id) LEFT JOIN refunds r USING (order_id)"
    warnings = checks.lint_sql(sql)
    assert any("status is never filtered" in w for w in warnings)
    assert any("fan-out" in w for w in warnings)


def test_lint_trusts_wrapped_metric_sql():
    sql = f"SELECT region, SUM(net_revenue) FROM ({METRICS['net_revenue']['sql']}) GROUP BY region"
    assert checks.lint_sql(sql) == []


def test_evidence_matches_within_tolerance():
    result = QueryResult("x", ["v"], [(1000.0,)], False, 0.0)
    assert checks.find_evidence(1004.0, [result])
    assert not checks.find_evidence(1100.0, [result])


def test_evidence_counts_decimal_results(con, limits):
    # DuckDB returns DECIMAL (e.g. from ROUND or a cast) as decimal.Decimal, not float.
    result = run_query(con, "SELECT CAST(1234.56 AS DECIMAL(10, 2)) AS total, TRUE AS flag", limits)
    assert checks.numbers_in(result) == [1234.56]
    assert checks.find_evidence(1234.56, [result])
    assert not checks.find_evidence(1.0, [result])


def test_run_sql_result_is_a_preview_with_warnings(con, limits):
    toolbox = warehouse_toolbox(con, limits)
    outcome = toolbox.run_sql("SELECT order_id FROM orders", "all orders")
    payload = json.loads(outcome.content)
    assert payload["query_id"] == "q1"
    assert len(payload["preview"]) == limits.preview_rows
    assert payload["truncated"] is True
    assert any("status" in w for w in payload["warnings"])


def test_bad_tool_arguments_are_reported(con, limits):
    outcome = warehouse_toolbox(con, limits).call("run_sql", {"query": "SELECT 1"})
    assert outcome.is_error and "missing ['sql', 'purpose']" in outcome.content
