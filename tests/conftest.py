import shutil
from datetime import date
from pathlib import Path

import pytest

from harness.config import Limits
from harness.lake import build_lake
from harness.metrics import load_metrics
from harness.sql_runner import connect
from harness.tools import Toolbox
from harness.warehouse import build_warehouse
from tests.legacy_metric_sql import (PROJECT_METRICS, WAREHOUSE_AS_OF, WAREHOUSE_FAN_OUT_PAIRS,
                                     WAREHOUSE_TABLES)


@pytest.fixture(scope="session")
def warehouse_path(tmp_path_factory):
    return build_warehouse(tmp_path_factory.mktemp("data") / "warehouse.duckdb")


@pytest.fixture(scope="session")
def curated_lake(tmp_path_factory):
    """Curated files as of 2026-05-14 and 2026-04-30 in one temporary lake (metric-layer testing approach)."""
    root = tmp_path_factory.mktemp("metric_lake_parent") / "lake"
    return {day: build_lake(root, day) for day in (date(2026, 5, 14), date(2026, 4, 30))}


@pytest.fixture
def con(warehouse_path):
    connection = connect(warehouse_path)
    yield connection
    connection.close()


@pytest.fixture
def limits():
    return Limits(max_steps=8, max_tool_errors=3, max_submit_attempts=2,
                  query_timeout_seconds=2, max_rows_fetched=100, preview_rows=5)


@pytest.fixture(autouse=True)
def no_real_waiting(monkeypatch):
    """Every test's retry waits are recorded instead of slept; yields the seconds asked for (D5)."""
    asked = []
    monkeypatch.setattr("harness.model_retry.wait", asked.append)
    yield asked


@pytest.fixture
def warehouse_tables(monkeypatch):
    """The test-only table map (D-9): lints and table tools read the old warehouse's tables."""
    monkeypatch.setattr("harness.checks.TABLES", WAREHOUSE_TABLES)
    monkeypatch.setattr("harness.checks.FAN_OUT_PAIRS", WAREHOUSE_FAN_OUT_PAIRS)
    monkeypatch.setattr("harness.tools.TABLES", WAREHOUSE_TABLES)


def warehouse_toolbox(con, limits) -> Toolbox:
    """A Toolbox on the old warehouse connection, with the project's metrics."""
    return Toolbox(con, limits, load_metrics(PROJECT_METRICS), WAREHOUSE_AS_OF)


def warehouse_as_lake(root: Path, warehouse_path: Path) -> Path:
    """Make `root` look like a project whose lake holds the warehouse as its curated file.

    Tests that run ask or eval end to end with warehouse SQL keep their scripts and expected
    values; ask now reads root/data/lake (D-5) and root/metrics.toml (plan amendment 2026-12-10).
    """
    curated = root / "data" / "lake" / "curated"
    curated.mkdir(parents=True, exist_ok=True)
    copy = curated / f"as_of={WAREHOUSE_AS_OF.isoformat()}.duckdb"
    # A test about a missing warehouse passes a path that is not there; it gets no curated copy either.
    if Path(warehouse_path).exists() and not copy.exists():
        shutil.copyfile(warehouse_path, copy)
    shutil.copyfile(PROJECT_METRICS, root / "metrics.toml")
    return copy
