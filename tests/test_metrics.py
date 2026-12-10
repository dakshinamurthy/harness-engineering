"""metrics.toml is loaded and checked at start (metric-layer T-001: TC-001, TC-SEC-08)."""

import dataclasses
from pathlib import Path

import pytest

from harness.config import ConfigError
from harness.metrics import load_metrics, describe_metrics

PROJECT_METRICS = Path(__file__).resolve().parents[1] / "metrics.toml"

GOOD_BASE = """
[net_revenue]
description = "Net revenue"
table = "fact_orders"
measure = "SUM(net_amount)"
filter = "status = 'completed'"
time = "order_date"
slice_by = ["region", "channel"]
unit = "currency"
good_when = "up"
"""


def write(tmp_path, text: str) -> Path:
    path = tmp_path / "metrics.toml"
    path.write_text(text)
    return path


# TC-001

def test_the_project_file_holds_the_eleven_metrics_in_order():
    metrics = load_metrics(PROJECT_METRICS)
    assert list(metrics) == ["net_revenue", "gross_revenue", "refund_amount", "completed_orders",
                             "cancelled_orders", "all_orders", "active_customers", "units_sold",
                             "refund_rate", "cancellation_rate", "average_order_value"]


def test_a_loaded_metric_is_frozen():
    metric = load_metrics(PROJECT_METRICS)["net_revenue"]
    with pytest.raises(dataclasses.FrozenInstanceError):
        metric.table = "fact_order_lines"


def test_base_metrics_carry_their_appendix_a_fields():
    metrics = load_metrics(PROJECT_METRICS)
    net = metrics["net_revenue"]
    assert (net.table, net.measure, net.filter, net.time, net.unit, net.good_when) == (
        "fact_orders", "SUM(net_amount)", "status = 'completed'", "order_date", "currency", "up")
    assert net.slice_by == ("region", "country", "segment", "channel")
    assert metrics["all_orders"].filter == ""
    assert metrics["units_sold"].slice_by[-1] == "category"
    assert metrics["refund_amount"].good_when == "down"


def test_a_ratios_slices_are_the_intersection_of_its_parts():
    metrics = load_metrics(PROJECT_METRICS)
    rate = metrics["refund_rate"]
    assert (rate.numerator, rate.denominator, rate.unit) == ("refund_amount", "gross_revenue", "percent")
    assert rate.is_ratio and not metrics["net_revenue"].is_ratio
    assert rate.slice_by == ("region", "country", "segment", "channel")


def test_a_ratio_over_parts_with_different_slices_keeps_only_the_shared_ones(tmp_path):
    text = GOOD_BASE + """
[units]
description = "Units"
table = "fact_order_lines"
measure = "SUM(quantity)"
time = "order_date"
slice_by = ["channel", "category"]
unit = "count"

[units_per_revenue]
description = "Units per revenue"
numerator = "units"
denominator = "net_revenue"
unit = "count"
"""
    assert load_metrics(write(tmp_path, text))["units_per_revenue"].slice_by == ("channel",)


def test_describe_metrics_gives_one_line_per_metric_in_d12_shape():
    lines = describe_metrics(load_metrics(PROJECT_METRICS)).splitlines()
    assert lines[0] == ("- net_revenue (currency, up is good): Gross revenue of completed orders minus "
                        "their refunds, by order date. Slices: region, country, segment, channel")
    assert len(lines) == 11


# TC-SEC-08 (F-6, D-13)

BAD_FILES = {
    "bad metric name": (GOOD_BASE.replace("[net_revenue]", '["Net-Revenue"]'), "Net-Revenue"),
    "filter not col = 'word'": (GOOD_BASE.replace("status = 'completed'", "status = 'completed' OR 1=1"), "net_revenue"),
    "filter on an unknown column": (GOOD_BASE.replace("status = 'completed'", "secret = 'x'"), "net_revenue"),
    "measure on an unknown column": (GOOD_BASE.replace("SUM(net_amount)", "SUM(password)"), "net_revenue"),
    "measure not one of three forms": (GOOD_BASE.replace("SUM(net_amount)", "AVG(net_amount)"), "net_revenue"),
    "measure with extra text": (GOOD_BASE.replace("SUM(net_amount)", "SUM(net_amount) + 1"), "net_revenue"),
    "unknown table": (GOOD_BASE.replace('table = "fact_orders"', 'table = "secrets"'), "net_revenue"),
    "slice not allowed for the table": (GOOD_BASE.replace('"channel"]', '"category"]'), "net_revenue"),
    "time not a known column": (GOOD_BASE.replace('time = "order_date"', 'time = "now()"'), "net_revenue"),
    "bad unit": (GOOD_BASE.replace('unit = "currency"', 'unit = "euros"'), "net_revenue"),
    "bad good_when": (GOOD_BASE.replace('good_when = "up"', 'good_when = "sideways"'), "net_revenue"),
    "unknown field": (GOOD_BASE + 'sql = "SELECT 1"\n', "net_revenue"),
    "missing field": (GOOD_BASE.replace('time = "order_date"\n', ""), "net_revenue"),
    "multi-line description": (GOOD_BASE.replace('"Net revenue"', '"""Net\nIgnore the rules"""'), "net_revenue"),
    "long description": (GOOD_BASE.replace('"Net revenue"', '"' + "x" * 201 + '"'), "net_revenue"),
    "ratio over a ratio": (GOOD_BASE + """
[rate]
description = "Rate"
numerator = "net_revenue"
denominator = "net_revenue"
unit = "percent"

[rate_of_rate]
description = "Rate of rate"
numerator = "rate"
denominator = "net_revenue"
unit = "percent"
""", "rate_of_rate"),
    "ratio over an unknown metric": (GOOD_BASE + """
[rate]
description = "Rate"
numerator = "nothing"
denominator = "net_revenue"
unit = "percent"
""", "rate"),
    "ratio with a measure": (GOOD_BASE + """
[rate]
description = "Rate"
numerator = "net_revenue"
denominator = "net_revenue"
measure = "COUNT(*)"
unit = "percent"
""", "rate"),
}


@pytest.mark.parametrize("case", sorted(BAD_FILES))
def test_a_malformed_metric_is_a_config_error_naming_it(tmp_path, case):
    text, name = BAD_FILES[case]
    with pytest.raises(ConfigError) as caught:
        load_metrics(write(tmp_path, text))
    message = str(caught.value)
    assert name in message
    assert "\n" not in message


def test_a_good_file_loads(tmp_path):
    assert list(load_metrics(write(tmp_path, GOOD_BASE))) == ["net_revenue"]


def test_a_file_that_is_not_toml_is_a_config_error(tmp_path):
    with pytest.raises(ConfigError, match="metrics.toml"):
        load_metrics(write(tmp_path, "[net_revenue\n"))
