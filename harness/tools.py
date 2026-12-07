"""The agent's tools: what it can see and do in the warehouse.

Tool specs are provider-neutral JSON Schema; each model adapter converts them.
Results are shaped for a context window: a preview and a row count, never a
full dump. Every successful query is stored under an id so an answer can cite it.
"""

import json
from dataclasses import dataclass

import duckdb

from harness import checks
from harness.catalog import METRICS, TABLES
from harness.config import Limits
from harness.sql_runner import QueryRejected, QueryResult, run_query

SUBMIT_ANSWER = "submit_answer"


def _schema(properties: dict, required: list) -> dict:
    return {"type": "object", "properties": properties, "required": required, "additionalProperties": False}


TOOL_SPECS = [
    {"name": "list_tables", "description": "List warehouse tables with their grain and row count.",
     "input_schema": _schema({}, [])},
    {"name": "describe_table",
     "description": "Columns, types, grain, notes and 3 sample rows for one table.",
     "input_schema": _schema({"table": {"type": "string"}}, ["table"])},
    {"name": "get_metric_definition",
     "description": "The agreed SQL for a business metric such as net_revenue. Wrap it rather than rewriting it.",
     "input_schema": _schema({"metric": {"type": "string"}}, ["metric"])},
    {"name": "run_sql",
     "description": "Run one read-only DuckDB SELECT. Returns a query_id, a preview of rows and warnings. "
                    "Aggregate in SQL; do arithmetic such as percent change in SQL too.",
     "input_schema": _schema({"sql": {"type": "string"},
                              "purpose": {"type": "string", "description": "What this query checks, in a few words."}},
                             ["sql", "purpose"])},
    {"name": SUBMIT_ANSWER,
     "description": "Finish with the answer. headline_value must be a number copied from a result of one of "
                    "evidence_query_ids. Every other figure in answer and caveats must come from those results too; "
                    "rounding is fine. The harness re-checks both and may send the answer back.",
     "input_schema": _schema({
         "answer": {"type": "string", "description": "Plain-language answer, two to five sentences. "
                                                       "Quote only figures the cited queries returned."},
         "headline_value": {"type": "number", "description": "The single most important number in the answer."},
         "evidence_query_ids": {"type": "array", "items": {"type": "string"},
                                "description": "Every query whose results the answer or caveats quote."},
         "caveats": {"type": "array", "items": {"type": "string"}}},
         ["answer", "headline_value", "evidence_query_ids", "caveats"])},
]


@dataclass
class ToolOutcome:
    content: str
    is_error: bool = False
    warnings: tuple = ()


def argument_problem(name: str, arguments: dict) -> str:
    """Check arguments against the tool's schema. Local models get this wrong often."""
    spec = next(spec for spec in TOOL_SPECS if spec["name"] == name)
    schema = spec["input_schema"]
    missing = [key for key in schema["required"] if key not in arguments]
    unknown = [key for key in arguments if key not in schema["properties"]]
    if missing or unknown:
        return f"Bad arguments for {name}: missing {missing or 'none'}, unknown {unknown or 'none'}."
    return ""


def _json(payload: dict) -> str:
    return json.dumps(payload, default=str)


def _preview(result: QueryResult, limit: int) -> list:
    return [[round(value, 2) if isinstance(value, float) else value for value in row] for row in result.rows[:limit]]


class Toolbox:
    """Holds the read-only connection and the queries run so far in one agent run."""

    def __init__(self, con: duckdb.DuckDBPyConnection, limits: Limits):
        self.con = con
        self.limits = limits
        self.queries: dict = {}

    def call(self, name: str, arguments: dict) -> ToolOutcome:
        handlers = {"list_tables": self.list_tables, "describe_table": self.describe_table,
                    "get_metric_definition": self.get_metric_definition, "run_sql": self.run_sql}
        if name not in handlers:
            return ToolOutcome(f"Unknown tool '{name}'. Tools: {', '.join(handlers)}, {SUBMIT_ANSWER}.", True)
        problem = argument_problem(name, arguments)
        if problem:
            return ToolOutcome(problem, True)
        return handlers[name](**arguments)

    def list_tables(self) -> ToolOutcome:
        rows = [{"table": name, "grain": info["grain"],
                 "rows": self.con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]}
                for name, info in TABLES.items()]
        return ToolOutcome(_json({"tables": rows}))

    def describe_table(self, table: str) -> ToolOutcome:
        if table not in TABLES:
            return ToolOutcome(f"No table '{table}'. Tables: {', '.join(TABLES)}.", True)
        columns = self.con.execute(f"DESCRIBE {table}").fetchall()
        sample = self.con.execute(f"SELECT * FROM {table} LIMIT 3").fetchall()
        return ToolOutcome(_json({"table": table, **TABLES[table],
                                  "columns": [{"name": c[0], "type": c[1]} for c in columns],
                                  "sample_rows": sample}))

    def get_metric_definition(self, metric: str) -> ToolOutcome:
        if metric not in METRICS:
            return ToolOutcome(f"No metric '{metric}'. Metrics: {', '.join(METRICS)}.", True)
        return ToolOutcome(_json({"metric": metric, **METRICS[metric]}))

    def run_sql(self, sql: str, purpose: str) -> ToolOutcome:
        try:
            result = run_query(self.con, sql, self.limits)
        except QueryRejected as error:
            return ToolOutcome(str(error), True)
        result.warnings = checks.lint_sql(sql) + checks.check_result(result)
        query_id = f"q{len(self.queries) + 1}"
        self.queries[query_id] = result
        return ToolOutcome(_json({
            "query_id": query_id, "purpose": purpose, "columns": result.columns,
            "row_count": len(result.rows), "truncated": result.truncated,
            "preview": _preview(result, self.limits.preview_rows), "warnings": result.warnings,
            "seconds": round(result.seconds, 3)}), warnings=tuple(result.warnings))
