"""The semantic layer: what the curated tables mean.

This is context the model cannot get from the schema alone. Metric definitions
live in metrics.toml (metric-layer D-1); this file says what each view holds.
"""

# The 7 curated views the agent reads (metric-layer D-9). Grain and pitfalls the schema cannot show.
TABLES = {
    "fact_orders": {
        "grain": "one row per order",
        "notes": "status is 'completed' or 'cancelled'. Only 'completed' counts for revenue. "
                 "net_amount = gross_amount - refunded_amount, already summed per order.",
        "required_filter": "status",
    },
    "fact_order_lines": {
        "grain": "one row per order line (an order has 1-4 lines)",
        "notes": "line_revenue = quantity * unit_price. Carries its order's order_date, status, channel, customer_id.",
    },
    "fact_refunds": {
        "grain": "one row per refund (at most one per order)",
        "notes": "Refunds belong to the month of the original order_date for revenue reporting.",
    },
    "dim_customer": {
        "grain": "one row per customer",
        "notes": "region is derived from country: EMEA = DE, FR, GB, ES.",
    },
    "dim_product": {
        "grain": "one row per product",
        "notes": "list_price is the catalog price, not what was charged.",
    },
    "dim_date": {
        "grain": "one row per day up to the as-of date",
        "notes": "month_is_complete is true when the month's last day is on or before the as-of date.",
    },
    "freshness": {
        "grain": "one row per source table",
        "notes": "latest_arrival is the last day rows arrived for that table.",
    },
}

# Tables at different grains that must not be joined to each other directly.
FAN_OUT_PAIRS = [("fact_order_lines", "fact_refunds")]


def describe_tables() -> str:
    """The prompt's {tables} lines: each curated view with its grain and notes."""
    return "\n".join(f"- {name}: {info['grain']}. {info['notes']}" for name, info in TABLES.items())
