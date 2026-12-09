"""The curated model: a small DuckDB file of seven views over the cleaned layer, as of one date.

Design: .sdlc/lakehouse-data/technical-design.md (D-7, D-8, section 2).
"""

from datetime import date
from pathlib import Path

import duckdb

from harness.warehouse import START

CLEAN_TABLES = ("customers", "products", "orders", "order_lines", "refunds")


def sql_text(path: Path) -> str:
    """A path as a SQL string literal; DuckDB takes no bound parameter in COPY or a view (D-8)."""
    return "'" + str(path).replace("'", "''") + "'"


def write_curated(clean_root: Path, path: Path, as_of: date) -> Path:
    """Create (or replace) the curated file at `path`, showing the cleaned rows arrived by `as_of`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    arrived = _ArrivedRows(clean_root.resolve(), as_of)
    con = duckdb.connect(str(path))
    try:
        # fact_orders reads the two views before it, so the order here matters.
        for view in (_fact_order_lines, _fact_refunds, _fact_orders, _dim_customer,
                     _dim_product, _dim_date, _freshness):
            con.execute(view(arrived))
    finally:
        con.close()
    return path


class _ArrivedRows:
    """Writes the SQL for one cleaned table's rows as of the date.

    D-8, N-4: the date reaches SQL only as a date object's ISO text, never as the user's string.
    """

    def __init__(self, clean_root: Path, as_of: date):
        self.clean_root = clean_root
        self.as_of_sql = f"DATE '{as_of.isoformat()}'"

    def of(self, table: str) -> str:
        file = self.clean_root / table / f"{table}.parquet"
        return f"(SELECT * FROM read_parquet({sql_text(file)}) WHERE arrived <= {self.as_of_sql})"


def _fact_order_lines(arrived: _ArrivedRows) -> str:
    return ("CREATE VIEW fact_order_lines AS "
            "SELECT order_line_id, order_id, product_id, quantity, unit_price, "
            f"quantity * unit_price AS line_revenue FROM {arrived.of('order_lines')}")


def _fact_refunds(arrived: _ArrivedRows) -> str:
    return ("CREATE VIEW fact_refunds AS "
            f"SELECT refund_id, order_id, refund_date, amount FROM {arrived.of('refunds')}")


def _fact_orders(arrived: _ArrivedRows) -> str:
    # D-7: lines and refunds are each summed per order before the join, so an order with
    # several lines and several refunds cannot have either amount counted twice.
    return f"""CREATE VIEW fact_orders AS
        WITH gross AS (SELECT order_id, SUM(line_revenue) AS gross_amount
                       FROM fact_order_lines GROUP BY order_id),
             refunded AS (SELECT order_id, SUM(amount) AS refunded_amount
                          FROM fact_refunds GROUP BY order_id)
        SELECT orders.order_id, orders.customer_id, orders.order_date, orders.channel, orders.status,
               COALESCE(gross.gross_amount, 0) AS gross_amount,
               COALESCE(refunded.refunded_amount, 0) AS refunded_amount,
               COALESCE(gross.gross_amount, 0) - COALESCE(refunded.refunded_amount, 0) AS net_amount
        FROM {arrived.of('orders')} AS orders
        LEFT JOIN gross USING (order_id)
        LEFT JOIN refunded USING (order_id)"""


def _dim_customer(arrived: _ArrivedRows) -> str:
    return ("CREATE VIEW dim_customer AS "
            f"SELECT customer_id, name, country, region, segment FROM {arrived.of('customers')}")


def _dim_product(arrived: _ArrivedRows) -> str:
    return ("CREATE VIEW dim_product AS "
            f"SELECT product_id, name, category, list_price FROM {arrived.of('products')}")


def _dim_date(arrived: _ArrivedRows) -> str:
    # Q-D: a month is complete when its last day is on or before the as-of date.
    return f"""CREATE VIEW dim_date AS
        SELECT CAST(day AS DATE) AS date,
               CAST(date_trunc('week', day) AS DATE) AS week,
               CAST(date_trunc('month', day) AS DATE) AS month,
               CAST(quarter(day) AS INTEGER) AS quarter,
               CAST(year(day) AS INTEGER) AS year,
               last_day(day) <= {arrived.as_of_sql} AS month_is_complete
        FROM generate_series(DATE '{START.isoformat()}', {arrived.as_of_sql}, INTERVAL 1 DAY) AS days(day)"""


def _freshness(arrived: _ArrivedRows) -> str:
    per_table = [f"SELECT '{table}' AS table_name, MAX(arrived) AS latest_arrival, COUNT(*) AS row_count "
                 f"FROM {arrived.of(table)}" for table in CLEAN_TABLES]
    return "CREATE VIEW freshness AS " + " UNION ALL ".join(per_table)
