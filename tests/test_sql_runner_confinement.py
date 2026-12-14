"""run_sql's connection reaches only the lake (issue 0001, security review F-1).

read_only protects only the database file; these pin the confinement that keeps
model-written SQL away from other local files and the network.
"""

from datetime import date

import duckdb
import pytest

from harness.config import Limits
from harness.sql_runner import QueryRejected, connect, run_query

MAY_14 = date(2026, 5, 14)


@pytest.fixture
def secret_outside(tmp_path_factory):
    path = tmp_path_factory.mktemp("outside") / "secret.txt"
    path.write_text("not for the model")
    return path


@pytest.fixture
def lake(curated_lake):
    connection = connect(curated_lake[MAY_14])
    yield connection
    connection.close()


def test_reading_a_file_outside_the_lake_is_rejected(lake, secret_outside):
    with pytest.raises(QueryRejected, match="Permission"):
        run_query(lake, f"SELECT content FROM read_text('{secret_outside}')", Limits())


def test_reading_a_url_is_rejected_without_network(lake):
    with pytest.raises(QueryRejected, match="Permission"):
        run_query(lake, "SELECT * FROM read_csv('https://example.invalid/data.csv')", Limits())


def test_the_confinement_cannot_be_widened(lake):
    with pytest.raises(duckdb.Error, match="lock"):
        lake.execute("SET allowed_directories = ['/']")


def test_curated_views_still_return_rows(lake):
    result = run_query(lake, "SELECT COUNT(*) FROM fact_orders", Limits())
    assert result.rows[0][0] > 0


def test_warehouse_file_outside_reading_is_rejected(con, secret_outside):
    with pytest.raises(QueryRejected, match="Permission"):
        run_query(con, f"SELECT content FROM read_text('{secret_outside}')", Limits())
    assert run_query(con, "SELECT COUNT(*) FROM orders", Limits()).rows[0][0] > 0
