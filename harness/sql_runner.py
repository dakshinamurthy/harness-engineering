"""Runs model-written SQL safely: read-only, one SELECT, a timeout and a row cap.

Three layers, on purpose. The read-only connection is the real guarantee; the
statement check gives the model a clear error instead of a database one; the
timeout and row cap protect the machine and the context window.
"""

import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import duckdb

from harness.config import Limits


class QueryRejected(Exception):
    """The harness refused to run the SQL, or the database failed on it."""


@dataclass
class QueryResult:
    sql: str
    columns: list
    rows: list
    truncated: bool
    seconds: float
    warnings: list = field(default_factory=list)
    # dashboard-tile D-14, SA-9: the values bound to the `?` of `sql`, so the dashboard shows the query that
    # ran. Last and defaulted; the agent's tool output names its fields one by one and never this one.
    params: list = field(default_factory=list)


def connect(path: Path) -> duckdb.DuckDBPyConnection:
    if not path.exists():
        # A curated file comes from init-lake, the old warehouse from init-data (metric-layer D-5).
        if path.parent.name == "curated":
            raise FileNotFoundError(f"No curated file at {path}. Run: python -m harness init-lake --as-of DATE")
        raise FileNotFoundError(f"No warehouse at {path}. Run: python -m harness init-data")
    config = {"autoload_known_extensions": False, "autoinstall_known_extensions": False}
    con = duckdb.connect(str(path), read_only=True, config=config)
    _confine_to(con, _readable_root(path))
    return con


def _readable_root(path: Path) -> Path:
    """The folder model-written SQL may read: the lake root for a curated file, else the file's own folder."""
    if path.parent.name == "curated":
        return path.resolve().parent.parent
    return path.resolve().parent


def _confine_to(con: duckdb.DuckDBPyConnection, root: Path) -> None:
    # read_only guards only the database file; without this, read_text() or httpfs reach any
    # local file or URL (issue 0001, security review F-1). lock_configuration stops SQL undoing it.
    con.execute("SET allowed_directories = ?", [[f"{root}/"]])
    con.execute("SET enable_external_access = false")
    con.execute("SET lock_configuration = true")


def check_statement(sql: str) -> None:
    """Allow exactly one SELECT (WITH ... SELECT counts). Uses DuckDB's own parser."""
    try:
        statements = duckdb.extract_statements(sql)
    except duckdb.Error as error:
        raise QueryRejected(f"SQL does not parse: {error}") from error
    if len(statements) != 1:
        raise QueryRejected(f"Send exactly one statement; got {len(statements)}.")
    if statements[0].type != duckdb.StatementType.SELECT:
        raise QueryRejected(f"Only SELECT queries are allowed; got {statements[0].type.name}.")


def run_query(con: duckdb.DuckDBPyConnection, sql: str, limits: Limits, params: list | None = None) -> QueryResult:
    """Run one SELECT; `params` bind the `?` in SQL the harness wrote (metric-layer D-11)."""
    check_statement(sql)
    timer = threading.Timer(limits.query_timeout_seconds, con.interrupt)
    started = time.monotonic()
    timer.start()
    try:
        cursor = con.execute(sql) if params is None else con.execute(sql, params)
        rows = cursor.fetchmany(limits.max_rows_fetched + 1)
        columns = [description[0] for description in cursor.description]
    except duckdb.InterruptException as error:
        raise QueryRejected(f"Query stopped after {limits.query_timeout_seconds}s. Filter or aggregate more.") from error
    except duckdb.Error as error:
        raise QueryRejected(f"{type(error).__name__}: {error}") from error
    finally:
        timer.cancel()
    truncated = len(rows) > limits.max_rows_fetched
    # A copy, so a caller that changes its list afterwards cannot change what is recorded as run (SA-9).
    return QueryResult(sql, columns, rows[: limits.max_rows_fetched], truncated, time.monotonic() - started,
                       params=list(params or []))
