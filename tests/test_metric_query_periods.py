"""Metric requests by period, with compare, share and ratios (metric-layer T-002).

TC-020..TC-023; golden GD-002, GD-003, GD-005; design D-2 (period buckets), D-3.
Expected figures come from golden-data.md or from SQL written by hand here, never from build_sql (D-6).
"""

from datetime import date
from pathlib import Path

import pytest

from harness.config import Limits
from harness.metric_query import build_sql, run_metric
from harness.metrics import load_metrics
from harness.sql_runner import connect
from tests.golden_metric_data import GOLDEN

METRICS = load_metrics(Path(__file__).resolve().parents[1] / "metrics.toml")
MAY_14 = date(2026, 5, 14)
EMEA_MONTHLY = """
    SELECT date_trunc('month', o.order_date)::DATE AS period, SUM(o.net_amount) AS value
    FROM fact_orders AS o JOIN dim_customer AS c ON c.customer_id = o.customer_id
    WHERE o.status = 'completed' AND c.region = 'EMEA'
      AND o.order_date BETWEEN DATE '2026-01-01' AND DATE '2026-03-31'
    GROUP BY 1 ORDER BY 1"""


@pytest.fixture(scope="module")
def lake(curated_lake):
    connection = connect(curated_lake[MAY_14])
    yield connection
    connection.close()


def run(lake, request: dict):
    result = run_metric(lake, request, METRICS, MAY_14, Limits(max_rows_fetched=500))
    return [dict(zip(result.columns, row)) for row in result.rows], result.columns


def cents(value) -> float:
    return round(float(value), 2)


# TC-020 / GD-002: every month, compare previous

def test_every_month_labels_each_period_and_compares_with_the_one_before(lake):
    rows, columns = run(lake, {"metric": "net_revenue", "where": {"region": "EMEA"}, "every": "month",
                               "compare": "previous", "from": "2026-01-01", "to": "2026-03-31"})
    assert columns == ["period", "value", "previous_value", "change", "percent_change"]
    expected = lake.execute(EMEA_MONTHLY).fetchall()
    assert [(row["period"], row["value"]) for row in rows] == expected
    january, february, march = rows
    assert january["previous_value"] is None and january["change"] is None
    assert january["percent_change"] is None
    assert march["previous_value"] == february["value"] == expected[1][1]
    assert march["change"] == expected[2][1] - expected[1][1]
    assert cents(march["percent_change"]) == GOLDEN["GD-002"]


def test_compare_on_one_month_starts_the_query_a_month_early(lake):
    rows, _ = run(lake, {"metric": "net_revenue", "where": {"region": "EMEA"}, "every": "month",
                         "compare": "previous", "from": "2026-03-01", "to": "2026-03-31"})
    february = lake.execute(EMEA_MONTHLY).fetchall()[1][1]
    assert [row["period"] for row in rows] == [date(2026, 3, 1)]
    assert rows[0]["previous_value"] == february
    assert cents(rows[0]["percent_change"]) == GOLDEN["GD-002"]


@pytest.mark.parametrize("every, start, end, first_periods", [
    ("day", "2026-03-01", "2026-03-03", [date(2026, 3, 1), date(2026, 3, 2), date(2026, 3, 3)]),
    ("week", "2026-03-02", "2026-03-15", [date(2026, 3, 2), date(2026, 3, 9)]),
    ("quarter", "2026-01-01", "2026-03-31", [date(2026, 1, 1)]),
])
def test_every_labels_periods_by_their_first_day(lake, every, start, end, first_periods):
    rows, _ = run(lake, {"metric": "completed_orders", "every": every, "from": start, "to": end})
    by_hand = lake.execute(
        f"SELECT date_trunc('{every}', order_date)::DATE, COUNT(*) FROM fact_orders "
        f"WHERE status = 'completed' AND order_date BETWEEN DATE '{start}' AND DATE '{end}' "
        "GROUP BY 1 ORDER BY 1").fetchall()
    assert [row["period"] for row in rows] == first_periods
    assert [(row["period"], row["value"]) for row in rows] == by_hand


def test_a_slice_missing_the_earlier_period_has_no_previous_value(lake):
    # A slice with no rows in a month must not borrow an older month as "previous".
    rows, _ = run(lake, {"metric": "net_revenue", "slice_by": ["country"], "every": "day",
                         "compare": "previous", "from": "2026-03-01", "to": "2026-03-31"})
    seen = {(row["country"], row["period"]) for row in rows}
    for row in rows:
        day_before = date.fromordinal(row["period"].toordinal() - 1)
        if (row["country"], day_before) not in seen and row["period"] != date(2026, 3, 1):
            assert row["previous_value"] is None


# TC-021 / GD-003: two slices with compare

def test_country_and_channel_compare_finds_the_de_wholesale_drop(lake):
    rows, columns = run(lake, {"metric": "net_revenue", "slice_by": ["country", "channel"],
                               "where": {"region": "EMEA"}, "every": "month", "compare": "previous",
                               "from": "2026-03-01", "to": "2026-03-31"})
    assert columns == ["period", "country", "channel", "value", "previous_value", "change", "percent_change"]
    by_hand = dict(((country, channel), change) for country, channel, change in lake.execute("""
        SELECT c.country, o.channel,
               SUM(o.net_amount) FILTER (WHERE o.order_date >= DATE '2026-03-01')
             - SUM(o.net_amount) FILTER (WHERE o.order_date < DATE '2026-03-01')
        FROM fact_orders AS o JOIN dim_customer AS c ON c.customer_id = o.customer_id
        WHERE o.status = 'completed' AND c.region = 'EMEA'
          AND o.order_date BETWEEN DATE '2026-02-01' AND DATE '2026-03-31'
        GROUP BY 1, 2""").fetchall())
    changes = {(row["country"], row["channel"]): row["change"] for row in rows}
    assert changes == by_hand
    assert cents(changes[("DE", "wholesale")]) == GOLDEN["GD-003"]
    assert min(changes.values()) == changes[("DE", "wholesale")]


# TC-022 / GD-005: share of total

def test_online_share_of_april_net_revenue(lake):
    rows, columns = run(lake, {"metric": "net_revenue", "slice_by": ["channel"], "share_of_total": True,
                               "from": "2026-04-01", "to": "2026-04-30"})
    assert columns == ["channel", "value", "share_of_total"]
    shares = {row["channel"]: row["share_of_total"] for row in rows}
    assert cents(shares["online"]) == GOLDEN["GD-005"]
    assert round(sum(float(share) for share in shares.values()), 6) == 100


def test_share_of_total_is_per_period(lake):
    rows, columns = run(lake, {"metric": "completed_orders", "slice_by": ["channel"], "every": "month",
                               "share_of_total": True, "from": "2026-01-01", "to": "2026-02-28"})
    assert columns == ["period", "channel", "value", "share_of_total"]
    by_hand = lake.execute("""
        SELECT month, channel, 100.0 * orders / SUM(orders) OVER (PARTITION BY month)
        FROM (SELECT date_trunc('month', order_date)::DATE AS month, channel, COUNT(*) AS orders
              FROM fact_orders WHERE status = 'completed'
                AND order_date BETWEEN DATE '2026-01-01' AND DATE '2026-02-28' GROUP BY 1, 2)
        ORDER BY 1, 2""").fetchall()
    assert [(row["period"], row["channel"], round(row["share_of_total"], 9)) for row in rows] == [
        (period, channel, round(share, 9)) for period, channel, share in by_hand]


# TC-023: ratios

RATIOS_BY_HAND = {
    "refund_rate": "100.0 * SUM(o.refunded_amount) FILTER (WHERE o.status = 'completed') "
                   "/ SUM(o.gross_amount) FILTER (WHERE o.status = 'completed')",
    "cancellation_rate": "100.0 * COUNT(*) FILTER (WHERE o.status = 'cancelled') / COUNT(*)",
    "average_order_value": "SUM(o.gross_amount) FILTER (WHERE o.status = 'completed') "
                           "/ COUNT(*) FILTER (WHERE o.status = 'completed')",
}
PARTS_BY_HAND = {
    "refund_rate": ("SUM(o.refunded_amount) FILTER (WHERE o.status = 'completed')",
                    "SUM(o.gross_amount) FILTER (WHERE o.status = 'completed')"),
    "cancellation_rate": ("COUNT(*) FILTER (WHERE o.status = 'cancelled')", "COUNT(*)"),
    "average_order_value": ("SUM(o.gross_amount) FILTER (WHERE o.status = 'completed')",
                            "COUNT(*) FILTER (WHERE o.status = 'completed')"),
}


@pytest.mark.parametrize("name", sorted(RATIOS_BY_HAND))
def test_a_ratio_by_region_and_month_equals_hand_written_sql(lake, name):
    rows, columns = run(lake, {"metric": name, "slice_by": ["region"], "every": "month",
                               "from": "2026-01-01", "to": "2026-04-30"})
    assert columns == ["period", "region", "value", "numerator", "denominator"]
    numerator, denominator = PARTS_BY_HAND[name]
    by_hand = lake.execute(f"""
        SELECT date_trunc('month', o.order_date)::DATE, c.region, {RATIOS_BY_HAND[name]},
               {numerator}, {denominator}
        FROM fact_orders AS o JOIN dim_customer AS c ON c.customer_id = o.customer_id
        WHERE o.order_date BETWEEN DATE '2026-01-01' AND DATE '2026-04-30'
        GROUP BY 1, 2 ORDER BY 1, 2""").fetchall()
    got = [(row["period"], row["region"], round(float(row["value"]), 6),
            cents(row["numerator"]), cents(row["denominator"]))
           for row in rows]
    assert got == [(period, region, round(float(value), 6), cents(top), cents(bottom))
                   for period, region, value, top, bottom in by_hand]


def test_a_percent_ratio_is_times_100_and_a_currency_ratio_is_not(lake):
    march = {"from": "2026-03-01", "to": "2026-03-31"}
    rate, _ = run(lake, {"metric": "cancellation_rate", **march})
    average, _ = run(lake, {"metric": "average_order_value", **march})
    assert rate[0]["value"] == pytest.approx(100 * rate[0]["numerator"] / rate[0]["denominator"])
    assert float(average[0]["value"]) == pytest.approx(float(average[0]["numerator"]) / average[0]["denominator"])


def test_a_ratio_compares_with_the_previous_period(lake):
    rows, columns = run(lake, {"metric": "refund_rate", "every": "month", "compare": "previous",
                               "from": "2026-03-01", "to": "2026-03-31"})
    assert columns == ["period", "value", "numerator", "denominator", "previous_value", "change",
                       "percent_change"]
    february, _ = run(lake, {"metric": "refund_rate", "from": "2026-02-01", "to": "2026-02-28"})
    assert rows[0]["previous_value"] == pytest.approx(february[0]["value"])


# TC-003 still holds on the new paths (N-2)

@pytest.mark.parametrize("request_", [
    {"metric": "net_revenue", "slice_by": ["country", "channel"], "where": {"region": "EMEA"},
     "every": "month", "compare": "previous", "from": "2026-03-01", "to": "2026-03-31"},
    {"metric": "net_revenue", "slice_by": ["channel"], "where": {"region": "EMEA"}, "share_of_total": True,
     "from": "2026-04-01", "to": "2026-04-30"},
    {"metric": "refund_rate", "where": {"region": "EMEA"}, "every": "month", "compare": "previous",
     "from": "2026-03-01", "to": "2026-03-31"},
])
def test_no_request_value_reaches_the_sql_text(request_):
    sql, params = build_sql(request_, METRICS[request_["metric"]], METRICS)
    for value in ("EMEA", "2026-03-01", "2026-03-31", "2026-04-01", "2026-04-30", "completed"):
        assert value not in sql
    assert sql.count("?") == len(params)
