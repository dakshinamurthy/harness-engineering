"""Shared pieces for the dashboard's tests: a project folder, the metric layer's own answer, a page reader.

test-plan.md, "How the tests are set up". Expected numbers come from `direct`, never from dashboard code.
Importing `tests.pydantic_support` is what keeps a real model from being called anywhere in these tests.
"""

from datetime import date
from html.parser import HTMLParser
from pathlib import Path

import pytest

from harness.config import Limits
from harness.lake import build_lake
from harness.metric_query import run_metric
from harness.metrics import load_metrics
from tests.pydantic_support import run_command  # noqa: F401  (re-exported for the dashboard's tests)

REPO = Path(__file__).resolve().parents[1]
PROJECT_METRICS = REPO / "metrics.toml"
METRICS = load_metrics(PROJECT_METRICS)
MAY_14 = date(2026, 5, 14)
APRIL_30 = date(2026, 4, 30)
JANUARY_20 = date(2026, 1, 20)
# The default profile reads its key from a variable no test sets: the dashboard must not care (D-2, N-1).
UNSET_KEY = "DASHBOARD_TEST_UNSET_KEY"
PROFILE = ('default_model = "keyed"\n[models.keyed]\nprovider = "openai_compatible"\nmodel = "m"\n'
           f'api_key_env = "{UNSET_KEY}"\n')
# Classes whose text the tests read inside a tile (test-plan.md, "Page contract").
TILE_PARTS = ("title", "rank", "value", "change", "versus", "period", "note", "asof")
VOID_TAGS = ("meta", "input", "br", "hr", "link", "img", "base", "embed", "source", "wbr", "col", "area", "track")


def lake_root(curated_lake) -> Path:
    """The session lake's folder: the curated files sit in <root>/curated."""
    return curated_lake[MAY_14].parent.parent


def dashboard_project(tmp_path, curated_lake, tiles_text=None, metrics_text=None) -> Path:
    """A project folder under tmp_path that reads the session lake; returns its harness.toml."""
    tmp_path.mkdir(exist_ok=True)
    (tmp_path / "metrics.toml").write_text(metrics_text or PROJECT_METRICS.read_text())
    if tiles_text is not None:
        (tmp_path / "dashboard.toml").write_text(tiles_text, encoding="utf-8")
    config_file = tmp_path / "harness.toml"
    config_file.write_text(f'{PROFILE}[lake]\nroot = "{lake_root(curated_lake)}"\n')
    return config_file


@pytest.fixture(scope="module")
def january_lake(tmp_path_factory) -> Path:
    """The curated file of a small lake as of 2026-01-20, when no month of data is complete yet (plan P-6).

    The session lake holds only 2026-04-30 and 2026-05-14, and tests/conftest.py is not edited. A test
    module uses this by importing it by name.
    """
    return build_lake(tmp_path_factory.mktemp("january_lake_parent") / "lake", JANUARY_20)


def run_harness(monkeypatch, *arguments) -> int:
    """Run `python -m harness <arguments>` in this process, as tests/test_compare.py does."""
    from harness.__main__ import main

    monkeypatch.setattr("sys.argv", ["harness", *(str(argument) for argument in arguments)])
    return main()


def direct(con, request: dict, as_of: date, metrics=None):
    """The metric layer's own answer for one request: the independent source of every expected number."""
    return run_metric(con, request, metrics or METRICS, as_of, Limits())


def direct_row(con, request: dict, as_of: date, metrics=None) -> dict:
    """The first row of `direct`, by column name."""
    result = direct(con, request, as_of, metrics)
    return dict(zip(result.columns, result.rows[0]))


def built_page(project: Path, as_of: date) -> Path:
    return project / "dashboards" / f"as_of={as_of.isoformat()}.html"


class Page(HTMLParser):
    """What a built page holds, read with the standard library's parser.

    `elements`: every (tag, attributes) in order. `head`: the tags inside <head>, in order.
    `texts`: element id -> all the text inside it. `tiles`: one dict per card with `id`, `status`, `hidden`
    and the text of each part by class name. `styles`, `scripts`: the text of each such block.
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.elements, self.head, self.tiles, self.styles, self.scripts = [], [], [], [], []
        self.texts = {}
        self._open = []
        self._in_tile = 0

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        self.elements.append((tag, attributes))
        if any(opened == "head" for opened, _ in self._open):
            self.head.append((tag, attributes))
        if tag == "section" and "card" in (attributes.get("class") or "").split():
            self.tiles.append({"id": attributes.get("id"), "status": attributes.get("data-status"),
                               "hidden": "hidden" in attributes})
            self._in_tile = len(self._open) + 1
        if tag == "style":
            self.styles.append("")
        if tag == "script":
            self.scripts.append("")
        if tag not in VOID_TAGS:
            self._open.append((tag, attributes))

    def handle_endtag(self, tag):
        while self._open:
            closed, _ = self._open.pop()
            if closed == tag:
                break
        if len(self._open) < self._in_tile:
            self._in_tile = 0

    def handle_data(self, data):
        if not self._open:
            return
        tag, _ = self._open[-1]
        if tag == "style":
            self.styles[-1] += data
        if tag == "script":
            self.scripts[-1] += data
        for _, attributes in self._open:
            if "id" in attributes:
                self.texts[attributes["id"]] = self.texts.get(attributes["id"], "") + data
        if self._in_tile:
            self._add_tile_text(data)

    def _add_tile_text(self, data):
        tile = self.tiles[-1]
        for _, attributes in self._open[self._in_tile:]:
            for name in (attributes.get("class") or "").split():
                if name in TILE_PARTS:
                    tile[name] = tile.get(name, "") + data

    @property
    def tags(self) -> list:
        return [tag for tag, _ in self.elements]

    @property
    def attribute_names(self) -> set:
        return {name for _, attributes in self.elements for name in attributes}


def read_page(html: str) -> Page:
    page = Page()
    page.feed(html)
    page.close()
    return page


# The security review's hostile strings (security-review.md, "TDD fixtures"): text that must stay text.
HOSTILE = ['<script>alert(1)</script>', '"><img src=x onerror=alert(1)>', "' onmouseover='x",
           '</pre><a href="https://example.test">x</a>', '</title><base href="//example.test/">', '&lt;b&gt;',
           '-->', '{{7*7}}', "x' OR '1'='1"]
# Classes whose text the tests read inside a Query pop-up (test-plan.md, "Page contract").
# "which" (review round, V-1): the words that say which period a query or a table of rows is for.
DIALOG_PARTS = ("sql", "params", "source", "request", "more", "none", "status", "which")


class Dialogs(HTMLParser):
    """The Query pop-ups of a built page, read with the standard library's parser (added for T-004).

    `dialogs`: dialog id -> a dict with `labelledby`, `heading` (the text of the element it is labelled by),
    `text` (all its text), one list of texts per class in DIALOG_PARTS, `tables` (each with `columns` and
    `rows`), and `copy` and `close` (the attributes of each such button).
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.dialogs = {}
        self._open = []
        self._dialog = None

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "dialog":
            self._dialog = {"labelledby": attributes.get("aria-labelledby"), "heading": "", "text": "", "tables": [],
                            "copy": [], "close": [], **{part: [] for part in DIALOG_PARTS}}
            self.dialogs[attributes.get("id")] = self._dialog
        elif self._dialog is not None:
            self._start_inside(tag, attributes)
        if tag not in VOID_TAGS:
            self._open.append((tag, attributes))

    def _start_inside(self, tag, attributes):
        dialog, classes = self._dialog, (attributes.get("class") or "").split()
        for part in DIALOG_PARTS:
            if part in classes:
                dialog[part].append("")
        if tag == "button":
            for kind in ("copy", "close"):
                if kind in classes:
                    dialog[kind].append(attributes)
        if tag == "table":
            dialog["tables"].append({"columns": [], "rows": []})
        if tag == "tr" and any(opened == "tbody" for opened, _ in self._open):
            dialog["tables"][-1]["rows"].append([])
        if tag == "th":
            dialog["tables"][-1]["columns"].append("")
        if tag == "td":
            dialog["tables"][-1]["rows"][-1].append("")

    def handle_endtag(self, tag):
        while self._open:
            closed, _ = self._open.pop()
            if closed == tag:
                break
        if tag == "dialog":
            self._dialog = None

    def handle_data(self, data):
        dialog = self._dialog
        if dialog is None or not self._open:
            return
        dialog["text"] += data
        tag, _ = self._open[-1]
        if tag == "th":
            dialog["tables"][-1]["columns"][-1] += data
        if tag == "td":
            dialog["tables"][-1]["rows"][-1][-1] += data
        for _, attributes in self._open:
            if attributes.get("id") == dialog["labelledby"]:
                dialog["heading"] += data
            for part in (attributes.get("class") or "").split():
                if part in DIALOG_PARTS:
                    dialog[part][-1] += data


def read_dialogs(html: str) -> dict:
    """Every Query pop-up of the page, by dialog id."""
    reader = Dialogs()
    reader.feed(html)
    reader.close()
    # chart-output E-6: a tile with a line has a Trend pop-up too; this gives the Query pop-ups, as it always said.
    return {name: found for name, found in reader.dialogs.items() if str(name).endswith("-query")}


class Controls(HTMLParser):
    """The controls and the Configure panel of a built page (added for T-005).

    `buttons`: one dict per button, its attributes plus `text`. `inputs`: the attributes of each input.
    `labels`: the `for` of each label -> its text. `sources`: a switch's id -> the source written beside it.
    `inside_config`: the ids of the elements inside the Configure panel.
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.buttons, self.inputs, self.labels, self.sources, self.inside_config = [], [], {}, {}, []
        self._open = []
        self._switch = None

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if any(opened.get("id") == "config" for _, opened in self._open) and "id" in attributes:
            self.inside_config.append(attributes["id"])
        if tag == "button":
            self.buttons.append({**attributes, "text": ""})
        if tag == "input":
            self.inputs.append(attributes)
            self._switch = attributes.get("id")
        if tag == "label":
            self.labels[attributes.get("for")] = ""
        if tag not in VOID_TAGS:
            self._open.append((tag, attributes))

    def handle_endtag(self, tag):
        while self._open:
            closed, _ = self._open.pop()
            if closed == tag:
                break
        if tag == "li":
            self._switch = None

    def handle_data(self, data):
        for tag, attributes in self._open:
            if tag == "button":
                self.buttons[-1]["text"] += data
            if tag == "label":
                self.labels[attributes.get("for")] += data
            if "source" in (attributes.get("class") or "").split() and self._switch:
                self.sources[self._switch] = self.sources.get(self._switch, "") + data


def read_controls(html: str) -> Controls:
    controls = Controls()
    controls.feed(html)
    controls.close()
    return controls
