"""Shared pieces for the trend tests (chart-output test-plan.md, "How the tests are set up").

Expected numbers come from `tests.dashboard_support.direct`, never from dashboard code. The requests and
dates here are written by hand from the design (D-7), not taken from `harness.dashboard_trends`.
"""

from datetime import date

import harness.metric_query
from harness.sql_runner import QueryResult

# D-7 on the sample data: January is the first month of data and April the last complete month at both dates.
SAMPLE_MONTHS = (date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1), date(2026, 4, 1))
SAMPLE_RANGE = {"from": "2026-01-01", "to": "2026-04-30", "every": "month"}


def monthly_result(rows: list, warnings=(), truncated: bool = False) -> QueryResult:
    """A hand-built answer to a monthly request: rows of (period, value)."""
    return QueryResult("the trend query", ["period", "value"], list(rows), truncated, 0.0, list(warnings))


def answering(result: QueryResult):
    """A `run` for tile_trend that gives this result, and the list of requests it was sent."""
    requests = []

    def run(request):
        requests.append(request)
        return result

    return run, requests


def raising(error: Exception):
    """A `run` for tile_trend that raises this error."""
    def run(request):
        raise error

    return run


def failing_trends(monkeypatch, errors: dict | None = None, error: Exception | None = None) -> None:
    """Make the trend's own way to the metric layer raise: for the named metrics, or with `error` for all.

    Plan decision P-1: only trend requests go through `harness.metric_query.run_metric` as the module's
    attribute, so a tile's own number is untouched by this stub.
    """
    real = harness.metric_query.run_metric

    def stub(con, request, *others):
        if error is not None:
            raise error
        if request["metric"] in (errors or {}):
            raise errors[request["metric"]]
        return real(con, request, *others)

    monkeypatch.setattr(harness.metric_query, "run_metric", stub)


def recording_trends(monkeypatch) -> list:
    """Every call the build makes for a trend: (connection, request, metrics, as-of date, limits)."""
    calls, real = [], harness.metric_query.run_metric

    def spy(*arguments):
        calls.append(arguments)
        return real(*arguments)

    monkeypatch.setattr(harness.metric_query, "run_metric", spy)
    return calls
