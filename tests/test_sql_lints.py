"""sql-lints T-001: the two SQL lints decide from DuckDB's parsed query, not its text.

These tests use the curated table names and never the `warehouse_tables` fixture (plan P-8).
"""

import json
from datetime import date
from pathlib import Path

import duckdb
import pytest

from harness import checks, sql_tree
from harness.catalog import TABLES
from harness.metric_query import build_sql
from harness.metrics import load_metrics
from harness.sql_runner import connect
from harness.tools import Toolbox
from tests.legacy_metric_sql import PROJECT_METRICS

MAY_14 = date(2026, 5, 14)
README = Path(__file__).resolve().parents[1] / "README.md"

# Today's two sentences in full (P-7); the existing tests check only fragments of them.
STATUS_WARNING = ("fact_orders.status is never filtered. status is 'completed' or 'cancelled'. "
                  "Only 'completed' counts for revenue. "
                  "net_amount = gross_amount - refunded_amount, already summed per order.")
FAN_OUT_WARNING = ("Possible fan-out: fact_order_lines (one row per order line (an order has 1-4 lines)) and "
                   "fact_refunds (one row per refund (at most one per order)) in one query. "
                   "Aggregate each to the same grain before joining, or use query_metric.")

# The six cases of the spec (section 3).
C1 = "SELECT SUM(quantity) AS fact_refunds FROM fact_order_lines"
C2 = "SELECT 'fact_orders' AS source, COUNT(*) FROM dim_customer"
C3 = ("SELECT SUM(l.revenue) - SUM(r.refunded) FROM "
      "(SELECT order_id, SUM(line_revenue) AS revenue FROM fact_order_lines "
      "WHERE status = 'completed' GROUP BY order_id) AS l "
      "LEFT JOIN (SELECT order_id, SUM(amount) AS refunded FROM fact_refunds GROUP BY order_id) AS r "
      "USING (order_id)")
C5 = "SELECT COUNT(*) FROM fact_orders -- status not filtered"
C6 = "SELECT status, order_id FROM fact_orders"
C7 = ("SELECT a.revenue, a.refunded, b.customers FROM "
      "(SELECT SUM(l.line_revenue) AS revenue, SUM(r.amount) AS refunded "
      "FROM fact_order_lines l JOIN fact_refunds r USING (order_id)) AS a "
      "CROSS JOIN (SELECT COUNT(*) AS customers FROM dim_customer) AS b")
BOTH = ("SELECT SUM(l.line_revenue) - SUM(r.amount) FROM fact_orders o "
        "JOIN fact_order_lines l USING (order_id) LEFT JOIN fact_refunds r USING (order_id)")
PAIR = {"fact_order_lines", "fact_refunds"}


def tree_without_statements(sql):
    return {"error": False}


# ---- The readers (harness/sql_tree.py) ----

# TC-001 (R-001, D-4)
def test_tables_read_are_the_tables_in_from_and_join_at_any_depth():
    assert sql_tree.tables_read(sql_tree.read(C1)) == {"fact_order_lines"}
    assert sql_tree.tables_read(sql_tree.read(C2)) == {"dim_customer"}
    nested = ("WITH recent AS (SELECT * FROM Fact_Orders) "
              "SELECT * FROM recent JOIN (SELECT customer_id FROM main.DIM_CUSTOMER) AS c USING (customer_id)")
    assert sql_tree.tables_read(sql_tree.read(nested)) == {"fact_orders", "dim_customer", "recent"}


# TC-002 (R-002, D-5)
@pytest.mark.parametrize("sql", [
    "SELECT COUNT(*) FROM fact_orders WHERE Status = 'completed'",
    "SELECT status, COUNT(*) FROM fact_orders GROUP BY status HAVING status = 'completed'",
    "SELECT 1 FROM fact_orders o JOIN dim_customer c ON c.customer_id = o.customer_id AND o.status = 'completed'",
    "SELECT 1 FROM fact_orders JOIN fact_order_lines USING (order_id, status)",
    "SELECT * FROM (SELECT * FROM (SELECT order_id FROM fact_orders WHERE status = 'completed') AS a) AS b",
])
def test_condition_columns_finds_a_column_in_where_having_on_and_using(sql):
    assert "status" in sql_tree.condition_columns(sql_tree.read(sql))


@pytest.mark.parametrize("sql", [
    "SELECT status FROM fact_orders WHERE order_id > 0",
    "SELECT COUNT(*) FILTER (WHERE status = 'completed') FROM fact_orders",
    "SELECT SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) FROM fact_orders",
    "SELECT COUNT(*) FROM fact_orders o WHERE o.order_id IN (SELECT status FROM dim_customer)",
    "SELECT COUNT(*) FROM fact_orders o JOIN dim_customer c ON c.customer_id = (SELECT max(status) FROM dim_product)",
    "SELECT COUNT(*) FROM fact_orders GROUP BY region HAVING COUNT(*) > (SELECT status FROM dim_customer ORDER BY status)",
])
def test_condition_columns_ignores_the_select_list_filter_and_case(sql):
    assert "status" not in sql_tree.condition_columns(sql_tree.read(sql))


# TC-003 (R-003, D-6)
@pytest.mark.parametrize("sql", [
    "SELECT 1 FROM fact_order_lines l JOIN fact_refunds r USING (order_id)",
    "SELECT 1 FROM fact_order_lines l, fact_refunds r WHERE l.order_id = r.order_id",
    "SELECT 1 FROM Fact_Order_Lines l JOIN dim_product p USING (product_id) LEFT JOIN FACT_REFUNDS r USING (order_id)",
    # Review finding 4: one of the pair sits in a join nested on the right side.
    "SELECT 1 FROM fact_order_lines l JOIN (dim_customer c JOIN fact_refunds r ON true) ON true",
])
def test_direct_joins_gives_one_set_holding_the_pair(sql):
    holding = [joined for joined in sql_tree.direct_joins(sql_tree.read(sql)) if PAIR <= joined]
    assert len(holding) == 1


# Review finding 4: the whole pair nested on a join's right side. Both the inner and the outer join hold it.
def test_direct_joins_finds_the_pair_nested_on_the_right_side_of_a_join():
    sql = "SELECT 1 FROM dim_customer c JOIN (fact_order_lines l JOIN fact_refunds r USING (order_id)) ON true"
    holding = [joined for joined in sql_tree.direct_joins(sql_tree.read(sql)) if PAIR <= joined]
    assert len(holding) == 2
    assert checks.lint_sql(sql) == [FAN_OUT_WARNING]


def test_direct_joins_does_not_look_inside_joined_subqueries():
    joins = sql_tree.direct_joins(sql_tree.read(C3))
    assert not any(PAIR <= joined for joined in joins)
    assert sql_tree.direct_joins(sql_tree.read(C1)) == []


# TC-004 (D-2, D-3)
def test_read_parses_without_running_and_takes_the_sql_as_a_value():
    quoted = """SELECT 'it''s; "quoted"' AS note FROM no_such_table WHERE x = ';'"""
    assert sql_tree.tables_read(sql_tree.read(quoted)) == {"no_such_table"}


# TC-005 (R-007, D-7)
def test_read_raises_unreadable_sql_with_duckdbs_message_for_broken_sql():
    with pytest.raises(sql_tree.UnreadableSql, match='syntax error at or near "SELEC"'):
        sql_tree.read("SELEC 1")


def test_read_raises_unreadable_sql_for_a_tree_without_statements(monkeypatch):
    monkeypatch.setattr(sql_tree, "_parse", tree_without_statements)
    with pytest.raises(sql_tree.UnreadableSql, match="unexpected parse tree"):
        sql_tree.read("SELECT 1")


def test_read_raises_unreadable_sql_when_duckdb_itself_fails(monkeypatch):
    def failing(sql):
        raise duckdb.Error("parser is unavailable")
    monkeypatch.setattr(sql_tree, "_parse", failing)
    with pytest.raises(sql_tree.UnreadableSql, match="parser is unavailable"):
        sql_tree.read("SELECT 1")


def test_a_table_node_without_a_name_is_unreadable():
    tree = {"error": False, "statements": [{"node": {"type": "BASE_TABLE"}}]}
    with pytest.raises(sql_tree.UnreadableSql, match="unexpected parse tree"):
        sql_tree.tables_read(tree)


# ---- The six cases (R-006), each with what the text version returned ----

# TC-006. Text version: fan-out warning, because the alias is spelled like a table.
def test_c1_an_alias_named_like_a_table_is_not_a_table():
    assert checks.lint_sql(C1) == []


# TC-007. Text version: status warning, because the string holds a table's name.
def test_c2_a_table_name_in_a_string_is_not_a_table():
    assert checks.lint_sql(C2) == []


# TC-008. Text version: fan-out warning, because both names appear somewhere in the text.
def test_c3_tables_summed_before_joining_are_not_a_fan_out():
    assert checks.lint_sql(C3) == []


# TC-009. Text version: no warning, because the comment holds the word "status".
def test_c5_status_in_a_comment_is_not_a_filter():
    assert checks.lint_sql(C5) == [STATUS_WARNING]


# TC-010. Text version: no warning, because the select list holds the word "status".
def test_c6_status_in_the_select_list_is_not_a_filter():
    assert checks.lint_sql(C6) == [STATUS_WARNING]


# TC-011. Text version: fan-out warning, already right; it must stay right.
def test_c7_a_direct_join_inside_a_subquery_is_a_fan_out():
    assert checks.lint_sql(C7) == [FAN_OUT_WARNING]


# ---- lint_sql ----

# TC-012 (R-002)
@pytest.mark.parametrize("sql", [
    "SELECT SUM(net_amount) FROM fact_orders WHERE status = 'completed'",
    "SELECT status, COUNT(*) FROM fact_orders GROUP BY status HAVING status = 'cancelled'",
    "SELECT COUNT(*) FROM fact_orders o JOIN dim_customer c ON c.customer_id = o.customer_id AND o.status = 'completed'",
    "WITH done AS (SELECT * FROM fact_orders WHERE status = 'completed') SELECT COUNT(*) FROM done",
    "SELECT SUM(NET_AMOUNT) FROM FACT_ORDERS WHERE STATUS = 'completed'",
])
def test_a_status_condition_anywhere_in_the_query_gives_no_warning(sql):
    assert checks.lint_sql(sql) == []


def metric_requests():
    base = {"from": "2026-03-01", "to": "2026-04-30"}
    return {
        "plain": base,
        "every": {**base, "every": "month"},
        "compare": {**base, "every": "month", "compare": "previous_period"},
        "slice_by": {**base, "slice_by": ["region"]},
        "where": {**base, "where": {"region": "EMEA"}},
    }


# TC-013 (R-004, D-10): the same SQL the harness runs for query_metric (P-3).
@pytest.mark.parametrize("option", metric_requests())
def test_built_metric_sql_passes_the_lints_except_all_orders(option):
    metrics = load_metrics(PROJECT_METRICS)
    assert len(metrics) == 11
    for name, metric in metrics.items():
        sql, _ = build_sql({"metric": name, **metric_requests()[option]}, metric, metrics)
        # all_orders counts orders of every status by design, so it has no status condition (D-10).
        expected = [STATUS_WARNING] if name == "all_orders" else []
        assert checks.lint_sql(sql) == expected, name


# TC-014 (R-007)
def test_broken_sql_gives_one_skip_warning_and_no_exception():
    assert checks.lint_sql("SELEC 1") == ['SQL lints were skipped: syntax error at or near "SELEC"']


def test_an_unreadable_tree_gives_one_skip_warning_and_no_exception(monkeypatch):
    monkeypatch.setattr(sql_tree, "_parse", tree_without_statements)
    assert checks.lint_sql(BOTH) == ["SQL lints were skipped: unexpected parse tree"]


# Review finding 5 (design, "Unreadable tree"): only UnreadableSql becomes a skip warning, so a bug in a reader fails loudly.
def test_an_unexpected_error_from_a_reader_is_not_turned_into_a_skip_warning(monkeypatch):
    def broken(tree):
        raise KeyError("a bug in the reader")
    monkeypatch.setattr(sql_tree, "tables_read", broken)
    with pytest.raises(KeyError, match="a bug in the reader"):
        checks.lint_sql(C5)


# Review finding 1 (R-002, Q-B): the select list of a subquery inside a condition is not a condition;
# the subquery's own WHERE still is.
def test_a_subquery_select_list_inside_where_is_not_a_filter():
    assert checks.lint_sql(
        "SELECT COUNT(*) FROM fact_orders o WHERE o.order_id IN (SELECT status FROM dim_customer)"
    ) == [STATUS_WARNING]


def test_a_subquery_inside_where_that_filters_status_still_counts():
    assert checks.lint_sql(
        "SELECT COUNT(*) FROM fact_orders "
        "WHERE order_id IN (SELECT order_id FROM fact_orders WHERE status = 'completed')"
    ) == []


# TC-015 (R-005, P-7)
def test_both_warning_sentences_are_todays_text_in_full():
    assert checks.lint_sql("SELECT SUM(net_amount) FROM fact_orders") == [STATUS_WARNING]
    assert checks.lint_sql("SELECT 1 FROM fact_order_lines l JOIN fact_refunds r USING (order_id)") == [FAN_OUT_WARNING]
    assert STATUS_WARNING == f"fact_orders.status is never filtered. {TABLES['fact_orders']['notes']}"


# TC-016 (D-8)
def test_status_warning_comes_before_fan_out_every_time():
    for _ in range(5):
        assert checks.lint_sql(BOTH) == [STATUS_WARNING, FAN_OUT_WARNING]


# TC-017 (F-1, F-2): built as tests/test_agent_as_of.py builds its toolbox (P-8).
def test_run_sql_carries_the_lint_warnings_the_model_reads(curated_lake, limits):
    connection = connect(curated_lake[MAY_14])
    try:
        toolbox = Toolbox(connection, limits, load_metrics(PROJECT_METRICS), MAY_14)
        unfiltered = json.loads(toolbox.run_sql(C5, "count orders").content)
        aliased = json.loads(toolbox.run_sql(C1, "units").content)
    finally:
        connection.close()
    assert unfiltered["warnings"] == [STATUS_WARNING]
    assert aliased["warnings"] == []


# TC-018 (D-9): the other half, no diff in harness/tools.py, is checked by command at the task's end.
def test_checks_no_longer_has_tables_in():
    assert not hasattr(checks, "tables_in")


# TC-019 (R-008, D-12): the README's own section says what the lints read and each known limit.
def test_readme_says_what_the_lints_read_and_what_they_miss():
    readme = README.read_text(encoding="utf-8")
    heading = "## SQL lints: what they read and what they miss\n"
    assert heading in readme
    section = readme.split(heading)[1].split("\n## ")[0]
    for phrase in (
        "parsed query",
        "`harness/sql_tree.py`",
        "**Required filter.**",
        "**Fan-out.**",
        "`SQL lints were skipped: <reason>`",
        "inside any subquery",
        "`COUNT(*) FILTER (WHERE status = ...)`",
        "`CASE WHEN status = ...`",
        "`status` condition on `fact_order_lines`",
        "`UNION` with one unfiltered half",
        "carried through a subquery or `WITH` block",
        "`WITH` block named like a curated view",
        "`QUALIFY status = ...`",
        "`SEMI` or `ANTI` join",
        "`LATERAL` subquery",
    ):
        assert phrase in section, phrase
    verification_row = next(line for line in readme.splitlines() if line.startswith("| Verification |"))
    assert "`harness/sql_tree.py`" in verification_row
