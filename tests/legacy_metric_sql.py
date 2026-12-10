"""The old warehouse's table map and metric SQL, for tests that still run on data/warehouse.duckdb.

metric-layer D-9: the agent's catalog now names the curated views; the lint and loop tests that
pin warehouse behaviour run unchanged against this test-only map. METRICS is a verbatim copy of
the warehouse metric SQL that catalog.METRICS keeps until T-004 removes it.
"""

from datetime import date
from pathlib import Path

WAREHOUSE_TABLES = {
    "customers": {
        "grain": "one row per customer",
        "notes": "region is derived from country: EMEA = DE, FR, GB, ES.",
    },
    "products": {
        "grain": "one row per product",
        "notes": "list_price is the catalog price, not what was charged.",
    },
    "orders": {
        "grain": "one row per order",
        "notes": "status is 'completed', 'cancelled' or 'test'. Only 'completed' counts for revenue.",
        "required_filter": "status",
    },
    "order_lines": {
        "grain": "one row per order line (an order has 1-4 lines)",
        "notes": "line revenue = quantity * unit_price. unit_price is what was charged.",
    },
    "refunds": {
        "grain": "one row per refund (at most one per order)",
        "notes": "Refunds belong to the month of the original order_date for revenue reporting.",
    },
}

WAREHOUSE_FAN_OUT_PAIRS = [("order_lines", "refunds")]

# The warehouse's last order day; a warehouse copied in as a curated file is named for it.
WAREHOUSE_AS_OF = date(2026, 4, 30)

PROJECT_METRICS = Path(__file__).resolve().parents[1] / "metrics.toml"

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
