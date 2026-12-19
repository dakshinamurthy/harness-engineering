"""Shared pieces for the trend tests (chart-output test-plan.md, "How the tests are set up").

Expected numbers come from `tests.dashboard_support.direct`, never from dashboard code. The requests and
dates here are written by hand from the design (D-7), not taken from `harness.dashboard_trends`.
"""

from datetime import date
from html.parser import HTMLParser
from pathlib import Path

import pytest

import harness.metric_query
from harness.lake import build_lake
from harness.sql_runner import QueryResult
from tests.dashboard_support import VOID_TAGS, Dialogs

# D-7 on the sample data: January is the first month of data and April the last complete month at both dates.
SAMPLE_MONTHS = (date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1), date(2026, 4, 1))
SAMPLE_RANGE = {"from": "2026-01-01", "to": "2026-04-30", "every": "month"}
FEBRUARY_10 = date(2026, 2, 10)
JUNE_15 = date(2026, 6, 15)
# Classes whose text the tests read inside a card's line area (test-plan.md, "Page contract", P-8).
TREND_PARTS = ("caption", "trend-warning", "trend-note")
# Classes whose text the tests read inside a Trend pop-up, beside the Query pop-up's own (T-003).
POPUP_PARTS = ("scale", "trend-warning", "tick", "month", "reading")


@pytest.fixture(scope="module")
def february_lake(tmp_path_factory) -> Path:
    """The curated file of a small lake as of 2026-02-10, when one month of data is complete (E2E-103).

    Built once per module, as `january_lake` is. A test module uses this by importing it by name.
    """
    return build_lake(tmp_path_factory.mktemp("february_lake_parent") / "lake", FEBRUARY_10)


@pytest.fixture(scope="module")
def june_lake(tmp_path_factory) -> Path:
    """The curated file of a small lake as of 2026-06-15: May has ended and nothing arrived after 2026-04-30 (E2E-104)."""
    return build_lake(tmp_path_factory.mktemp("june_lake_parent") / "lake", JUNE_15)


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


class Trends(HTMLParser):
    """The line area of each card of a built page, read with the standard library's parser (T-002).

    `cards`: one dict per card with `id`, `hidden`, `areas` (each line area's `data-trend`), `text` (all the
    text inside the line area), one list of texts per class in TREND_PARTS, `inside` (every (tag, attributes)
    inside the line area) and `charts`: each chart's attributes plus `paths`, `dots` and `latest` (the
    attributes of each such element) and `tags` (every tag inside the chart).
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cards = []
        self._open = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        classes = (attributes.get("class") or "").split()
        if tag == "section" and "card" in classes:
            self.cards.append({"id": attributes.get("id"), "hidden": "hidden" in attributes, "areas": [],
                               "text": "", "inside": [], "charts": [], **{part: [] for part in TREND_PARTS}})
        elif self._inside("trend-area"):
            self._start_inside(tag, attributes, classes)
        elif "trend-area" in classes and self._inside("card"):
            self.cards[-1]["areas"].append(attributes.get("data-trend"))
        if tag not in VOID_TAGS:
            self._open.append((tag, attributes))

    def _inside(self, name: str) -> bool:
        return any(name in (attributes.get("class") or "").split() for _, attributes in self._open)

    def _start_inside(self, tag, attributes, classes):
        card = self.cards[-1]
        card["inside"].append((tag, attributes))
        for part in TREND_PARTS:
            if part in classes:
                card[part].append("")
        if tag == "svg":
            card["charts"].append({**attributes, "paths": [], "dots": [], "latest": [], "tags": []})
            return
        if not any(opened == "svg" for opened, _ in self._open):
            return
        chart = card["charts"][-1]
        chart["tags"].append(tag)
        for kind, wanted in (("paths", "line"), ("dots", "dot"), ("latest", "latest")):
            if wanted in classes:
                chart[kind].append(attributes)

    def handle_endtag(self, tag):
        while self._open:
            closed, _ = self._open.pop()
            if closed == tag:
                break

    def handle_data(self, data):
        if not self._inside("trend-area"):
            return
        card = self.cards[-1]
        card["text"] += data
        for _, attributes in self._open:
            for part in (attributes.get("class") or "").split():
                if part in TREND_PARTS:
                    card[part][-1] += data


def read_trends(html: str) -> list:
    """The line area of every card of the page, in page order."""
    reader = Trends()
    reader.feed(html)
    reader.close()
    return reader.cards


class TrendPopups(Dialogs):
    """The Trend pop-ups of a built page (T-003): what the Query pop-up's reader gives for each dialog, and more.

    Each dialog also has `elements` (every (tag, attributes) inside it, in order) and one list of texts per
    class in POPUP_PARTS.
    """

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        if tag == "dialog":
            self._dialog |= {"elements": [], **{part: [] for part in POPUP_PARTS}}

    def _start_inside(self, tag, attributes):
        super()._start_inside(tag, attributes)
        self._dialog["elements"].append((tag, attributes))
        for part in POPUP_PARTS:
            if part in (attributes.get("class") or "").split():
                self._dialog[part].append("")

    def handle_data(self, data):
        super().handle_data(data)
        if self._dialog is None:
            return
        for _, attributes in self._open:
            for part in (attributes.get("class") or "").split():
                if part in POPUP_PARTS:
                    self._dialog[part][-1] += data


def read_trend_dialogs(html: str) -> dict:
    """Every Trend pop-up of the page, by dialog id (ids ending `-trend`), in page order."""
    reader = TrendPopups()
    reader.feed(html)
    reader.close()
    return {name: found for name, found in reader.dialogs.items() if str(name).endswith("-trend")}


def with_class(elements: list, name: str) -> list:
    """The attributes of each element that has this class."""
    return [attributes for _, attributes in elements if name in (attributes.get("class") or "").split()]


def read_markers(elements: list) -> list:
    """Each chart among these (tag, attributes) elements, in order (T-004): the chart's own attributes plus
    `markers`, one dict per marker with its `data-label`, its vertical `cross` line and its `point`, and
    `after`, the element that follows the chart's last part."""
    charts = []
    for tag, attributes in elements:
        classes = (attributes.get("class") or "").split()
        if tag == "svg" and "chart" in classes:
            charts.append({**attributes, "markers": [], "after": None})
        elif not charts or charts[-1]["after"] is not None:
            continue
        elif tag == "g" and "marker" in classes:
            charts[-1]["markers"].append({**attributes, "cross": [], "point": []})
        elif classes and classes[0] in ("cross", "point"):
            charts[-1]["markers"][-1][classes[0]].append(attributes)
        elif tag not in ("path", "circle", "line", "text"):
            charts[-1]["after"] = (tag, attributes)
    return charts
