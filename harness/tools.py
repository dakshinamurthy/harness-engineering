"""The agent's tools: what it can see and do in the curated file.

Tool specs are provider-neutral JSON Schema; each model adapter converts them.
Results are shaped for a context window: a preview and a row count, never a
full dump. Every successful query is stored under an id so an answer can cite it.
"""

import json
from dataclasses import dataclass
from datetime import date

import duckdb

from harness import checks
from harness.catalog import TABLES
from harness.config import Limits
from harness.metric_query import PERIODS, run_metric
from harness.metrics import Metric
from harness.sql_runner import QueryRejected, QueryResult, run_query

SUBMIT_ANSWER = "submit_answer"
CANNOT_ANSWER = "cannot_answer"
REASON_CATEGORIES = ("not_in_data", "outside_dates", "out_of_scope")
# The one reply to any problem of form. It is fixed text: nothing the model sent is echoed
# (cant-tell-answers D-3; .sdlc/cant-tell-answers/prompt.md records it).
CANNOT_ANSWER_FORM = (f"{CANNOT_ANSWER} needs reason_category (one of {', '.join(REASON_CATEGORIES)}) and explanation "
                      "(one or two plain sentences, as text); evidence_query_ids is optional.")


def _schema(properties: dict, required: list) -> dict:
    return {"type": "object", "properties": properties, "required": required, "additionalProperties": False}


TOOL_SPECS = [
    {"name": "list_tables", "description": "List warehouse tables with their grain and row count.",
     "input_schema": _schema({}, [])},
    {"name": "describe_table",
     "description": "Columns, types, grain, notes and 3 sample rows for one table.",
     "input_schema": _schema({"table": {"type": "string"}}, ["table"])},
    {"name": "query_metric",
     "description": "Get a defined metric. The harness writes the SQL. from and to are dates (YYYY-MM-DD), both "
                    "inclusive. compare requires every. Returns a query_id, columns, a preview and warnings.",
     "input_schema": _schema({
         "metric": {"type": "string"},
         "from": {"type": "string"},
         "to": {"type": "string"},
         "slice_by": {"type": "array", "items": {"type": "string"}},
         "where": {"type": "object", "additionalProperties": {
             "anyOf": [{"type": "string"}, {"type": "array", "items": {"type": "string"}}]}},
         "every": {"type": "string", "enum": list(PERIODS)},
         "compare": {"type": "string", "enum": ["previous"]},
         "share_of_total": {"type": "boolean"}},
         ["metric", "from", "to"])},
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
    {"name": CANNOT_ANSWER,
     "description": "Finish when the data cannot answer the question. reason_category is not_in_data, outside_dates "
                    "(dates before the data starts, after the as-of date, or for which no data has arrived yet) or "
                    "out_of_scope. explanation is one or two plain sentences; quote only figures a cited query "
                    "returned.",
     "input_schema": _schema({
         "reason_category": {"type": "string", "enum": list(REASON_CATEGORIES)},
         "explanation": {"type": "string", "description": "One or two plain sentences saying why. "
                                                          "Quote only figures a cited query returned."},
         "evidence_query_ids": {"type": "array", "items": {"type": "string"},
                                "description": "Optional: queries that show the gap."}},
         ["reason_category", "explanation"])},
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


def cannot_answer_problem(arguments) -> str:
    """The form line when a cannot_answer call is not well formed, else "". Never raises.

    Only one provider enforces the schema, so any JSON value can arrive in any field: each type
    is checked before its value is read (security review F-3 of cant-tell-answers).
    """
    fields = {"reason_category", "explanation", "evidence_query_ids"}
    if not isinstance(arguments, dict) or not set(arguments) <= fields:
        return CANNOT_ANSWER_FORM
    category, explanation = arguments.get("reason_category"), arguments.get("explanation")
    if not isinstance(category, str) or category not in REASON_CATEGORIES:
        return CANNOT_ANSWER_FORM
    if not isinstance(explanation, str) or not explanation.strip():
        return CANNOT_ANSWER_FORM
    cited = arguments.get("evidence_query_ids", [])
    if not isinstance(cited, list) or not all(isinstance(query_id, str) for query_id in cited):
        return CANNOT_ANSWER_FORM
    return ""


def _json(payload: dict) -> str:
    return json.dumps(payload, default=str)


def _preview(result: QueryResult, limit: int) -> list:
    return [[round(value, 2) if isinstance(value, float) else value for value in row] for row in result.rows[:limit]]


class Toolbox:
    """Holds the read-only connection and the queries run so far in one agent run."""

    def __init__(self, con: duckdb.DuckDBPyConnection, limits: Limits, metrics: dict[str, Metric], as_of: date):
        self.con = con
        self.limits = limits
        self.metrics = metrics
        self.as_of = as_of
        self.queries: dict = {}
        self.metric_query_ids: set = set()

    def call(self, name: str, arguments: dict) -> ToolOutcome:
        handlers = {"list_tables": self.list_tables, "describe_table": self.describe_table,
                    "query_metric": self.query_metric, "run_sql": self.run_sql}
        if name not in handlers:
            return ToolOutcome(f"Unknown tool '{name}'. Tools: {', '.join(handlers)}, {SUBMIT_ANSWER}, {CANNOT_ANSWER}.", True)
        if name == "query_metric":
            # The request is passed whole: "from" is a Python keyword, and check_request reports its fields.
            return self.query_metric(arguments)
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

    def query_metric(self, request) -> ToolOutcome:
        try:
            result = run_metric(self.con, request, self.metrics, self.as_of, self.limits)
        except QueryRejected as error:
            return ToolOutcome(str(error), True)
        except Exception as error:  # noqa: BLE001 - F-2: never raises past call; the loop traces and counts it
            return ToolOutcome(f"query_metric failed: {type(error).__name__}: {str(error)[:200]}", True)
        # No SQL lints: the harness wrote this SQL (design, tool contract). run_metric's own warning, that the
        # period is incomplete, comes first (issue 0003).
        result.warnings = result.warnings + checks.check_metric_result(result)
        query_id = self._store(result)
        self.metric_query_ids.add(query_id)
        return self._outcome(query_id, result, metric=request["metric"])

    def run_sql(self, sql: str, purpose: str) -> ToolOutcome:
        try:
            result = run_query(self.con, sql, self.limits)
        except QueryRejected as error:
            return ToolOutcome(str(error), True)
        result.warnings = checks.lint_sql(sql) + checks.check_result(result)
        return self._outcome(self._store(result), result, purpose=purpose)

    def _store(self, result: QueryResult) -> str:
        query_id = f"q{len(self.queries) + 1}"
        self.queries[query_id] = result
        return query_id

    def _outcome(self, query_id: str, result: QueryResult, **labels) -> ToolOutcome:
        return ToolOutcome(_json({
            "query_id": query_id, **labels, "columns": result.columns,
            "row_count": len(result.rows), "truncated": result.truncated,
            "preview": _preview(result, self.limits.preview_rows), "warnings": result.warnings,
            "seconds": round(result.seconds, 3)}), warnings=tuple(result.warnings))
