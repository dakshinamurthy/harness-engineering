"""Reads DuckDB's parsed query tree for the SQL lints (sql-lints D-1).

This module alone knows the tree's shape (DuckDB 2.0.1's `json_serialize_sql`), so a
change in that shape is fixed here. Nothing is run: the query is only parsed.
"""

import json

import duckdb

UNEXPECTED = "unexpected parse tree"
CONDITION_KEYS = ("where_clause", "having")


class UnreadableSql(Exception):
    """The query's tree could not be produced or read; the message is the short reason."""


def read(sql: str) -> dict:
    """The parsed tree of `sql`, or UnreadableSql with DuckDB's message or "unexpected parse tree"."""
    try:
        tree = _parse(sql)
    except duckdb.Error as error:
        raise UnreadableSql(" ".join(str(error).split())) from error
    if not isinstance(tree, dict):
        raise UnreadableSql(UNEXPECTED)
    if tree.get("error"):
        raise UnreadableSql(str(tree.get("error_message") or UNEXPECTED))
    if not isinstance(tree.get("statements"), list):
        raise UnreadableSql(UNEXPECTED)
    return tree


def tables_read(tree: dict) -> set:
    """Every table the query reads in a FROM or JOIN, at any depth, in lower case (R-001)."""
    return {_name(node.get("table_name")) for node in _nodes(tree) if node.get("type") == "BASE_TABLE"}


def condition_columns(tree: dict) -> set:
    """Every column in a WHERE, HAVING, JOIN ... ON or USING, at any depth, in lower case (R-002, D-5)."""
    columns = set()
    for node in _nodes(tree):
        conditions = [node.get(key) for key in CONDITION_KEYS]
        if node.get("type") == "JOIN":
            conditions.append(node.get("condition"))
            columns.update(_name(column) for column in _list(node.get("using_columns")))
        for condition in conditions:
            columns.update(_column(found) for found in _own_nodes(condition) if found.get("class") == "COLUMN_REF")
    return columns


def direct_joins(tree: dict) -> list:
    """For each join, the tables it joins directly: through nested joins, not into subqueries (R-003, D-6)."""
    return [_joined_tables(node) for node in _nodes(tree) if node.get("type") == "JOIN"]


def _parse(sql: str) -> dict:
    # D-2, D-3: parsing needs no data, so a throwaway in-memory connection; the SQL is a bound value.
    connection = duckdb.connect()
    try:
        return json.loads(connection.execute("SELECT json_serialize_sql(?)", [sql]).fetchone()[0])
    finally:
        connection.close()


def _nodes(value):
    """Every dict under `value`, itself included."""
    if isinstance(value, dict):
        yield value
        value = list(value.values())
    if isinstance(value, list):
        for item in value:
            yield from _nodes(item)


def _own_nodes(condition):
    """Every dict of a condition, stopping at a subquery written inside it."""
    # Review finding 1: a nested query's select list is not a condition. Its own WHERE, HAVING and
    # joins are still counted, because condition_columns visits every node of the tree (Q-B).
    if isinstance(condition, dict):
        yield condition
        nested = "subquery" if condition.get("class") == "SUBQUERY" else None
        condition = [value for key, value in condition.items() if key != nested]
    if isinstance(condition, list):
        for item in condition:
            yield from _own_nodes(item)


def _joined_tables(node) -> set:
    if not isinstance(node, dict):
        raise UnreadableSql(UNEXPECTED)
    if node.get("type") == "BASE_TABLE":
        return {_name(node.get("table_name"))}
    if node.get("type") == "JOIN":
        return _joined_tables(node.get("left")) | _joined_tables(node.get("right"))
    return set()


def _column(node: dict) -> str:
    # column_names is [table, column] or [column]: the last entry is the column.
    names = _list(node.get("column_names"))
    if not names:
        raise UnreadableSql(UNEXPECTED)
    return _name(names[-1])


def _list(value) -> list:
    if not isinstance(value, list):
        raise UnreadableSql(UNEXPECTED)
    return value


def _name(value) -> str:
    if not isinstance(value, str):
        raise UnreadableSql(UNEXPECTED)
    return value.lower()
