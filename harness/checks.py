"""Verification: catalog-driven lints on SQL, sanity checks on results, and the
evidence check that a submitted answer is backed by a query that actually ran.

Lints and result checks only warn: the model reads the warning and decides.
The evidence check is a hard gate: an answer that fails it is sent back.
"""

import re
from decimal import Decimal

from harness.catalog import FAN_OUT_PAIRS, METRICS, TABLES
from harness.sql_runner import QueryResult

# A submitted number must be within this fraction of a value its evidence returned.
EVIDENCE_TOLERANCE = 0.005


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def uses_metric_sql(sql: str) -> bool:
    """True when the query wraps a catalog metric verbatim, which is already correct.

    Goes with catalog.METRICS in T-004 (plan amendment 2026-12-10): the old lint test still pins it,
    and the warehouse SQL it matches never names a curated view, so it cannot quiet a curated lint.
    """
    query = _squash(sql)
    return any(_squash(metric["sql"]) in query for metric in METRICS.values())


def tables_in(sql: str) -> set:
    lowered = sql.lower()
    return {name for name in TABLES if re.search(rf"\b{name}\b", lowered)}


def lint_sql(sql: str) -> list:
    """Warn about known traps, using what the catalog says about each table."""
    if uses_metric_sql(sql):
        return []
    warnings = []
    used = tables_in(sql)
    for name in used:
        column = TABLES[name].get("required_filter")
        if column and not re.search(rf"\b{column}\b", sql.lower()):
            warnings.append(f"{name}.{column} is never filtered. {TABLES[name]['notes']}")
    for left, right in FAN_OUT_PAIRS:
        if left in used and right in used:
            warnings.append(
                f"Possible fan-out: {left} ({TABLES[left]['grain']}) and {right} "
                f"({TABLES[right]['grain']}) in one query. Aggregate each to the same grain "
                "before joining, or use query_metric."
            )
    return warnings


def check_result(result: QueryResult) -> list:
    warnings = []
    if not result.rows:
        warnings.append("The query returned no rows. Check filters and value spellings (e.g. 'EMEA', 'DE').")
    if result.truncated:
        warnings.append(f"Result cut off at {len(result.rows)} rows. Aggregate in SQL instead of fetching rows.")
    for index, column in enumerate(result.columns):
        nulls = sum(1 for row in result.rows if row[index] is None)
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
