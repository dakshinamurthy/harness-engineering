# Verify run 1: dashboard-tile

> Run by the orchestrator on 2026-12-18 on commit `21b8f2c` (all five tasks), asked for by the user ("Run verify"). No model was called and no key was set. The verify skill's file could not be loaded as a skill (its link target is missing); its text was read from a copy on disk and followed, with the goal contract's `verified_means` as the gates.

## TL;DR

Three of the contract's four checks are green. The fourth is the user's own reading test, still to do. Two small findings; neither is a failure of a requirement.

| Gate | Result | Evidence |
|---|---|---|
| CI | Not applicable: the project has no CI. In its place, the whole suite: **1558 passed**, run by the orchestrator on the commit | this report |
| The command works with no key | **Green.** `python -m pydantic_agent dashboard` for 2026-05-14 and 2026-04-30 each wrote a page and exited 0; `python -m harness dashboard` still works | `commands.txt` |
| The page in a real browser | **Green for 8 of the 11 manual checks; 1 part-checked; 2 are the user's** | the table below |
| The user names the biggest mover in under a minute | **Not done: the user's check (M-11)** | |

The lake file for 2026-04-30 in the main checkout was stale; it was rebuilt first with `init-lake --as-of 2026-04-30`, with the user's go-ahead.

## What the two real pages show

| | As of 2026-04-30 | As of 2026-05-14 |
|---|---|---|
| Tiles | 11, none failed | 11, none failed |
| #1 | Refund rate 2.9%, ▼ 3.2 points, better | Refund rate 4.0%, ▼ 2.1 points, better |
| Net revenue, April | 1,103,899.85 (▲ 35.3%) | 1,091,527.33 (▲ 33.7%) |

The same month reads differently at the two dates, as late refunds arrive. That is the behaviour the spec set out to show.

## Manual checks

Done in the app's Browser pane on pages opened from disk: the real page, and a scratch project's page built with the `dashboard.toml` in `dashboard.toml.used` (a title holding markup, a switched-off tile, a month-to-date tile, a quarter-to-date tile, one invalid entry). Clicks, hovers and key presses were real input events unless marked "by script".

| Check | Result | What was seen |
|---|---|---|
| M-01 look, nothing from outside | **Pass, one part not run** | Sage title bands, white cards. The console is empty: no blocked request, no policy violation. The page has no element with `src` or `href`. The title `<b>bold</b> & "quoted"` shows as those characters; the page has no `<b>` element. Not run: turning the network off (the page asks for nothing) |
| M-02 opening and closing the pop-up | **Pass** | Query on Net revenue opens the dialog with the title and as-of date. Close, Escape and a click outside each close it, and each time the focus is back on that tile's Query button |
| M-03 Copy query | **Pass, paste not checked** | "Copied" appears, and the pane reported that the page wrote to the clipboard. The pasted text was not read back |
| M-04 a tile with no query | **Pass** | The month-to-date tile's dialog says "No query ran for this tile. No data for this period: No orders have arrived after 2026-04-30; the request starts on 2026-05-01." Copy query is disabled. The invalid entry has no card |
| M-05 switches | **Pass** | Net revenue off: the tile leaves, the count goes from 13 to 12 of 14, ranks renumber 1 to 10 with no gap, the paste block gains `metric = "net_revenue"`, `enabled = false`. A hidden tile switched on appears with a rank. The panel shows its three notes. A reload shows the page as built |
| M-06 pasting the lines and rebuilding | **Pass** | The paste block was put into the scratch `dashboard.toml` and the page rebuilt: exit 0, Net revenue and Gross revenue hidden, 12 tiles shown, nothing else changed. The invalid entry is gone from the file, as the panel warned |
| M-07 info icon | **Pass, with finding V-2** | Hover shows one line above the card, ending 4 px above it. Keyboard focus shows it; Escape hides it; scrolling hides it (seen in a 900 × 500 window, where the page can scroll). With the card at the very top of the window the line sits over the card's title band |
| M-08 keyboard only | **Part-checked** | Enter on Configure opens the panel; Tab reaches the first switch, with a 3 px focus ring; Space flips it. Enter on a Query button opens the dialog; six Tabs stay inside it; Escape closes it. The Configure button and one info icon were focused by script, not by tabbing from the top, so the full tab order from a fresh page is not proven |
| M-09 narrow window | **Pass, greyscale not run** | At 375 px the cards stack in one column with no sideways scroll. Every badge carries its arrow and the word "better" or "worse" |
| M-10 a second browser | **Not done: the user's** | Only the app's own browser was available |
| M-11 the user's reading test | **Not done: the user's** | Open the two pages in `dashboards/` of the main checkout and say which tile moved most as of 2026-05-14 and why, timed |

## Findings

| # | Severity | Finding | Suggested |
|---|---|---|---|
| V-1 | Minor | In the pop-up of a to-date tile, the two result tables carry no label. The quarter-to-date tile shows `value 376` and `value 531` with nothing saying which is the period and which is the previous one. The two queries above them are in that order | A caption on each table: the period's dates |
| V-2 | Minor | When a card touches the top of the window, the tooltip has no room above it and covers the card's title band (the tile it belongs to). Known as monitor O-7 | Show it below the title band in that one case, or leave it |

Neither blocks review. Both are small page changes that would need a task and tests.

## Not covered

- The full keyboard path from a fresh page (M-08), greyscale (M-09), a second browser (M-10) and the reading test (M-11).
- The policy and clipboard in a browser other than the app's own.
