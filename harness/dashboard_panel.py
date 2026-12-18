"""The Configure panel: a Show switch for every tile, and the lines that keep the switches in dashboard.toml.

Design: .sdlc/dashboard-tile/technical-design.md D-4, D-11, D-17, SA-1, SA-8, PA-1, BA-9; spec R-007; ADR 0005.
The page cannot write a file and remembers nothing (D-11), so the panel shows the `[[tile]]` entries to paste.
Each switch carries its entry twice, for on and for off, prepared here as text; the page's script only joins
the prepared pieces and never puts an entry together itself (SA-1).
"""

import re

from harness.dashboard import Dashboard
from harness.dashboard_dialogs import text
from harness.dashboard_tiles import DEFAULT_PERIOD, FROM_FILE, Tile, stands_in_for_automatic_tile
from harness.metrics import Metric

# SA-8 (security review F-7): a switched-off tile's numbers and query stay in the file a reader may share.
HIDDEN_NOTE = "Hidden tiles are still in this file."
# PA-1: an ignored entry has no switch, so the lines to paste cannot carry it.
LEFT_OUT_NOTE = "The lines below leave ignored entries out."
KEEP_NOTE = (f"To keep these switches, replace the [[tile]] entries of {FROM_FILE} with the lines below "
             "and build again. This page remembers nothing.")
# Shown in place of the lines when no entry is needed. A TOML comment, so pasting it is harmless.
NOTHING_TO_PASTE = "# Nothing to keep: every tile is automatic and shown."
# Between two entries. The page's script joins the prepared entries with the same gap.
ENTRY_GAP = "\n\n"
BARE_KEY = re.compile(r"[A-Za-z0-9_-]+")


def _ignored_words(count: int) -> str:
    """How many dashboard.toml entries were left off the page (PA-1)."""
    return f"1 entry in {FROM_FILE} was ignored" if count == 1 else f"{count} entries in {FROM_FILE} were ignored"


def panel_lines(dashboard: Dashboard, metrics: dict[str, Metric]) -> list[str]:
    """The Configure button and its panel, closed, with the lines for the switches as they stand."""
    # A tile's number is its place on the page, which is where its card's id comes from (SA-1).
    numbered = sorted(enumerate(dashboard.results, start=1),
                      key=lambda pair: _configured_place(pair[1].tile, metrics))
    entries = [_entry_lines(result.tile, result.tile.enabled) for _, result in numbered]
    pasted = ENTRY_GAP.join(entry for entry in entries if entry) or NOTHING_TO_PASTE
    return [
        '<p class="tools"><button class="configure" id="configure" type="button" aria-expanded="false">'
        "Configure tiles</button></p>",
        # `hidden` is not written last, so " hidden>" in the page still counts switched-off tiles only.
        '<section class="panel" hidden id="config" aria-label="Configure tiles">',
        "<h2>Configure tiles</h2>",
        '<ul class="switches">',
        *(_switch(number, result.tile) for number, result in numbered),
        "</ul>",
        f'<p class="keep">{text(HIDDEN_NOTE)}</p>',
        *_ignored_lines(len(dashboard.ignored)),
        f"<h3>Lines for {text(FROM_FILE)}</h3>",
        f'<p class="keep">{text(KEEP_NOTE)}</p>',
        f'<pre id="paste" data-empty="{text(NOTHING_TO_PASTE)}">{text(pasted)}</pre>',
        "</section>",
    ]


def _entry_lines(tile: Tile, shown: bool) -> str:
    """The `[[tile]]` entry dashboard.toml needs for this tile when it is shown or not; "" when it needs none."""
    lines = [f"metric = {_toml_string(tile.metric)}"]
    if not stands_in_for_automatic_tile(tile):
        # An entry with a title is a tile of its own; one without changes its metric's automatic tile.
        lines.append(f"title = {_toml_string(tile.title)}")
    if tile.where and type(tile.where) is dict:
        lines.append(f"where = {_toml_where(tile.where)}")
    if tile.start:
        lines += [f"from = {_toml_string(tile.start)}", f"to = {_toml_string(tile.end)}"]
    elif tile.period != DEFAULT_PERIOD:
        lines.append(f"period = {_toml_string(tile.period)}")
    if not shown:
        lines.append("enabled = false")
    # A lone `metric` line changes nothing: the automatic tile needs no entry while it is shown.
    return "\n".join(["[[tile]]", *lines]) if len(lines) > 1 else ""


def _configured_place(tile: Tile, metrics: dict[str, Metric]) -> tuple:
    """Where dashboard_tiles.load_tiles puts the tile: metrics.toml order, then the file's extra tiles."""
    if stands_in_for_automatic_tile(tile):
        return 0, list(metrics).index(tile.metric) if tile.metric in metrics else len(metrics)
    return 1, tile.position


def _switch(number: int, tile: Tile) -> str:
    switch_id = text(f"t{number}-show")
    checked = " checked" if tile.enabled else ""
    # autocomplete off: a browser must not bring back an earlier state of the box on reload (D-11).
    return (f'<li><input class="show" type="checkbox" id="{switch_id}" aria-controls="{text(f"t{number}")}" '
            f'autocomplete="off" data-lines-on="{text(_entry_lines(tile, True))}" '
            f'data-lines-off="{text(_entry_lines(tile, False))}"{checked}> '
            f'<label for="{switch_id}">Show {text(tile.title)}</label> '
            f'<span class="source">{text(tile.source)}</span></li>')


def _ignored_lines(count: int) -> list[str]:
    """Nothing an ignored entry wrote is shown, only how many there were (PA-1)."""
    if not count:
        return []
    return [f'<p class="keep" id="ignored">{text(_ignored_words(count))}</p>',
            f'<p class="keep">{text(LEFT_OUT_NOTE)}</p>']


def _toml_string(value: str) -> str:
    """A TOML basic string that tomllib reads back equal to `value`."""
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    # TOML allows no raw control character in a basic string.
    return '"' + "".join(character if character.isprintable() else f"\\U{ord(character):08x}"
                         for character in escaped) + '"'


def _toml_where(where: dict) -> str:
    """The slices as a TOML inline table; a slice holds one value or a list of values."""
    pairs = []
    for name, value in where.items():
        key = name if BARE_KEY.fullmatch(name) else _toml_string(name)
        if type(value) is list:
            pairs.append(f"{key} = [{', '.join(_toml_string(item) for item in value)}]")
        else:
            pairs.append(f"{key} = {_toml_string(value)}")
    return "{ " + ", ".join(pairs) + " }"
