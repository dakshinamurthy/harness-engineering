"""Renders the dashboard as one HTML page and writes it: the document, the header and the cards.

Design: .sdlc/dashboard-tile/technical-design.md D-4, D-5, D-10, D-16 to D-19; amendments SA-1 to SA-3,
SA-6, SA-7, PA-5, PA-8, BA-9, RA-1, RA-3; spec A-3; ADR 0005.
Every value that enters the page passes through `text`, into element text or a double-quoted attribute
and nowhere else. The page loads nothing from outside itself: its styles and its one script are copied in
from the files beside this module, and the script holds no data (D-17). The Query pop-ups are written by
dashboard_dialogs and the Configure panel by dashboard_panel (BA-9). A card's line area is written by
dashboard_charts (chart-output P-3), which also hands over each Trend pop-up's chart and table (P-2); no
chart markup is written here.
"""

import base64
import hashlib
import os
import tempfile
from datetime import date
from pathlib import Path

from harness.dashboard import (FAILED, INCOMPLETE, NO_ROWS, NOT_YET, REFUSED, Dashboard, TileResult, change_size,
                               is_ranked, no_comparison_reason)
from harness.dashboard_charts import small_line, trend_body
# chart-output P-2: `format_value` lives in dashboard_dialogs, below the chart module that also needs it;
# it is still offered here by this name.
from harness.dashboard_dialogs import change_words, dialog, format_value, text, trend_dialog
from harness.dashboard_panel import panel_lines
from harness.dashboard_trends import DRAWN
from harness.dashboard_moved import NO_FILE, Moved, TileMark, pointers, tile_mark
from harness.dashboard_moved_card import card_lines
from harness.metrics import Metric

STYLES_FILE = Path(__file__).with_name("dashboard_page.css")
SCRIPT_FILE = Path(__file__).with_name("dashboard_page.js")
# chart-output D-11: reading a point is a second file, because the first is near the 300-line limit.
CHART_SCRIPT_FILE = Path(__file__).with_name("dashboard_charts.js")
# monitor D-21: the highlight and the focus of the What moved controls are a third file, joined last.
MOVED_SCRIPT_FILE = Path(__file__).with_name("dashboard_moved.js")
FOLDER_NAME = "dashboards"
# A state's note: its heading and its tone (R-008, PA-8). A `not_yet` tile's message is the whole note (PA-2).
NOTES = {INCOMPLETE: ("Incomplete period", "warn"), REFUSED: ("No data for this period", "error"),
         NO_ROWS: ("No rows for this period", "error"), FAILED: ("The query failed", "error"),
         NOT_YET: ("", "plain")}
# The Lucide "info" icon (https://lucide.dev), ISC licence, Copyright (c) Lucide Contributors. Drawn in the
# page itself: nothing is loaded (SA-3). Its line colour and width are set in dashboard_page.css.
INFO_ICON = ('<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><circle cx="12" cy="12" r="10"/>'
             '<path d="M12 16v-4"/><path d="M12 8h.01"/></svg>')


class PageError(Exception):
    """A page that was refused before anything was written; the message is one line for the command to print."""


def render_page(dashboard: Dashboard, metrics: dict[str, Metric], version: str, moved: Moved = NO_FILE) -> str:
    """The whole page as one string. `version` is the agent version whose command line built it (DA-1).

    `moved` is the monitor's saved rows as the page sees them; with none given the card says no monitor ran
    (monitor P-2).
    """
    pointed = pointers(dashboard, moved)
    cards = [_card(number, result, metrics, dashboard.as_of, tile_mark(number, result, pointed))
             for number, result in enumerate(dashboard.results, start=1)]
    dialogs = [dialog(number, result, dashboard, NOTES.get(result.status, ("", ""))[0])
               for number, result in enumerate(dashboard.results, start=1)]
    # chart-output R-003: one Trend pop-up per drawn trend, after the Query pop-ups; a switched-off tile's too (D-13).
    dialogs += [trend_dialog(number, result, dashboard, _trend_body(result, metrics))
                for number, result in enumerate(dashboard.results, start=1) if _has_line(result)]
    return "\n".join([
        "<!DOCTYPE html>",
        '<html lang="en">',
        _head(dashboard.as_of),
        "<body>",
        "<main>",
        "<h1>Business dashboard</h1>",
        _header(dashboard, version),
        *panel_lines(dashboard, metrics),
        # monitor P-6: the What moved card sits between the Configure panel and the grid; it is no tile.
        *card_lines(moved, dashboard, metrics, pointed),
        '<div class="grid">',
        *cards,
        "</div>",
        *dialogs,
        # A-3: the one place a metric's definition is shown; the script fills it and puts it beside its card.
        '<div class="definition" hidden id="definition" role="tooltip"></div>',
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


def _safe_folder(folder: Path) -> Path:
    # SA-6: writing through a link would put the page somewhere else, as harness/lake.py refuses for its folders.
    if folder.is_symlink():
        raise PageError(f"{folder} is a link; the {FOLDER_NAME} folder must be a real folder")
    if folder.exists() and not folder.is_dir():
        raise PageError(f"{folder} is not a folder; the {FOLDER_NAME} folder must be a real folder")
    folder.mkdir(exist_ok=True)
    return folder


def _block(path: Path) -> str:
    # SA-3: line ends must be the same on every machine, as a browser makes them before it hashes a block.
    # Reading as text already turns every line end into "\n", so nothing more is done here (review CR-10).
    return path.read_text(encoding="utf-8")


def _hash(block: str) -> str:
    """A block's name in the policy (D-19): SHA-256 over the text exactly as it is placed in the page."""
    return "sha256-" + base64.b64encode(hashlib.sha256(block.encode("utf-8")).digest()).decode("ascii")


def _head(as_of: date) -> str:
    # chart-output D-11, SA-1, monitor SA-2: the three script files are one block, joined by exactly one line
    # break each, and the hash below is taken over the joined text as it is placed.
    styles = _block(STYLES_FILE)
    script = "\n".join(_block(path) for path in (SCRIPT_FILE, CHART_SCRIPT_FILE, MOVED_SCRIPT_FILE))
    # SA-3: only these two blocks may run or style the page; nothing may be loaded from anywhere.
    policy = (f"default-src 'none'; script-src '{_hash(script)}'; style-src '{_hash(styles)}'; "
              "base-uri 'none'; form-action 'none'")
    # SA-2: the character set comes first, so no browser guesses it; the title holds fixed words and the date only.
    # SA-3: the policy comes before the blocks it governs.
    return "\n".join([
        "<head>",
        '<meta charset="utf-8">',
        f'<meta http-equiv="Content-Security-Policy" content="{text(policy)}">',
        f"<title>Business dashboard as of {text(as_of.isoformat())}</title>",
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
    return (f'<p class="sub" id="built">As of <strong>{text(as_of)}</strong> · {text(arrived)} · '
            # The count is its own element, so the script can rewrite it when a switch is flipped (D-11).
            f'<span class="shown">{text(shown)}</span> of {text(len(dashboard.results))} tiles shown · '
            f"built by <code>{text(command)}</code></p>")


# limit: five parameters; monitor D-19 adds the tile's mark, written by dashboard_moved, to the existing four.
def _card(number: int, result: TileResult, metrics: dict[str, Metric], as_of: date, mark: TileMark) -> str:
    # SA-1: ids come from the tile's position, never from its title or metric.
    card_id = text(f"t{number}")
    # D-4: a switched-off tile is in the page with its numbers, only not shown.
    hidden = "" if result.tile.enabled else " hidden"
    lines = [
        f'<section class="card{mark.classes}" id="{card_id}" data-status="{text(result.status)}" '
        f'aria-labelledby="{card_id}-title"{mark.focus}{hidden}>',
        f'<div class="band"><h2 class="title" id="{card_id}-title">{text(result.tile.title)}</h2>'
        f"{_info_button(result, metrics)}{mark.band}{_rank(result, metrics, bool(mark.classes))}</div>",
        '<div class="body">',
        *mark.body,
    ]
    if result.value is not None:
        metric = metrics[result.tile.metric]
        lines.append(f'<p class="value">{text(format_value(result.value, metric.unit))}</p>')
        lines += _change_lines(result, metric)
    lines += [
        f'<p class="period">{text(_period_words(result))}</p>',
        *_note_lines(result),
        *_trend_lines(result, metrics),
        f'<p class="asof">As of {text(as_of.isoformat())}</p>',
        f'<button class="query" type="button" aria-haspopup="dialog" aria-controls="{card_id}-query">Query</button>',
    ]
    if _has_line(result):
        lines.append(f'<button class="trend" type="button" aria-haspopup="dialog" '
                     f'aria-controls="{card_id}-trend">Trend</button>')
    lines += [
        "</div>",
        "</section>",
    ]
    return "\n".join(lines)


def _trend_lines(result: TileResult, metrics: dict[str, Metric]) -> list[str]:
    # chart-output D-8, R-007: a tile has a trend exactly when it has a number, so its metric is known here.
    if result.trend is None:
        return []
    return small_line(result.trend, result.tile.title, metrics[result.tile.metric].unit)


def _has_line(result: TileResult) -> bool:
    # chart-output R-005 to R-007: only a drawn trend has a Trend button and a pop-up.
    return result.trend is not None and result.trend.status == DRAWN


def _trend_body(result: TileResult, metrics: dict[str, Metric]) -> list[str]:
    return trend_body(result.trend, result.tile.title, metrics[result.tile.metric].unit)


def _info_button(result: TileResult, metrics: dict[str, Metric]) -> str:
    """The icon beside the title that shows the metric's definition above the card (A-3)."""
    metric = metrics.get(result.tile.metric)
    if metric is None:
        return ""
    # The description rides in an attribute as escaped text; the script copies it with textContent (SA-1).
    return (f'<button class="info" type="button" aria-label="{text(f"Definition of {result.tile.title}")}" '
            f'aria-describedby="definition" data-definition="{text(metric.description)}">{INFO_ICON}</button>')


def _rank(result: TileResult, metrics: dict[str, Metric], moved: bool) -> str:
    if result.rank is None:
        # Plan decision P-4: a switched-off tile has no number at build. One that would be ranked (the rule of
        # dashboard.rank_results) gets an empty place, which the script numbers when its switch is flipped.
        waits = not result.tile.enabled and is_ranked(result, metrics)
        return '<span class="rank"></span>' if waits else ""
    # monitor P-7: a moved tile is first for its row, not its own change, so it never says "largest change".
    words = f"#{result.rank} · largest change" if result.rank == 1 and not moved else f"#{result.rank}"
    return f'<span class="rank">{text(words)}</span>'


def _change_lines(result: TileResult, metric: Metric) -> list[str]:
    """The change badge and what the change is measured against (R-005)."""
    # The one rule for what the badge shows, shared with the ranking (RA-1, RA-3).
    size = change_size(result, metric)
    if size is None:
        return [f'<p class="change flat">no comparison · {text(no_comparison_reason(result))}</p>']
    versus = f'<p class="versus">vs {text(result.period.previous_label)}</p>'
    # monitor P-5: the words are shared with a What moved row's badge.
    words, tone = change_words(size, result.change > 0, metric.unit, metric.good_when)
    return [f'<p class="change {text(tone)}">{text(words)}</p>', versus]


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
    strong = f"<strong>{text(heading)}</strong> " if heading else ""
    return [f'<p class="note {text(tone)}">{strong}{text(result.message)}</p>']
