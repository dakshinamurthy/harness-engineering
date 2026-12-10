"""A metric request gives a single figure from the curated file, safely (metric-layer T-001).

TC-002, TC-003, TC-010..TC-014, TC-SEC-04, TC-SEC-07; golden GD-001, GD-004, GD-006, GD-008, GD-009.
Expected figures come from golden-data.md or from SQL written by hand here, never from build_sql.
"""

from datetime import date
from pathlib import Path

import pytest

from harness.config import Limits
from harness.metric_query import SLICES, build_sql, check_request, run_metric
from harness.metrics import ALLOWED_SLICES, load_metrics
from harness.sql_runner import QueryRejected, connect, run_query

METRICS = load_metrics(Path(__file__).resolve().parents[1] / "metrics.toml")
MAY_14 = date(2026, 5, 14)
APRIL_30 = date(2026, 4, 30)
MARCH = {"from": "2026-03-01", "to": "2026-03-31"}


@pytest.fixture
def curated(curated_lake):
    """A read-only connection per as-of date, as the agent opens them."""
    opened = {}

    def open_for(day: date):
        if day not in opened:
            opened[day] = connect(curated_lake[day])
        return opened[day]

    yield open_for
    for connection in opened.values():
        connection.close()


def figure(curated, request: dict, as_of: date = MAY_14, limits=None):
    result = run_metric(curated(as_of), request, METRICS, as_of, limits or Limits())
    return result


def by_hand(curated, sql: str, as_of: date = MAY_14) -> list:
    return curated(as_of).execute(sql).fetchall()


class NoQueries:
    """Stands in for a connection; any attempt to run SQL fails the test."""

    def execute(self, *arguments):
        raise AssertionError("a query ran for a refused request")

    def interrupt(self):
        raise AssertionError("a query ran for a refused request")


def refused(request: dict, as_of: date = MAY_14) -> str:
    problem = check_request(request, METRICS, as_of)
    with pytest.raises(QueryRejected) as caught:
        run_metric(NoQueries(), request, METRICS, as_of, Limits())
    assert str(caught.value) == problem
    assert problem and "\n" not in problem
    return problem


# TC-010 / GD-001, TC-011 / GD-004, TC-012 / GD-006

def test_emea_march_net_revenue_as_of_may_14(curated):
    result = figure(curated, {"metric": "net_revenue", "where": {"region": "EMEA"}, **MARCH})
    assert result.columns == ["value"]
    assert [(round(float(result.rows[0][0]), 2))] == [399970.56]


def test_completed_orders_in_january(curated):
    result = figure(curated, {"metric": "completed_orders", "from": "2026-01-01", "to": "2026-01-31"})
    assert result.rows == [(568,)]


def test_march_net_revenue_as_of_april_30(curated):
    result = figure(curated, {"metric": "net_revenue", **MARCH}, APRIL_30)
    assert round(float(result.rows[0][0]), 2) == 816112.09


# TC-013: the 8 non-ratio metrics against hand-written SQL on the same file

ORDERS_MARCH = "FROM fact_orders WHERE order_date BETWEEN DATE '2026-03-01' AND DATE '2026-03-31'"
BY_HAND = {
    "net_revenue": f"SELECT SUM(net_amount) {ORDERS_MARCH} AND status = 'completed'",
    "gross_revenue": f"SELECT SUM(gross_amount) {ORDERS_MARCH} AND status = 'completed'",
    "refund_amount": f"SELECT SUM(refunded_amount) {ORDERS_MARCH} AND status = 'completed'",
    "completed_orders": f"SELECT COUNT(*) {ORDERS_MARCH} AND status = 'completed'",
    "cancelled_orders": f"SELECT COUNT(*) {ORDERS_MARCH} AND status = 'cancelled'",
    "all_orders": f"SELECT COUNT(*) {ORDERS_MARCH}",
    "active_customers": f"SELECT COUNT(DISTINCT customer_id) {ORDERS_MARCH} AND status = 'completed'",
    "units_sold": ("SELECT SUM(l.quantity) FROM fact_order_lines l JOIN fact_orders o USING (order_id) "
                   "WHERE o.order_date BETWEEN DATE '2026-03-01' AND DATE '2026-03-31' AND o.status = 'completed'"),
}


@pytest.mark.parametrize("name", list(BY_HAND))
def test_each_base_metric_equals_hand_written_sql(curated, name):
    result = figure(curated, {"metric": name, **MARCH})
    assert result.rows == by_hand(curated, BY_HAND[name])
    assert result.rows[0][0] > 0


def test_net_revenue_by_region_equals_hand_written_sql(curated):
    result = figure(curated, {"metric": "net_revenue", "slice_by": ["region"], **MARCH})
    expected = by_hand(curated, "SELECT c.region, SUM(o.net_amount) FROM fact_orders o "
                                "JOIN dim_customer c USING (customer_id) WHERE o.status = 'completed' "
                                "AND o.order_date BETWEEN DATE '2026-03-01' AND DATE '2026-03-31' "
                                "GROUP BY 1 ORDER BY 1")
    assert result.columns == ["region", "value"]
    assert result.rows == expected


def test_units_sold_by_category_equals_hand_written_sql(curated):
    result = figure(curated, {"metric": "units_sold", "slice_by": ["category"], **MARCH})
    expected = by_hand(curated, "SELECT p.category, SUM(l.quantity) FROM fact_order_lines l "
                                "JOIN fact_orders o USING (order_id) JOIN dim_product p USING (product_id) "
                                "WHERE o.status = 'completed' "
                                "AND o.order_date BETWEEN DATE '2026-03-01' AND DATE '2026-03-31' "
                                "GROUP BY 1 ORDER BY 1")
    assert result.columns == ["category", "value"]
    assert result.rows == expected and len(expected) > 1


def test_active_customers_by_segment_counts_each_customer_once(curated):
    result = figure(curated, {"metric": "active_customers", "slice_by": ["segment"], **MARCH})
    expected = by_hand(curated, "SELECT c.segment, COUNT(DISTINCT o.customer_id) FROM fact_orders o "
                                "JOIN dim_customer c USING (customer_id) WHERE o.status = 'completed' "
                                "AND o.order_date BETWEEN DATE '2026-03-01' AND DATE '2026-03-31' "
                                "GROUP BY 1 ORDER BY 1")
    assert result.rows == expected


# TC-014: where lists become IN; slice_by gives one row per slice

def test_a_where_list_becomes_in(curated):
    request = {"metric": "net_revenue", "slice_by": ["country"], "where": {"country": ["DE", "FR"]}, **MARCH}
    result = figure(curated, request)
    expected = by_hand(curated, "SELECT c.country, SUM(o.net_amount) FROM fact_orders o "
                                "JOIN dim_customer c USING (customer_id) WHERE o.status = 'completed' "
                                "AND c.country IN ('DE', 'FR') "
                                "AND o.order_date BETWEEN DATE '2026-03-01' AND DATE '2026-03-31' "
                                "GROUP BY 1 ORDER BY 1")
    assert [row[0] for row in result.rows] == ["DE", "FR"]
    assert result.rows == expected


def test_two_slices_give_one_row_per_pair(curated):
    request = {"metric": "completed_orders", "slice_by": ["region", "channel"], **MARCH}
    result = figure(curated, request)
    expected = by_hand(curated, "SELECT c.region, o.channel, COUNT(*) FROM fact_orders o "
                                "JOIN dim_customer c USING (customer_id) WHERE o.status = 'completed' "
                                "AND o.order_date BETWEEN DATE '2026-03-01' AND DATE '2026-03-31' "
                                "GROUP BY 1, 2 ORDER BY 1, 2")
    assert result.columns == ["region", "channel", "value"]
    assert result.rows == expected
    assert len({(region, channel) for region, channel, _ in result.rows}) == len(result.rows)


def test_the_run_respects_the_row_cap(curated):
    result = figure(curated, {"metric": "net_revenue", "slice_by": ["country"], **MARCH},
                    limits=Limits(max_rows_fetched=2))
    assert len(result.rows) == 2 and result.truncated


# TC-003 (N-2, D-11, I-4)

def test_build_sql_carries_no_request_value_in_its_text():
    request = {"metric": "net_revenue", "slice_by": ["country", "channel"],
               "where": {"region": "EMEA", "channel": ["online", "wholesale"]},
               "from": "2026-03-01", "to": "2026-03-31"}
    sql, params = build_sql(request, METRICS["net_revenue"])
    for value in ("EMEA", "online", "wholesale", "2026-03-01", "2026-03-31", "completed"):
        assert value not in sql
    assert params.count("EMEA") == 1 and "online" in params and "wholesale" in params
    assert date(2026, 3, 1) in params and date(2026, 3, 31) in params
    assert sql.count("?") == len(params)


def test_the_slice_map_matches_the_slices_metrics_toml_may_name():
    assert set(SLICES) == set().union(*ALLOWED_SLICES.values())


# GD-009, TC-SEC-07 (F-5)

def test_an_injection_where_value_is_bound_and_matches_nothing(curated):
    result = figure(curated, {"metric": "net_revenue", "where": {"region": "EMEA' OR 1=1 --"}, **MARCH})
    assert result.rows == []


@pytest.mark.parametrize("request_", [
    {"metric": "net_revenue", "slice_by": ["region; DROP TABLE fact_orders"], **MARCH},
    {"metric": "net_revenue", "where": {"1=1) OR (region": "EMEA"}, **MARCH},
    {"metric": "net_revenue", "every": "month'); SELECT 1 --", **MARCH},
    {"metric": "net_revenue' --", **MARCH},
    {"metric": "net_revenue", "compare": "previous; DELETE", "every": "month", **MARCH},
])
def test_sql_in_a_name_or_enum_is_refused_before_any_query(request_):
    refused(request_)


# TC-002 / GD-008: each bad request gets the design's one-line message, nothing executed

def test_an_unknown_metric_names_every_metric():
    assert refused({"metric": "revenue", **MARCH}) == (
        "No metric 'revenue'. Metrics: " + ", ".join(METRICS) + ".")


def test_a_slice_not_allowed_names_the_allowed_slices():
    assert refused({"metric": "net_revenue", "slice_by": ["category"], **MARCH}) == (
        "net_revenue cannot be sliced by 'category'. Allowed: region, country, segment, channel.")


def test_a_where_key_not_allowed_names_the_allowed_slices():
    assert refused({"metric": "net_revenue", "where": {"category": "Books"}, **MARCH}) == (
        "net_revenue cannot be sliced by 'category'. Allowed: region, country, segment, channel.")


def test_a_bad_date_names_the_format():
    assert refused({"metric": "net_revenue", "from": "2026-3-1", "to": "2026-03-31"}) == (
        "'2026-3-1' is not a date; use YYYY-MM-DD.")


def test_a_period_after_the_as_of_date_is_refused_with_gd_008_text():
    problem = refused({"metric": "net_revenue", "from": "2026-06-01", "to": "2026-06-30"})
    assert problem == "to 2026-06-30 is after the as-of date 2026-05-14; the data stops there."


def test_from_after_to_names_both():
    assert refused({"metric": "net_revenue", "from": "2026-04-01", "to": "2026-03-31"}) == (
        "from 2026-04-01 is after to 2026-03-31.")


def test_from_before_the_data_names_the_first_day():
    assert refused({"metric": "net_revenue", "from": "2025-12-01", "to": "2026-03-31"}) == (
        "from 2025-12-01 is before the first day of data, 2026-01-01.")


@pytest.mark.parametrize("every, start, end, nearest", [
    ("month", "2026-03-02", "2026-03-31", "from must start a month (2026-03-01) and to must end one (2026-03-31)"),
    ("month", "2026-03-01", "2026-04-15", "from must start a month (2026-03-01) and to must end one (2026-04-30)"),
    ("week", "2026-03-04", "2026-03-10", "from must start a week (2026-03-02) and to must end one (2026-03-15)"),
    ("quarter", "2026-02-01", "2026-03-31", "from must start a quarter (2026-01-01) and to must end one (2026-03-31)"),
])
def test_off_boundary_with_every_names_the_nearest_boundaries(every, start, end, nearest):
    assert refused({"metric": "net_revenue", "every": every, "from": start, "to": end}) == (
        f"with every={every}, {nearest}.")


def test_on_boundary_with_every_passes_the_check():
    request = {"metric": "net_revenue", "every": "month", "compare": "previous", **MARCH}
    assert check_request(request, METRICS, MAY_14) == ""


def test_compare_without_every_is_refused():
    assert refused({"metric": "net_revenue", "compare": "previous", **MARCH}) == (
        "compare needs every (one of day, week, month, quarter).")


def test_share_of_total_on_a_ratio_is_refused():
    assert refused({"metric": "refund_rate", "share_of_total": True, **MARCH}) == (
        "share_of_total does not apply to the ratio refund_rate.")


def test_a_bad_every_value_names_the_allowed_values():
    assert refused({"metric": "net_revenue", "every": "year", **MARCH}) == (
        "every must be one of day, week, month, quarter; got 'year'.")


def test_a_bad_compare_value_names_the_allowed_value():
    assert refused({"metric": "net_revenue", "every": "month", "compare": "last", **MARCH}) == (
        "compare must be 'previous'; got 'last'.")


def test_missing_and_unknown_fields_are_refused():
    assert refused({"metric": "net_revenue", "from": "2026-03-01"}) == "Missing field: to."
    assert refused({"metric": "net_revenue", "sql": "SELECT 1", **MARCH}) == (
        "Unknown field: sql. Fields: metric, from, to, slice_by, where, every, compare, share_of_total.")


def test_a_long_bad_value_is_shortened_in_the_message():
    problem = refused({"metric": "x" * 500, **MARCH})
    assert len(problem) < 400


# TC-SEC-04 (F-2): wrong types get one error naming the expected type; nothing runs

@pytest.mark.parametrize("change, expected", [
    ({"where": {"region": {"x": 1}}}, "where value for 'region' must be a string or a list of 1 to 50 strings."),
    ({"where": {"region": 7}}, "where value for 'region' must be a string or a list of 1 to 50 strings."),
    ({"where": {"region": [["EMEA"]]}}, "where value for 'region' must be a string or a list of 1 to 50 strings."),
    ({"where": {"region": ["EMEA"] * 51}}, "where value for 'region' must be a string or a list of 1 to 50 strings."),
    ({"where": {"region": []}}, "where value for 'region' must be a string or a list of 1 to 50 strings."),
    ({"where": ["region", "EMEA"]}, "where must be an object of slice names to values."),
    ({"slice_by": "country"}, "slice_by must be a list of unique strings."),
    ({"slice_by": ["country", "country"]}, "slice_by must be a list of unique strings."),
    ({"slice_by": [1]}, "slice_by must be a list of unique strings."),
    ({"from": 20260301}, "from must be a string date, YYYY-MM-DD."),
    ({"to": None}, "to must be a string date, YYYY-MM-DD."),
    ({"metric": ["net_revenue"]}, "metric must be a string."),
    ({"every": 1}, "every must be a string."),
    ({"compare": True}, "compare must be a string."),
    ({"share_of_total": "true"}, "share_of_total must be true or false."),
    ({"share_of_total": 1}, "share_of_total must be true or false."),
])
def test_a_wrong_type_names_the_expected_type(change, expected):
    assert refused({"metric": "net_revenue", **MARCH, **change}) == expected


def test_fifty_where_values_are_allowed():
    request = {"metric": "net_revenue", "where": {"country": ["DE"] * 50}, **MARCH}
    assert check_request(request, METRICS, MAY_14) == ""


def test_a_request_that_is_not_an_object_is_refused():
    assert check_request(["net_revenue"], METRICS, MAY_14) == "A metric request must be an object."


# Parts of D-2/D-3 built by T-002 are refused plainly until then

@pytest.mark.parametrize("change", [
    {"every": "month"}, {"share_of_total": True},
])
def test_periods_and_shares_are_not_run_by_this_slice(curated, change):
    with pytest.raises(QueryRejected, match="not supported yet"):
        figure(curated, {"metric": "net_revenue", **MARCH, **change})


def test_a_ratio_is_not_run_by_this_slice(curated):
    with pytest.raises(QueryRejected, match="not supported yet"):
        figure(curated, {"metric": "refund_rate", **MARCH})


# run_query takes bound parameters; callers without them are unchanged

def test_run_query_binds_parameters(curated):
    result = run_query(curated(MAY_14), "SELECT COUNT(*) FROM fact_orders WHERE channel = ?", Limits(),
                       params=["online"])
    assert result.rows == by_hand(curated, "SELECT COUNT(*) FROM fact_orders WHERE channel = 'online'")


def test_run_query_without_parameters_still_works(curated):
    assert run_query(curated(MAY_14), "SELECT 1", Limits()).rows == [(1,)]
