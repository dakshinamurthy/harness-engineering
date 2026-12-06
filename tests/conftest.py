import pytest

from harness.config import Limits
from harness.sql_runner import connect
from harness.warehouse import build_warehouse


@pytest.fixture(scope="session")
def warehouse_path(tmp_path_factory):
    return build_warehouse(tmp_path_factory.mktemp("data") / "warehouse.duckdb")


@pytest.fixture
def con(warehouse_path):
    connection = connect(warehouse_path)
    yield connection
    connection.close()


@pytest.fixture
def limits():
    return Limits(max_steps=8, max_tool_errors=3, max_submit_attempts=2,
                  query_timeout_seconds=2, max_rows_fetched=100, preview_rows=5)
