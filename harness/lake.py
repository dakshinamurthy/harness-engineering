"""Builds the lake: raw Parquet stored by arrival day, a cleaned layer, then the curated file.

Design: .sdlc/lakehouse-data/technical-design.md (D-1, D-2, D-4, D-5, D-6, D-8, D-10).
"""

import shutil
from datetime import date
from pathlib import Path

import duckdb

from harness.curated import sql_text, write_curated
from harness.warehouse import START, build_warehouse

# Characters DuckDB's read_parquet treats as a pattern; a root holding one would read the wrong files.
GLOB_CHARACTERS = "*?[]{}"

# The only names under the lake root that a build may delete (D-4, N-1).
LAYERS = ("raw", "clean", "tmp")

# D-2: the day each row arrived, derived from columns the old warehouse already has.
ARRIVAL_SQL = {
    "customers": f"SELECT *, DATE '{START.isoformat()}' AS arrived FROM source.customers",
    "products": f"SELECT *, DATE '{START.isoformat()}' AS arrived FROM source.products",
    "orders": "SELECT *, order_date AS arrived FROM source.orders",
    "order_lines": ("SELECT order_lines.*, orders.order_date AS arrived "
                    "FROM source.order_lines JOIN source.orders USING (order_id)"),
    "refunds": "SELECT *, refund_date AS arrived FROM source.refunds",
}


class LakeError(Exception):
    """A lake build that was refused; the message is one line for the command to print."""


def parse_as_of(text: str) -> date:
    """Turn the user's text into a date, so only a date object ever reaches SQL or a path (D-8, I-8)."""
    try:
        # The round trip refuses what fromisoformat or strptime alone let through:
        # 20260301 and 2026-W13-2 (fromisoformat), 2026-3-1 (strptime).
        as_of = date.fromisoformat(text)
        if as_of.isoformat() != text:
            raise ValueError(text)
    except ValueError:
        raise LakeError(f"{text!r} is not a date; use YYYY-MM-DD, {START.isoformat()} or later") from None
    _refuse_early(as_of)
    return as_of


def build_lake(root: Path, as_of: date | None = None) -> Path:
    """Build all three layers under `root`; return the curated file for `as_of` (default: the last arrival day)."""
    if as_of is not None:
        # D-10: checked here too, before anything is written, so it holds for any caller.
        _refuse_bad_date(as_of)
    root = _safe_root(root)
    clean = build_layers(root)
    if as_of is None:
        as_of = _latest_arrival(root / "raw")
    return write_curated(clean, root / "curated" / f"as_of={as_of.isoformat()}.duckdb", as_of)


def curated_file(root: Path, as_of: date | None) -> tuple[Path, date]:
    """The curated file the agent reads: exactly `as_of=YYYY-MM-DD.duckdb`, the newest when no date is given (D-5).

    Only regular files count, never a link (F-3): a link could point the agent outside the lake.
    """
    found = {}
    folder = root / "curated"
    for path in folder.glob("as_of=*.duckdb") if folder.is_dir() else []:
        day = _file_date(path.name)
        if day is not None and path.is_file() and not path.is_symlink():
            found[day] = path
    wanted = as_of if as_of is not None else max(found, default=None)
    if wanted is None or wanted not in found:
        shown = wanted.isoformat() if wanted is not None else "DATE"
        raise LakeError(f"No curated file for {shown} in {folder}. Run: python -m harness init-lake --as-of {shown}")
    return found[wanted], wanted


def _file_date(name: str) -> date | None:
    text = name.removeprefix("as_of=").removesuffix(".duckdb")
    try:
        day = date.fromisoformat(text)
    except ValueError:
        return None
    return day if day.isoformat() == text else None


def _refuse_bad_date(as_of: date) -> None:
    # A datetime is a date subclass but prints with a time, which would reach SQL and the file name (I-8).
    if type(as_of) is not date:
        raise LakeError(f"{as_of!r} is not a plain date; pass a datetime.date")
    _refuse_early(as_of)


def _safe_root(root: Path) -> Path:
    """Refuse a lake root that would send writes or reads somewhere else (N-1); return it resolved."""
    # Only the root itself: its parents may be links (macOS /tmp is one) and that is not ours to judge.
    if root.is_symlink():
        raise LakeError(f"{root} is a symlink; the lake root must be a real folder")
    if root.exists() and not root.is_dir():
        raise LakeError(f"{root} is not a folder; the lake root must be a real folder")
    resolved = root.resolve()
    found = sorted(set(GLOB_CHARACTERS) & set(str(resolved)))
    if found:
        raise LakeError(f"{resolved} holds the glob character(s) {''.join(found)}; choose a lake folder without them")
    if (resolved / "curated").is_symlink():
        raise LakeError(f"{resolved / 'curated'} is a symlink; the lake's curated folder must be a real folder")
    return resolved


def _refuse_early(as_of: date) -> None:
    if as_of < START:
        raise LakeError(f"{as_of.isoformat()} is before the first day of data; "
                        f"use {START.isoformat()} or later")


def _latest_arrival(raw: Path) -> date:
    # D-5 names each raw folder arrived=YYYY-MM-DD, so the folders themselves give the last day.
    days = [folder.name.removeprefix("arrived=") for folder in raw.glob("*/arrived=*")]
    return date.fromisoformat(max(days))


def build_layers(root: Path) -> Path:
    """Replace the raw and cleaned layers under `root` and return the cleaned folder."""
    root = root.resolve()
    _refuse_unsafe_layers(root)
    temporary = root / "tmp"
    if temporary.exists():
        shutil.rmtree(temporary)
    temporary.mkdir(parents=True)
    try:
        # The new layers are written whole in tmp/ first, so a build that fails partway
        # leaves the old raw/ and clean/ in place and curated files still read (review N-e).
        _write_layers(temporary)
        _swap_in(temporary, root)
    finally:
        shutil.rmtree(temporary)
    return root / "clean"


def _write_layers(temporary: Path) -> None:
    # D-1: the old generator runs untouched, into a folder this build owns and removes.
    source = build_warehouse(temporary / "warehouse.duckdb")
    con = duckdb.connect()
    try:
        con.execute(f"ATTACH {sql_text(source)} AS source (READ_ONLY)")
        _write_raw(con, temporary / "raw")
        _write_clean(con, temporary)
    finally:
        con.close()


def _swap_in(temporary: Path, root: Path) -> None:
    # Renames within one folder are near-instant, so readers see the old layer or the new one;
    # the old one is parked in tmp/ and removed with it.
    for name in ("raw", "clean"):
        parked = temporary / f"old_{name}"
        if (root / name).exists():
            (root / name).rename(parked)
        try:
            (temporary / name).rename(root / name)
        except OSError:
            # Put the old layer back before tmp/ (and the parked copy in it) is removed.
            if parked.exists():
                parked.rename(root / name)
            raise


def _refuse_unsafe_layers(root: Path) -> None:
    # Deleting or writing through a link would reach outside the lake root (N-1);
    # a plain file is refused too, so the command prints one line, not a traceback (D-10).
    for name in LAYERS:
        layer = root / name
        if layer.is_symlink():
            raise LakeError(f"{layer} is a symlink; the lake's {name} folder must be a real folder")
        if layer.exists() and not layer.is_dir():
            raise LakeError(f"{layer} is a file; the lake's {name} folder must be a real folder")


def _write_raw(con: duckdb.DuckDBPyConnection, raw: Path) -> None:
    raw.mkdir()
    for table, select in ARRIVAL_SQL.items():
        con.execute(f"COPY ({select}) TO {sql_text(raw / table)} (FORMAT parquet, PARTITION_BY (arrived))")


def _write_clean(con: duckdb.DuckDBPyConnection, root: Path) -> None:
    for table in ARRIVAL_SQL:
        folder = root / "clean" / table
        folder.mkdir(parents=True)
        con.execute(f"COPY ({_clean_select(root / 'raw', table)}) "
                    f"TO {sql_text(folder / f'{table}.parquet')} (FORMAT parquet)")


def _clean_select(raw: Path, table: str) -> str:
    """D-6: cleaning is only the removal of test orders and their lines."""
    real_orders = f"SELECT order_id FROM {_raw_rows(raw, 'orders')} WHERE status <> 'test'"
    if table == "orders":
        return f"SELECT * FROM {_raw_rows(raw, table)} WHERE status <> 'test'"
    if table == "order_lines":
        return f"SELECT * FROM {_raw_rows(raw, table)} WHERE order_id IN ({real_orders})"
    return f"SELECT * FROM {_raw_rows(raw, table)}"


def _raw_rows(raw: Path, table: str) -> str:
    return f"read_parquet({sql_text(raw / table / '*' / '*.parquet')}, hive_partitioning=true)"
