"""Renders the dashboard as one HTML page and writes it.

Design: .sdlc/dashboard-tile/technical-design.md D-10, D-16, D-18; amendments SA-2, SA-6, SA-7; ADR 0005.
Every value that enters the page passes through `_text`, into element text or a double-quoted attribute
and nowhere else. The page loads nothing from outside itself: its styles are copied in from the file
beside this module.
"""

import html
import os
import tempfile
from datetime import date
from pathlib import Path

from harness.dashboard import Dashboard, TileResult
from harness.metrics import Metric

STYLES_FILE = Path(__file__).with_name("dashboard_page.css")
FOLDER_NAME = "dashboards"


class PageError(Exception):
    """A page that was refused before anything was written; the message is one line for the command to print."""


def render_page(dashboard: Dashboard, metrics: dict[str, Metric], version: str) -> str:
    """The whole page as one string. `version` is the agent version whose command line built it (DA-1)."""
    cards = [_card(number, result, metrics, dashboard.as_of)
             for number, result in enumerate(dashboard.results, start=1)]
    return "\n".join([
        "<!DOCTYPE html>",
        '<html lang="en">',
        _head(dashboard.as_of),
        "<body>",
        "<main>",
        "<h1>Business dashboard</h1>",
        _header(dashboard, version),
        '<div class="grid">',
        *cards,
        "</div>",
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


def _styles() -> str:
    # Line ends are made the same on every machine, so the block placed in the page is the same text (SA-3).
    return STYLES_FILE.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")


def _head(as_of: date) -> str:
    # SA-2: the character set comes first, so no browser guesses it; the title holds fixed words and the date only.
    return "\n".join([
        "<head>",
        '<meta charset="utf-8">',
        f"<title>Business dashboard as of {_text(as_of.isoformat())}</title>",
        f"<style>{_styles()}</style>",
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


def _card(number: int, result: TileResult, metrics: dict[str, Metric], as_of: date) -> str:
    # SA-1: ids come from the tile's position, never from its title or metric.
    card_id = _text(f"t{number}")
    period = f"{result.period.label} ({result.period.kind})"
    lines = [
        f'<section class="card" id="{card_id}" data-status="{_text(result.status)}" '
        f'aria-labelledby="{card_id}-title">',
        f'<h2 class="title" id="{card_id}-title">{_text(result.tile.title)}</h2>',
        '<div class="body">',
    ]
    if result.value is not None:
        unit = metrics[result.tile.metric].unit
        lines.append(f'<p class="value">{_text(format_value(result.value, unit))}</p>')
    lines += [
        f'<p class="period">{_text(period)}</p>',
        f'<p class="asof">As of {_text(as_of.isoformat())}</p>',
        "</div>",
        "</section>",
    ]
    return "\n".join(lines)
