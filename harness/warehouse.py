"""Builds the sample warehouse: a small retail dataset with planted traps.

The traps are the point. Each one is a classic way a data agent gets a
confident wrong number, and each is caught by a different harness layer:

- orders.status has 'test' and 'cancelled' rows that must be excluded
  (caught by the semantic layer and the required-filter lint).
- refunds are per order, order_lines are per line, so joining both to
  orders double-counts refunds (caught by the fan-out lint).
- March revenue in EMEA drops, almost all of it from Germany's wholesale
  channel (the "why did revenue drop" story the agent should find).
"""

import csv
import random
import tempfile
from datetime import date, timedelta
from pathlib import Path

import duckdb

SEED = 7
COUNTRIES = {
    "DE": "EMEA", "FR": "EMEA", "GB": "EMEA", "ES": "EMEA",
    "US": "AMER", "CA": "AMER", "BR": "AMER",
    "JP": "APAC", "AU": "APAC",
}
CHANNELS = ["online", "retail", "wholesale"]
CATEGORIES = ["kitchen", "outdoor", "office", "garden"]
START = date(2026, 1, 1)
DAYS = 120  # January to April 2026

SCHEMA_SQL = """
CREATE TABLE customers (customer_id INTEGER, name VARCHAR, country VARCHAR,
                        region VARCHAR, segment VARCHAR);
CREATE TABLE products (product_id INTEGER, name VARCHAR, category VARCHAR, list_price DOUBLE);
CREATE TABLE orders (order_id INTEGER, customer_id INTEGER, order_date DATE,
                     channel VARCHAR, status VARCHAR);
CREATE TABLE order_lines (order_line_id INTEGER, order_id INTEGER, product_id INTEGER,
                          quantity INTEGER, unit_price DOUBLE);
CREATE TABLE refunds (refund_id INTEGER, order_id INTEGER, refund_date DATE, amount DOUBLE);
"""


def _customers(rng: random.Random) -> list:
    rows = []
    for customer_id in range(1, 801):
        country = rng.choice(list(COUNTRIES))
        segment = rng.choice(["consumer", "business"])
        rows.append((customer_id, f"Customer {customer_id}", country, COUNTRIES[country], segment))
    return rows


def _products(rng: random.Random) -> list:
    return [
        (product_id, f"Product {product_id}", rng.choice(CATEGORIES), round(rng.uniform(5, 250), 2))
        for product_id in range(1, 61)
    ]


def _order_volume(order_date: date, country: str, channel: str) -> float:
    """Relative chance an order happens. March Germany wholesale collapses on purpose."""
    weight = 1.0
    if channel == "wholesale":
        weight = 0.6
    if country == "DE" and channel == "wholesale":
        weight = 3.0  # Germany wholesale is normally a big business ...
        if order_date.month == 3:
            weight = 0.4  # ... until a distributor contract lapses in March.
    return weight


def _status(rng: random.Random) -> str:
    roll = rng.random()
    if roll < 0.04:
        return "test"
    if roll < 0.10:
        return "cancelled"
    return "completed"


def _orders_and_lines(rng: random.Random, customers: list, products: list) -> tuple:
    orders, lines, refunds = [], [], []
    for day in range(DAYS):
        order_date = START + timedelta(days=day)
        for _ in range(60):
            customer = rng.choice(customers)
            channel = rng.choice(CHANNELS)
            if rng.random() > _order_volume(order_date, customer[2], channel) / 3.0:
                continue
            order_id = len(orders) + 1
            status = _status(rng)
            orders.append((order_id, customer[0], order_date, channel, status))
            order_total = _add_lines(rng, order_id, channel, products, lines)
            if status == "completed" and rng.random() < 0.08:
                amount = round(order_total * rng.uniform(0.2, 1.0), 2)
                refunds.append((len(refunds) + 1, order_id, order_date + timedelta(days=rng.randint(1, 20)), amount))
    return orders, lines, refunds


def _add_lines(rng: random.Random, order_id: int, channel: str, products: list, lines: list) -> float:
    total = 0.0
    for _ in range(rng.randint(1, 4)):
        product = rng.choice(products)
        quantity = rng.randint(5, 40) if channel == "wholesale" else rng.randint(1, 3)
        unit_price = round(product[3] * (0.8 if channel == "wholesale" else 1.0), 2)
        lines.append((len(lines) + 1, order_id, product[0], quantity, unit_price))
        total += quantity * unit_price
    return total


def _load(con: duckdb.DuckDBPyConnection, table: str, rows: list, folder: Path) -> None:
    path = folder / f"{table}.csv"
    with path.open("w", newline="") as handle:
        csv.writer(handle).writerows(rows)
    con.execute(f"INSERT INTO {table} SELECT * FROM read_csv('{path}', header=false)")


def build_warehouse(path: Path) -> Path:
    """Create (or replace) the sample DuckDB warehouse at `path`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    rng = random.Random(SEED)
    customers, products = _customers(rng), _products(rng)
    orders, lines, refunds = _orders_and_lines(rng, customers, products)
    con = duckdb.connect(str(path))
    try:
        con.execute(SCHEMA_SQL)
        with tempfile.TemporaryDirectory() as folder:
            for table, rows in [("customers", customers), ("products", products), ("orders", orders),
                                ("order_lines", lines), ("refunds", refunds)]:
                _load(con, table, rows, Path(folder))
    finally:
        con.close()
    return path
