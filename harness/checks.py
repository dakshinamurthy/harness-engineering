"""Verification: catalog-driven lints on SQL, sanity checks on results, and the
evidence check that a submitted answer is backed by a query that actually ran.

Lints and result checks only warn: the model reads the warning and decides.
The evidence check is a hard gate: an answer that fails it is sent back.
"""

from decimal import Decimal

from harness import sql_tree
from harness.catalog import FAN_OUT_PAIRS, TABLES
from harness.sql_runner import QueryResult

# A submitted number must be within this fraction of a value its evidence returned.
EVIDENCE_TOLERANCE = 0.005


def lint_sql(sql: str) -> list:
    """Warn about known traps, using what the catalog says about each table and what the parsed query reads."""
    try:
        tree = sql_tree.read(sql)
        used = sql_tree.tables_read(tree)
        filtered = sql_tree.condition_columns(tree)
        joins = sql_tree.direct_joins(tree)
    except sql_tree.UnreadableSql as unreadable:
        # R-007: the query has already run; an unread tree costs the lints, never the result.
        return [f"SQL lints were skipped: {unreadable}"]
    warnings = []
    # D-8: a fixed order (table name, then catalog pairs), so the model reads the same result on every run.
    for name in sorted(used & set(TABLES)):
        column = TABLES[name].get("required_filter")
        if column and column not in filtered:
            warnings.append(f"{name}.{column} is never filtered. {TABLES[name]['notes']}")
    for left, right in FAN_OUT_PAIRS:
        if any(left in joined and right in joined for joined in joins):
            warnings.append(
                f"Possible fan-out: {left} ({TABLES[left]['grain']}) and {right} "
                f"({TABLES[right]['grain']}) in one query. Aggregate each to the same grain "
                "before joining, or use query_metric."
            )
    return warnings


# query_metric's compare columns: null by design in a row whose previous_value is null (D-3).
COMPARISON_COLUMNS = ("previous_value", "change", "percent_change")


def check_result(result: QueryResult) -> list:
    return _size_warnings(result) + _null_warnings(result, result.rows)


def check_metric_result(result: QueryResult) -> list:
    """check_result for a query_metric result: a period with no previous period is not warned about.

    Its three comparison columns are null because nothing came before it, which the model cannot act
    on (docs/issues/0005, finding 4). A null beside a previous value, or in any other column, still warns.
    """
    if "previous_value" not in result.columns:
        return check_result(result)
    previous = result.columns.index("previous_value")
    return _size_warnings(result) + _null_warnings(result, [row for row in result.rows if row[previous] is not None])


def _size_warnings(result: QueryResult) -> list:
    warnings = []
    if not result.rows:
        warnings.append("The query returned no rows. Check filters and value spellings (e.g. 'EMEA', 'DE').")
    if result.truncated:
        warnings.append(f"Result cut off at {len(result.rows)} rows. Aggregate in SQL instead of fetching rows.")
    return warnings


def _null_warnings(result: QueryResult, compared_rows: list) -> list:
    """One warning per column with nulls; a comparison column counts them in `compared_rows` only."""
    warnings = []
    for index, column in enumerate(result.columns):
        rows = compared_rows if column in COMPARISON_COLUMNS else result.rows
        nulls = sum(1 for row in rows if row[index] is None)
        if nulls:
            warnings.append(f"Column '{column}' has {nulls} null value(s) out of {len(result.rows)}.")
    return warnings


def numbers_in(result: QueryResult) -> list:
    # DuckDB returns DECIMAL columns (ROUND, casts, money types) as Decimal; skipping them
    # would reject a correct answer as having no evidence. bool is an int in Python, so it is excluded.
    return [float(value) for row in result.rows for value in row
            if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool)]


def find_evidence(value: float, results: list) -> bool:
    """True when `value` matches (within tolerance) some number the evidence queries returned."""
    for result in results:
        for number in numbers_in(result):
            scale = max(abs(number), abs(value), 1e-9)
            if abs(number - value) / scale <= EVIDENCE_TOLERANCE:
                return True
    return False
