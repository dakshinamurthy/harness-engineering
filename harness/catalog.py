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

# The warehouse metric SQL, kept only until T-004 moves evals.expected_value to metric requests
# (plan amendment approved by the user 2026-12-10). The agent never sees it.
METRICS = {
    "net_revenue": {
        "description": "Gross line revenue of completed orders minus their refunds, "
                       "attributed to the order's order_date.",
        "sql": """
WITH gross AS (
  SELECT o.order_id, SUM(l.quantity * l.unit_price) AS gross
  FROM orders o JOIN order_lines l USING (order_id)
  WHERE o.status = 'completed'
  GROUP BY o.order_id
),
refunded AS (
  SELECT order_id, SUM(amount) AS refunded FROM refunds GROUP BY order_id
)
SELECT o.order_date, o.channel, c.country, c.region,
       g.gross - COALESCE(r.refunded, 0) AS net_revenue
FROM gross g
JOIN orders o USING (order_id)
JOIN customers c USING (customer_id)
LEFT JOIN refunded r USING (order_id)
""".strip(),
        "usage": "Wrap it: SELECT region, SUM(net_revenue) FROM (<sql>) GROUP BY region.",
    },
    "completed_orders": {
        "description": "Count of orders with status 'completed'.",
        "sql": "SELECT order_id, order_date, channel, customer_id FROM orders WHERE status = 'completed'",
        "usage": "Wrap it: SELECT COUNT(*) FROM (<sql>) WHERE ...",
    },
}


def describe_tables() -> str:
    """The prompt's {tables} lines: each curated view with its grain and notes."""
    return "\n".join(f"- {name}: {info['grain']}. {info['notes']}" for name, info in TABLES.items())
