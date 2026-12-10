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
    # R-013: a log left by an earlier, interrupted build must never be replayed into the new file.
    path.with_name(path.name + ".wal").unlink(missing_ok=True)
    arrived = _ArrivedRows(clean_root.resolve(), as_of)
    con = duckdb.connect(str(path))
    try:
        arrived.set_last_day(con)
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
        self.as_of = as_of
        self.as_of_sql = f"DATE '{as_of.isoformat()}'"
        self.last_day_sql = self.as_of_sql

    def set_last_day(self, con: duckdb.DuckDBPyConnection) -> None:
        """dim_date ends at the earlier of the as-of date and the last day any row arrived (R-013)."""
        every_arrival = " UNION ALL ".join(
            f"SELECT MAX(arrived) AS day FROM read_parquet({sql_text(self._file(table))})" for table in CLEAN_TABLES)
        last_arrival = con.execute(f"SELECT MAX(day) FROM ({every_arrival})").fetchone()[0]
        self.last_day_sql = f"DATE '{min(self.as_of, last_arrival).isoformat()}'"

    def _file(self, table: str) -> Path:
        return self.clean_root / table / f"{table}.parquet"

    def of(self, table: str) -> str:
        return f"(SELECT * FROM read_parquet({sql_text(self._file(table))}) WHERE arrived <= {self.as_of_sql})"


def _fact_order_lines(arrived: _ArrivedRows) -> str:
    # R-006: each line carries its order's date, status, channel and customer, so a line metric
    # can be filtered and sliced without a join back to fact_orders. Existing columns come first.
    return ("CREATE VIEW fact_order_lines AS "
            "SELECT lines.order_line_id, lines.order_id, lines.product_id, lines.quantity, lines.unit_price, "
            "lines.quantity * lines.unit_price AS line_revenue, "
            "orders.order_date, orders.status, orders.channel, orders.customer_id "
            f"FROM {arrived.of('order_lines')} AS lines JOIN {arrived.of('orders')} AS orders USING (order_id)")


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
        FROM generate_series(DATE '{START.isoformat()}', {arrived.last_day_sql}, INTERVAL 1 DAY) AS days(day)"""


def _freshness(arrived: _ArrivedRows) -> str:
    per_table = [f"SELECT '{table}' AS table_name, MAX(arrived) AS latest_arrival, COUNT(*) AS row_count "
                 f"FROM {arrived.of(table)}" for table in CLEAN_TABLES]
    return "CREATE VIEW freshness AS " + " UNION ALL ".join(per_table)
