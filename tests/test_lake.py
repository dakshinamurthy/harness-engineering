"""The lake's raw and cleaned layers (lakehouse-data T-001, TC-01 to TC-04)."""

from datetime import date
from pathlib import Path

import duckdb
import pytest

from harness import lake
from harness.warehouse import build_warehouse

TABLES = ["customers", "products", "orders", "order_lines", "refunds"]


@pytest.fixture(scope="module")
def lake_root(tmp_path_factory):
    root = tmp_path_factory.mktemp("lake_parent") / "lake"
    lake.build_layers(root)
    return root


def scalar(sql: str):
    con = duckdb.connect()
    try:
        return con.execute(sql).fetchone()[0]
    finally:
        con.close()


def raw_rows(root: Path, table: str) -> str:
    return f"read_parquet('{root}/raw/{table}/*/*.parquet', hive_partitioning=true)"


def clean_rows(root: Path, table: str) -> str:
    return f"read_parquet('{root}/clean/{table}/{table}.parquet')"


def warehouse_counts(path: Path) -> dict:
    con = duckdb.connect(str(path), read_only=True)
    try:
        return {table: con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in TABLES}
    finally:
        con.close()


# TC-01 (R-002)

def test_raw_orders_keep_every_row_test_orders_included(lake_root):
    assert scalar(f"SELECT COUNT(*) FROM {raw_rows(lake_root, 'orders')}") == 2292
    assert scalar(f"SELECT COUNT(*) FROM {raw_rows(lake_root, 'orders')} WHERE status = 'test'") == 85


def test_only_refunds_arrive_on_2026_05_14(lake_root):
    arrived_that_day = [table for table in TABLES
                        if (lake_root / "raw" / table / "arrived=2026-05-14").is_dir()]
    assert arrived_that_day == ["refunds"]


def test_customers_and_products_arrive_on_the_first_day(lake_root):
    for table in ["customers", "products"]:
        folders = [folder.name for folder in (lake_root / "raw" / table).iterdir()]
        assert folders == ["arrived=2026-01-01"]


# TC-02 (R-003)

def test_cleaned_orders_drop_test_orders_only(lake_root):
    orders = clean_rows(lake_root, "orders")
    assert scalar(f"SELECT COUNT(*) FROM {orders}") == 2207
    assert scalar(f"SELECT COUNT(*) FROM {orders} WHERE status = 'test'") == 0
    assert scalar(f"SELECT COUNT(*) FROM {orders} WHERE status = 'cancelled'") > 0


def test_cleaned_cancelled_orders_match_raw(lake_root):
    cancelled = "SELECT COUNT(*) FROM {rows} WHERE status = 'cancelled'"
    assert (scalar(cancelled.format(rows=clean_rows(lake_root, "orders")))
            == scalar(cancelled.format(rows=raw_rows(lake_root, "orders"))))


def test_no_cleaned_line_belongs_to_a_test_order(lake_root):
    test_orders = f"SELECT order_id FROM {raw_rows(lake_root, 'orders')} WHERE status = 'test'"
    lines = clean_rows(lake_root, "order_lines")
    assert scalar(f"SELECT COUNT(*) FROM {lines} WHERE order_id IN ({test_orders})") == 0
    assert scalar(f"SELECT COUNT(*) FROM {lines}") > 0


def test_cleaned_rows_keep_their_arrival_day(lake_root):
    for table in TABLES:
        missing = scalar(f"SELECT COUNT(*) FROM {clean_rows(lake_root, table)} WHERE arrived IS NULL")
        assert missing == 0, table


# TC-03 (R-008)

@pytest.mark.parametrize("text", ["not-a-date", "2025-12-31"])
def test_parse_as_of_refuses_and_names_the_first_valid_day(text):
    with pytest.raises(lake.LakeError, match="2026-01-01"):
        lake.parse_as_of(text)


def test_parse_as_of_accepts_the_first_day_and_days_after_the_data():
    assert lake.parse_as_of("2026-01-01") == date(2026, 1, 1)
    assert lake.parse_as_of("2026-06-30") == date(2026, 6, 30)


# TC-04 (R-009, N-1, D-4)

def test_old_warehouse_is_unchanged_by_a_lake_build(warehouse_path, tmp_path):
    before = warehouse_counts(warehouse_path)
    lake.build_layers(tmp_path / "lake")
    assert warehouse_counts(warehouse_path) == before
    assert warehouse_counts(build_warehouse(tmp_path / "again" / "warehouse.duckdb")) == before


def test_build_returns_the_clean_folder_and_leaves_no_tmp(lake_root):
    assert lake.build_layers(lake_root) == lake_root.resolve() / "clean"
    assert sorted(entry.name for entry in lake_root.iterdir()) == ["clean", "raw"]


def test_build_writes_nothing_beside_the_lake_root(lake_root):
    assert [entry.name for entry in lake_root.parent.iterdir()] == ["lake"]


def test_rebuild_keeps_other_entries_in_the_root(tmp_path):
    root = tmp_path / "lake"
    (root / "curated").mkdir(parents=True)
    (root / "curated" / "keep.txt").write_text("kept")
    lake.build_layers(root)
    assert (root / "curated" / "keep.txt").read_text() == "kept"


@pytest.mark.parametrize("name", ["raw", "clean", "tmp"])
def test_a_symlink_in_place_of_a_layer_is_refused(tmp_path, name):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "precious.txt").write_text("precious")
    root = tmp_path / "lake"
    root.mkdir()
    (root / name).symlink_to(outside, target_is_directory=True)
    with pytest.raises(lake.LakeError, match=name):
        lake.build_layers(root)
    assert (outside / "precious.txt").read_text() == "precious"
    assert sorted(entry.name for entry in root.iterdir()) == [name]


@pytest.mark.parametrize("name", ["raw", "clean", "tmp"])
def test_a_plain_file_in_place_of_a_layer_is_refused(tmp_path, name):
    root = tmp_path / "lake"
    root.mkdir()
    (root / name).write_text("not a folder")
    with pytest.raises(lake.LakeError, match=name):
        lake.build_layers(root)
    assert (root / name).read_text() == "not a folder"
    assert sorted(entry.name for entry in root.iterdir()) == [name]
