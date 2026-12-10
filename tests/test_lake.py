"""The lake's raw and cleaned layers (lakehouse-data T-001, TC-01 to TC-04)."""

from datetime import date, datetime
from pathlib import Path

import duckdb
import pytest

from harness import lake
from harness.__main__ import main
from harness.sql_runner import connect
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


# The curated file (T-002, TC-05 to TC-10)

MARCH = "status = 'completed' AND order_date BETWEEN DATE '2026-03-01' AND DATE '2026-03-31'"


@pytest.fixture(scope="module")
def curated_files(tmp_path_factory):
    root = tmp_path_factory.mktemp("curated_parent") / "lake"
    days = [date(2026, 3, 31), date(2026, 4, 15), date(2026, 4, 30), date(2026, 5, 20)]
    return {day: lake.build_lake(root, day) for day in days}


def rows(path: Path, sql: str) -> list:
    con = connect(path)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


def march_figures(path: Path) -> tuple:
    return rows(path, "SELECT ROUND(SUM(net_amount), 2), ROUND(SUM(gross_amount), 2), "
                      f"ROUND(SUM(refunded_amount), 2) FROM fact_orders WHERE {MARCH}")[0]


# TC-05 (D-8)

def test_a_lake_root_with_a_single_quote_builds_and_reads(tmp_path):
    path = lake.build_lake(tmp_path / "o'brien's lake", date(2026, 3, 31))
    assert float(march_figures(path)[0]) == 833156.14
    assert rows(path, "SELECT COUNT(*) FROM dim_date")[0][0] == 90


# TC-06 (R-001)

def test_curated_counts_equal_the_old_warehouse_less_test_orders(curated_files, warehouse_path):
    old = warehouse_counts(warehouse_path)
    old_con = duckdb.connect(str(warehouse_path), read_only=True)
    try:
        test_lines = old_con.execute("SELECT COUNT(*) FROM order_lines JOIN orders USING (order_id) "
                                     "WHERE status = 'test'").fetchone()[0]
    finally:
        old_con.close()
    views = {"dim_customer": old["customers"], "dim_product": old["products"],
             "fact_orders": old["orders"] - 85, "fact_order_lines": old["order_lines"] - test_lines,
             "fact_refunds": old["refunds"]}
    path = curated_files[date(2026, 5, 20)]
    assert test_lines > 0
    assert {view: rows(path, f"SELECT COUNT(*) FROM {view}")[0][0] for view in views} == views


def test_the_curated_file_holds_exactly_the_seven_views(curated_files):
    names = rows(curated_files[date(2026, 5, 20)],
                 "SELECT table_name, table_type FROM information_schema.tables ORDER BY 1")
    assert names == [(name, "VIEW") for name in
                     ["dim_customer", "dim_date", "dim_product", "fact_order_lines",
                      "fact_orders", "fact_refunds", "freshness"]]


# TC-07 (R-004)

def test_march_net_revenue_moves_as_refunds_arrive(curated_files):
    end_of_march = [float(figure) for figure in march_figures(curated_files[date(2026, 3, 31)])]
    end_of_april = [float(figure) for figure in march_figures(curated_files[date(2026, 4, 30)])]
    assert end_of_march == [833156.14, 869165.25, 36009.11]
    assert end_of_april == [816112.09, 869165.25, 53053.16]


def test_an_order_with_no_refund_has_zero_not_null(curated_files):
    path = curated_files[date(2026, 3, 31)]
    assert rows(path, "SELECT COUNT(*) FROM fact_orders WHERE refunded_amount IS NULL "
                      "OR gross_amount IS NULL OR net_amount IS NULL")[0][0] == 0
    assert rows(path, "SELECT COUNT(*) FROM fact_orders WHERE refunded_amount = 0")[0][0] > 0


def test_line_revenue_is_quantity_times_unit_price(curated_files):
    path = curated_files[date(2026, 3, 31)]
    assert rows(path, "SELECT COUNT(*) FROM fact_order_lines "
                      "WHERE line_revenue <> quantity * unit_price")[0][0] == 0


# TC-08 (R-005)

@pytest.mark.parametrize("write", ["CREATE TABLE scratch (i INTEGER)",
                                   "INSERT INTO fact_refunds VALUES (1, 1, DATE '2026-01-01', 1)"])
def test_a_write_through_the_agents_connection_is_refused(curated_files, write):
    con = connect(curated_files[date(2026, 4, 30)])
    try:
        with pytest.raises(duckdb.Error):
            con.execute(write)
        assert con.execute("SELECT COUNT(*) FROM fact_orders").fetchone()[0] == 2207
    finally:
        con.close()


# TC-09 (R-006)

def test_april_is_complete_only_once_its_last_day_has_arrived(curated_files):
    complete = "SELECT month, BOOL_AND(month_is_complete) FROM dim_date GROUP BY month ORDER BY month"
    mid_april = dict(rows(curated_files[date(2026, 4, 15)], complete))
    end_of_april = dict(rows(curated_files[date(2026, 4, 30)], complete))
    assert mid_april[date(2026, 3, 1)] is True and mid_april[date(2026, 4, 1)] is False
    assert end_of_april[date(2026, 4, 1)] is True


def test_dim_date_runs_from_the_first_day_to_the_as_of_date(curated_files):
    path = curated_files[date(2026, 4, 15)]
    assert rows(path, "SELECT MIN(date), MAX(date), COUNT(*) FROM dim_date")[0] == (
        date(2026, 1, 1), date(2026, 4, 15), 105)
    assert rows(path, "SELECT week, month, quarter, year FROM dim_date WHERE date = DATE '2026-04-15'")[0] == (
        date(2026, 4, 13), date(2026, 4, 1), 2, 2026)


def test_freshness_shows_each_tables_latest_arrival_as_of_the_date(curated_files):
    mid_april = {name: (latest, count) for name, latest, count
                 in rows(curated_files[date(2026, 4, 15)], "SELECT * FROM freshness")}
    full = {name: (latest, count) for name, latest, count
            in rows(curated_files[date(2026, 5, 20)], "SELECT * FROM freshness")}
    assert sorted(mid_april) == sorted(TABLES)
    assert mid_april["refunds"][0] <= date(2026, 4, 15) and mid_april["refunds"][1] == 108
    assert mid_april["orders"] == (date(2026, 4, 15), 1936)
    assert full["refunds"] == (date(2026, 5, 14), 145)
    assert full["customers"][0] == date(2026, 1, 1)


# TC-10 (R-007, R-008)

def test_building_twice_gives_the_same_file_and_figures(tmp_path):
    first = lake.build_lake(tmp_path / "lake", date(2026, 4, 30))
    figures = march_figures(first)
    second = lake.build_lake(tmp_path / "lake", date(2026, 4, 30))
    assert second == first
    assert march_figures(second) == figures


def test_with_no_date_the_lake_is_as_of_the_last_arrival_day(tmp_path):
    path = lake.build_lake(tmp_path / "lake")
    assert path == (tmp_path / "lake").resolve() / "curated" / "as_of=2026-05-14.duckdb"
    assert rows(path, "SELECT COUNT(*) FROM fact_refunds")[0][0] == 145


def test_a_build_leaves_curated_files_for_other_dates_alone(curated_files):
    assert sorted(path.name for path in curated_files[date(2026, 3, 31)].parent.iterdir()) == [
        "as_of=2026-03-31.duckdb", "as_of=2026-04-15.duckdb",
        "as_of=2026-04-30.duckdb", "as_of=2026-05-20.duckdb"]


def test_a_date_before_the_data_is_refused_and_nothing_is_written(tmp_path):
    root = tmp_path / "lake"
    with pytest.raises(lake.LakeError, match="2026-01-01"):
        lake.build_lake(root, date(2025, 12, 31))
    assert list(tmp_path.iterdir()) == []


def test_a_symlinked_curated_folder_is_refused(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    root = tmp_path / "lake"
    root.mkdir()
    (root / "curated").symlink_to(outside, target_is_directory=True)
    with pytest.raises(lake.LakeError, match="curated"):
        lake.build_lake(root, date(2026, 3, 31))
    assert list(outside.iterdir()) == []
    assert sorted(entry.name for entry in root.iterdir()) == ["curated"]


# The command (T-003, TC-11 and TC-12)

def lake_command(monkeypatch, tmp_path, *arguments) -> None:
    """Point `harness init-lake` at a config whose warehouse sits in tmp_path/data, with a profile that needs no key."""
    shipped = (Path(__file__).resolve().parent.parent / "harness.toml").read_text()
    # Without this check a changed harness.toml would send the test's build into the real data/ folder.
    assert 'path = "data/warehouse.duckdb"' in shipped
    config_file = tmp_path / "harness.toml"
    config_file.write_text(shipped.replace('path = "data/warehouse.duckdb"', f'path = "{tmp_path}/data/warehouse.duckdb"'))
    monkeypatch.setattr("sys.argv", ["harness", "--config", str(config_file), "--model", "local",
                                     "init-lake", *arguments])


# TC-11 (R-007)

def test_the_command_builds_the_lake_and_prints_the_curated_file(monkeypatch, tmp_path, capsys):
    lake_command(monkeypatch, tmp_path, "--as-of", "2026-03-31")
    assert main() == 0
    printed = capsys.readouterr()
    curated = tmp_path.resolve() / "data" / "lake" / "curated" / "as_of=2026-03-31.duckdb"
    assert printed.out == f"Lake written to {curated}\n" and printed.err == ""
    assert float(march_figures(curated)[0]) == 833156.14
    assert sorted(entry.name for entry in (tmp_path / "data").iterdir()) == ["lake"]


def test_the_command_with_no_date_uses_the_last_arrival_day(monkeypatch, tmp_path, capsys):
    lake_command(monkeypatch, tmp_path)
    assert main() == 0
    assert capsys.readouterr().out.strip().endswith("as_of=2026-05-14.duckdb")


# TC-12 (R-008)

@pytest.mark.parametrize("text", ["2025-12-31", "not-a-date"])
def test_the_command_refuses_a_bad_date_in_one_line_and_writes_nothing(monkeypatch, tmp_path, capsys, text):
    lake_command(monkeypatch, tmp_path, "--as-of", text)
    assert main() == 1
    printed = capsys.readouterr()
    assert printed.out == "" and printed.err.count("\n") == 1
    assert printed.err.startswith("harness: error: ") and "2026-01-01" in printed.err
    assert sorted(entry.name for entry in tmp_path.iterdir()) == ["harness.toml"]


# Review fix round (security F-1, F-2, F-3, F-8; code review N-a, N-b, N-c, N-d, N-h)

@pytest.mark.parametrize("text", ["20260301", "2026-W13-2", "2026-3-1"])
def test_parse_as_of_accepts_only_the_dashed_form(text):
    with pytest.raises(lake.LakeError, match="YYYY-MM-DD"):
        lake.parse_as_of(text)


def test_build_lake_refuses_a_datetime_and_writes_nothing(tmp_path):
    with pytest.raises(lake.LakeError, match="date"):
        lake.build_lake(tmp_path / "lake", datetime(2026, 3, 31, 12, 0))
    assert list(tmp_path.iterdir()) == []


def test_a_symlinked_lake_root_is_refused(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (tmp_path / "lake").symlink_to(outside, target_is_directory=True)
    with pytest.raises(lake.LakeError, match="symlink"):
        lake.build_lake(tmp_path / "lake", date(2026, 3, 31))
    assert list(outside.iterdir()) == []


@pytest.mark.parametrize("name", ["la*ke", "la?ke", "la[k]e", "la{k}e"])
def test_a_lake_root_with_glob_characters_is_refused(tmp_path, name):
    with pytest.raises(lake.LakeError, match="glob"):
        lake.build_lake(tmp_path / name, date(2026, 3, 31))
    assert list(tmp_path.iterdir()) == []


def test_a_lake_root_that_is_a_file_is_refused(tmp_path):
    (tmp_path / "lake").write_text("not a folder")
    with pytest.raises(lake.LakeError, match="not a folder"):
        lake.build_lake(tmp_path / "lake", date(2026, 3, 31))
    assert (tmp_path / "lake").read_text() == "not a folder"


def test_the_command_prints_one_line_for_a_disk_error(monkeypatch, tmp_path, capsys):
    def full_disk(root, as_of):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr("harness.__main__.build_lake", full_disk)
    lake_command(monkeypatch, tmp_path, "--as-of", "2026-03-31")
    assert main() == 1
    printed = capsys.readouterr()
    assert printed.out == "" and printed.err.count("\n") == 1
    assert printed.err.startswith("harness: error: OSError: ") and "No space left" in printed.err


def test_the_command_prints_one_line_for_a_database_error(monkeypatch, tmp_path, capsys):
    def broken(root, as_of):
        raise duckdb.IOException("could not write file")
    monkeypatch.setattr("harness.__main__.build_lake", broken)
    lake_command(monkeypatch, tmp_path, "--as-of", "2026-03-31")
    assert main() == 1
    printed = capsys.readouterr()
    assert printed.err == "harness: error: IOException: could not write file\n"


# Follow-up: a rebuild that fails keeps the layers it was replacing (code review N-e)

def test_a_failed_rebuild_keeps_the_old_layers_and_curated_files_working(monkeypatch, tmp_path):
    root = tmp_path / "lake"
    curated = lake.build_lake(root, date(2026, 3, 31))
    before = march_figures(curated)

    def broken(con, root):
        raise duckdb.IOException("disk gave up halfway")
    monkeypatch.setattr(lake, "_write_clean", broken)
    with pytest.raises(duckdb.IOException):
        lake.build_layers(root)
    assert sorted(entry.name for entry in root.iterdir()) == ["clean", "curated", "raw"]
    assert march_figures(curated) == before
    assert scalar(f"SELECT COUNT(*) FROM {raw_rows(root, 'orders')}") == 2292


def test_a_failed_swap_puts_the_old_layer_back(monkeypatch, tmp_path):
    root = tmp_path / "lake"
    curated = lake.build_lake(root, date(2026, 3, 31))
    before = march_figures(curated)
    real_rename = Path.rename

    def rename(self, target):
        if Path(target) == root.resolve() / "clean" and self.parent.name == "tmp" and self.name == "clean":
            raise OSError("rename refused")
        return real_rename(self, target)
    monkeypatch.setattr(Path, "rename", rename)
    with pytest.raises(OSError, match="rename refused"):
        lake.build_layers(root)
    assert sorted(entry.name for entry in root.iterdir()) == ["clean", "curated", "raw"]
    assert march_figures(curated) == before


# metric-layer TC-041 (R-006, R-013, D-10)

def test_order_lines_carry_their_orders_date_status_channel_and_customer(curated_files):
    path = curated_files[date(2026, 4, 30)]
    columns = [name for name, *_ in rows(path, "DESCRIBE fact_order_lines")]
    assert columns[-4:] == ["order_date", "status", "channel", "customer_id"]
    mismatched = rows(path, "SELECT COUNT(*) FROM fact_order_lines l JOIN fact_orders o USING (order_id) "
                            "WHERE l.order_date <> o.order_date OR l.status <> o.status "
                            "OR l.channel <> o.channel OR l.customer_id <> o.customer_id")
    unmatched = rows(path, "SELECT COUNT(*) FROM fact_order_lines WHERE order_id NOT IN "
                           "(SELECT order_id FROM fact_orders)")
    assert mismatched[0][0] == 0 and unmatched[0][0] == 0


def test_dim_date_stops_at_the_last_arrival_day_for_a_later_as_of(tmp_path):
    path = lake.build_lake(tmp_path / "lake", date(2030, 1, 1))
    assert rows(path, "SELECT MIN(date), MAX(date) FROM dim_date")[0] == (date(2026, 1, 1), date(2026, 5, 14))


def test_a_stale_wal_beside_the_curated_file_is_removed_before_writing(tmp_path, monkeypatch):
    # DuckDB 2.0.1 drops a foreign .wal by itself, so the check is on order: gone before the file opens.
    root = tmp_path / "lake"
    path = lake.build_lake(root, date(2026, 4, 30))
    wal = path.with_name(path.name + ".wal")
    wal.write_bytes(b"not a real write-ahead log")
    seen_at_open = []
    real_connect = duckdb.connect

    def watching_connect(database=":memory:", *arguments, **options):
        if str(database) == str(path):
            seen_at_open.append(wal.exists())
        return real_connect(database, *arguments, **options)

    monkeypatch.setattr("harness.curated.duckdb.connect", watching_connect)
    assert lake.build_lake(root, date(2026, 4, 30)) == path
    assert seen_at_open == [False]
    assert float(march_figures(path)[0]) == 816112.09
