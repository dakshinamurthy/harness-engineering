"""Renders the dashboard as one HTML page and writes it.

Design: .sdlc/dashboard-tile/technical-design.md D-4, D-5, D-10, D-12, D-14, D-16 to D-19, D-24; amendments
SA-1 to SA-3, SA-6, SA-7, PA-1, PA-5, PA-8; ADR 0005.
Every value that enters the page passes through `_text`, into element text or a double-quoted attribute
and nowhere else. The page loads nothing from outside itself: its styles and its one script are copied in
from the files beside this module, and the script holds no data (D-17).
"""

import base64
import hashlib
import html
import json
import os
import tempfile
from datetime import date
from pathlib import Path

from harness.dashboard import (FAILED, INCOMPLETE, NO_ROWS, NOT_YET, REFUSED, Dashboard, TileResult,
                               no_comparison_reason)
from harness.dashboard_tiles import FROM_FILE
from harness.metrics import Metric
from harness.sql_runner import QueryResult

STYLES_FILE = Path(__file__).with_name("dashboard_page.css")
SCRIPT_FILE = Path(__file__).with_name("dashboard_page.js")
# D-12: the pop-up shows this many rows of each query, then how many more there were.
ROWS_SHOWN = 20
FOLDER_NAME = "dashboards"
# A state's note: its heading and its tone (R-008, PA-8). A `not_yet` tile's message is the whole note (PA-2).
NOTES = {INCOMPLETE: ("Incomplete period", "warn"), REFUSED: ("No data for this period", "error"),
         NO_ROWS: ("No rows for this period", "error"), FAILED: ("The query failed", "error"),
         NOT_YET: ("", "plain")}


class PageError(Exception):
    """A page that was refused before anything was written; the message is one line for the command to print."""


def render_page(dashboard: Dashboard, metrics: dict[str, Metric], version: str) -> str:
    """The whole page as one string. `version` is the agent version whose command line built it (DA-1)."""
    cards = [_card(number, result, metrics, dashboard.as_of)
             for number, result in enumerate(dashboard.results, start=1)]
    dialogs = [_dialog(number, result, dashboard) for number, result in enumerate(dashboard.results, start=1)]
    return "\n".join([
        "<!DOCTYPE html>",
        '<html lang="en">',
        _head(dashboard.as_of),
        "<body>",
        "<main>",
        "<h1>Business dashboard</h1>",
        _header(dashboard, version),
        *_ignored_lines(dashboard),
        '<div class="grid">',
        *cards,
        "</div>",
        *dialogs,
        "</main>",
        "</body>",
        "</html>",
        "",
    ])


def write_page(root: Path, as_of: date, page: str) -> Path:
    """Write the page to <root>/dashboards/as_of=DATE.html and return that path.

    The page goes to a temporary file in the same folder and is then moved into place, so a build
    that fails leaves the earlier page as it was (D-10, security review F-5).
    """
    if type(as_of) is not date:
        # SA-6: the file name is built from a plain date only, never from text a user typed.
        raise PageError(f"{as_of!r} is not a plain date; the page's name is built from one")
    folder = _safe_folder(root / FOLDER_NAME)
    target = folder / f"as_of={as_of.isoformat()}.html"
    # A random name, made exclusively: a fixed name could already be a link to somewhere else (F-5).
    handle, temporary = tempfile.mkstemp(dir=folder, suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(page.encode("utf-8"))
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.remove(temporary)
    return target


def format_value(value, unit: str) -> str:
    """A metric's value by its unit (R-005): currency with two decimals and no symbol, percent with one, count whole."""
    if unit == "currency":
        return f"{value:,.2f}"
    if unit == "percent":
        return f"{value:.1f}%"
    return f"{value:,.0f}"


def _text(value) -> str:
    """The one way a value enters the page (SA-2): safe as element text and inside a double-quoted attribute."""
    return html.escape(str(value), quote=True)


def _safe_folder(folder: Path) -> Path:
    # SA-6: writing through a link would put the page somewhere else, as harness/lake.py refuses for its folders.
    if folder.is_symlink():
        raise PageError(f"{folder} is a link; the {FOLDER_NAME} folder must be a real folder")
    if folder.exists() and not folder.is_dir():
        raise PageError(f"{folder} is not a folder; the {FOLDER_NAME} folder must be a real folder")
    folder.mkdir(exist_ok=True)
    return folder


def _block(path: Path) -> str:
    # Line ends are made the same on every machine, as a browser does before it hashes a block (SA-3).
    return path.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")


def _hash(block: str) -> str:
    """A block's name in the policy (D-19): SHA-256 over the text exactly as it is placed in the page."""
    return "sha256-" + base64.b64encode(hashlib.sha256(block.encode("utf-8")).digest()).decode("ascii")


def _head(as_of: date) -> str:
    styles, script = _block(STYLES_FILE), _block(SCRIPT_FILE)
    # SA-3: only these two blocks may run or style the page; nothing may be loaded from anywhere.
    policy = (f"default-src 'none'; script-src '{_hash(script)}'; style-src '{_hash(styles)}'; "
              "base-uri 'none'; form-action 'none'")
    # SA-2: the character set comes first, so no browser guesses it; the title holds fixed words and the date only.
    # SA-3: the policy comes before the blocks it governs.
    return "\n".join([
        "<head>",
        '<meta charset="utf-8">',
        f'<meta http-equiv="Content-Security-Policy" content="{_text(policy)}">',
        f"<title>Business dashboard as of {_text(as_of.isoformat())}</title>",
        f"<style>{styles}</style>",
        f"<script>{script}</script>",
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "</head>",
    ])


def _header(dashboard: Dashboard, version: str) -> str:
    as_of = dashboard.as_of.isoformat()
    arrived = (f"orders last arrived {dashboard.last_arrival.isoformat()}" if dashboard.last_arrival
               else "no orders have arrived")
    shown = sum(1 for result in dashboard.results if result.tile.enabled)
    # SA-7: the command is put together from the parsed date and the version's name, never from what was typed.
    command = f"python -m {version} dashboard --as-of {as_of}"
    return (f'<p class="sub" id="built">As of <strong>{_text(as_of)}</strong> · {_text(arrived)} · '
            f"{_text(shown)} of {_text(len(dashboard.results))} tiles shown · "
            f"built by <code>{_text(command)}</code></p>")


def _ignored_lines(dashboard: Dashboard) -> list[str]:
    """How many dashboard.toml entries were left off the page (PA-1); nothing an ignored entry wrote is shown."""
    ignored = len(dashboard.ignored)
    if not ignored:
        return []
    words = (f"1 entry in {FROM_FILE} was ignored" if ignored == 1
             else f"{ignored} entries in {FROM_FILE} were ignored")
    return [f'<p class="sub" id="ignored">{_text(words)}</p>']


def _card(number: int, result: TileResult, metrics: dict[str, Metric], as_of: date) -> str:
    # SA-1: ids come from the tile's position, never from its title or metric.
    card_id = _text(f"t{number}")
    # D-4: a switched-off tile is in the page with its numbers, only not shown.
    hidden = "" if result.tile.enabled else " hidden"
    lines = [
        f'<section class="card" id="{card_id}" data-status="{_text(result.status)}" '
        f'aria-labelledby="{card_id}-title"{hidden}>',
        f'<div class="band"><h2 class="title" id="{card_id}-title">{_text(result.tile.title)}</h2>'
        f"{_rank(result)}</div>",
        '<div class="body">',
    ]
    if result.value is not None:
        metric = metrics[result.tile.metric]
        lines.append(f'<p class="value">{_text(format_value(result.value, metric.unit))}</p>')
        lines += _change_lines(result, metric)
    lines += [
        f'<p class="period">{_text(_period_words(result))}</p>',
        *_note_lines(result),
        f'<p class="asof">As of {_text(as_of.isoformat())}</p>',
        f'<button class="query" type="button" aria-haspopup="dialog" aria-controls="{card_id}-query">Query</button>',
        "</div>",
        "</section>",
    ]
    return "\n".join(lines)


def _rank(result: TileResult) -> str:
    if result.rank is None:
        return ""
    words = f"#{result.rank} · largest change" if result.rank == 1 else f"#{result.rank}"
    return f'<span class="rank">{_text(words)}</span>'


def _change_lines(result: TileResult, metric: Metric) -> list[str]:
    """The change badge and what the change is measured against (R-005)."""
    if result.percent_change is None:
        return [f'<p class="change flat">no comparison · {_text(no_comparison_reason(result))}</p>']
    versus = f'<p class="versus">vs {_text(result.period.previous_label)}</p>'
    if result.change == 0:
        # PA-5: no arrow and no better or worse for a change of exactly zero.
        return ['<p class="change flat">no change</p>', versus]
    rose = result.change > 0
    # A-2: a rate's change is the difference in points, not a percent of a percent.
    size = f"{abs(result.change):.1f} points" if metric.unit == "percent" else f"{abs(result.percent_change):.1f}%"
    words, tone = f"{'▲' if rose else '▼'} {size}", "flat"
    if metric.good_when:
        better = rose == (metric.good_when == "up")
        words, tone = f"{words} · {'better' if better else 'worse'}", "good" if better else "bad"
    return [f'<p class="change {_text(tone)}">{_text(words)}</p>', versus]


def _period_words(result: TileResult) -> str:
    period = result.period
    if period is None:
        # The period itself could not be worked out; the tile's note says the build failed (I-12).
        return ""
    # PA-2: a month or quarter before the first day of data is not named as if the tile showed it.
    return period.kind if result.status == NOT_YET else f"{period.label} ({period.kind})"


def _note_lines(result: TileResult) -> list[str]:
    if result.status not in NOTES:
        return []
    heading, tone = NOTES[result.status]
    strong = f"<strong>{_text(heading)}</strong> " if heading else ""
    return [f'<p class="note {_text(tone)}">{strong}{_text(result.message)}</p>']


def _dialog(number: int, result: TileResult, dashboard: Dashboard) -> str:
    """One tile's Query pop-up, complete at build time (D-17): the script only opens, closes and copies it."""
    dialog_id = _text(f"t{number}-query")
    heading = f"{result.tile.title} · as of {dashboard.as_of.isoformat()}"
    # R-009: with no query there is nothing to copy.
    disabled = "" if result.queries else " disabled"
    return "\n".join([
        f'<dialog id="{dialog_id}" aria-labelledby="{dialog_id}-title">',
        f'<h2 id="{dialog_id}-title">{_text(heading)}</h2>',
        *_query_lines(result, dashboard.curated_name),
        "<h3>Request</h3>",
        f'<pre class="request">{_text(_request_words(result))}</pre>',
        '<p class="status" role="status"></p>',
        f'<p class="actions"><button class="copy" type="button"{disabled}>Copy query</button> '
        '<button class="close" type="button">Close</button></p>',
        "</dialog>",
    ])


def _query_lines(result: TileResult, curated_name: str) -> list[str]:
    """What ran for the tile (R-009): the SQL and parameters as recorded when it ran, never rebuilt (D-14)."""
    if not result.queries:
        heading, _ = NOTES.get(result.status, ("", ""))
        reason = ": ".join(part for part in (heading, result.message) if part)
        return [f'<p class="none">No query ran for this tile. {_text(reason)}</p>']
    # The query texts sit together in one element, so the script can copy them as one piece.
    lines = ["<h3>Query</h3>", '<div class="queries">']
    for query in result.queries:
        lines.append(f'<pre class="sql">{_text(query.sql)}</pre>')
        lines.append(f'<pre class="params">Parameters: {_text(_as_json(query.params))}</pre>')
    # D-24: the curated file's name only; its folder never reaches the page.
    lines += ["</div>", f'<p>Source: <span class="source">{_text(curated_name)}</span></p>']
    for query in result.queries:
        lines += _rows_table(query)
    return lines


def _rows_table(query: QueryResult) -> list[str]:
    """The first rows of one query's result and how many more there were (D-12)."""
    heads = "".join(f"<th>{_text(column)}</th>" for column in query.columns)
    lines = ["<table>", f"<thead><tr>{heads}</tr></thead>", "<tbody>"]
    for row in query.rows[:ROWS_SHOWN]:
        lines.append("<tr>" + "".join(f"<td>{_text(cell)}</td>" for cell in row) + "</tr>")
    lines += ["</tbody>", "</table>"]
    if len(query.rows) > ROWS_SHOWN:
        lines.append(f'<p class="more">{_text(len(query.rows) - ROWS_SHOWN)} more</p>')
    return lines


def _request_words(result: TileResult) -> str:
    """The tile's metric request, with the dates its period resolved to (R-009)."""
    request = {"metric": result.tile.metric, "where": result.tile.where}
    if result.period is not None:
        period = result.period
        request |= {"period": period.kind, "from": period.start.isoformat(), "to": period.end.isoformat()}
    return _as_json(request, indent=2)


def _as_json(value, indent: int | None = None) -> str:
    # A date parameter reads as its ISO text; the result still passes through `_text` where it is placed.
    return json.dumps(value, indent=indent, ensure_ascii=False, default=str)
