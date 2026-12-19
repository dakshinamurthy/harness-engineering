// The dashboard page's one script, copied into the page whole (dashboard-tile D-17, D-18).
// It holds no data: every tile, Query pop-up and paste line is already complete in the page. It only
// opens and closes the pop-ups, copies a query, shows and hides tiles, joins the prepared paste lines
// and shows a metric's definition. It writes text through textContent alone and never builds markup
// (security review F-1, amendment SA-1), and it stores and loads nothing (D-11, N-1).
"use strict";

const COPIED = "Copied";
const NOT_COPIED = "Could not copy; the query is selected, press Ctrl or Cmd+C";
// The words of the first rank, as the build writes them (R-006).
const FIRST_RANK = " · largest change";
// Between two entries of the paste block, as the build joins them.
const ENTRY_GAP = "\n\n";
// The tooltip's distance in pixels from its card and from the window's edge.
const TIP_GAP = 4;
const EDGE = 8;

// The Query button that opened each pop-up, so focus can go back to it when the pop-up closes (R-009).
const openers = new Map();

// The button of this kind that the click landed on or inside, else null.
function pressed(event, kind) {
  // Some events land on the document itself, which has no closest().
  if (!event.target.closest) return null;
  const button = event.target.closest("button");
  return button && button.classList.contains(kind) ? button : null;
}

function statusLine(dialog) {
  return dialog.getElementsByClassName("status")[0];
}

function openDialog(button) {
  // The id was written by the build from the tile's position; it is never put together here.
  const dialog = document.getElementById(button.getAttribute("aria-controls"));
  if (!dialog) return;
  openers.set(dialog, button);
  statusLine(dialog).textContent = "";
  dialog.showModal();
}

// A click on the dimmed area around an open pop-up lands on the dialog element itself, outside its box.
function isOutside(dialog, event) {
  if (event.target !== dialog) return false;
  const box = dialog.getBoundingClientRect();
  const inside = event.clientX >= box.left && event.clientX <= box.right &&
                 event.clientY >= box.top && event.clientY <= box.bottom;
  return !inside;
}

function selectText(element) {
  const range = document.createRange();
  range.selectNodeContents(element);
  const selection = window.getSelection();
  selection.removeAllRanges();
  selection.addRange(range);
}

// True when the text reached the clipboard. A page opened from disk may be refused the clipboard,
// so a refusal is an expected answer here, not an error: the caller then falls back to a selection.
async function writeToClipboard(text) {
  if (!navigator.clipboard) return false;
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch (refused) {
    return false;
  }
}

async function copyQuery(dialog) {
  const queries = dialog.getElementsByClassName("queries")[0];
  if (!queries) return;
  // Each query's SQL and its parameters, in the order they ran, as the pop-up shows them.
  const text = Array.from(queries.children, (block) => block.textContent).join("\n\n");
  let copied = await writeToClipboard(text);
  if (!copied) {
    // The older way copies what is selected; if that is refused too, the query stays selected
    // and the line below says which keys to press.
    selectText(queries);
    copied = document.execCommand("copy");
  }
  statusLine(dialog).textContent = copied ? COPIED : NOT_COPIED;
}

function toggleConfigure(button) {
  const panel = document.getElementById("config");
  panel.hidden = !panel.hidden;
  button.setAttribute("aria-expanded", String(!panel.hidden));
}

// "N of M tiles shown" in the header: N is the number of cards not hidden.
function recount() {
  let shown = 0;
  for (const card of document.getElementsByClassName("card")) {
    if (!card.hidden) shown += 1;
  }
  const header = document.getElementById("built");
  header.getElementsByClassName("shown")[0].textContent = String(shown);
}

// Ranks count the tiles that are shown, in page order, with no gap (plan decision P-4). The build
// gave every tile that can be ranked a rank element; one that is hidden keeps an empty one.
function renumber() {
  let number = 0;
  for (const card of document.getElementsByClassName("card")) {
    const rank = card.getElementsByClassName("rank")[0];
    if (!rank) continue;
    if (card.hidden) {
      rank.textContent = "";
      continue;
    }
    number += 1;
    rank.textContent = number === 1 && !card.classList.contains("moved-tile") ? "#1" + FIRST_RANK : "#" + number;
  }
}

// The lines to paste are each switch's prepared entry for the way it now stands, joined (D-17).
// The entries were written by the build; nothing of an entry is put together here.
function rebuildPaste() {
  const paste = document.getElementById("paste");
  const entries = [];
  for (const box of document.getElementById("config").getElementsByClassName("show")) {
    const entry = box.getAttribute(box.checked ? "data-lines-on" : "data-lines-off");
    if (entry) entries.push(entry);
  }
  paste.textContent = entries.length ? entries.join(ENTRY_GAP) : paste.getAttribute("data-empty");
}

function flipSwitch(box) {
  // The card's id was written by the build from the tile's position; it is never put together here.
  const card = document.getElementById(box.getAttribute("aria-controls"));
  if (!card) return;
  card.hidden = !box.checked;
  recount();
  renumber();
  rebuildPaste();
}

// The metric's definition as one line beside the tile's card, never on it (A-3; verify V-2, review CR-5).
// The rule: just above the card when the whole line fits inside the window there; otherwise just under
// the card's bottom edge. It is never held inside the window at the cost of lying on its card: a card
// taller than the window pushes the line out of sight, and scrolling hides it in any case.
function showDefinition(button) {
  const tip = document.getElementById("definition");
  const card = button.closest("section");
  if (!tip || !card) return;
  tip.textContent = button.getAttribute("data-definition");
  tip.hidden = false;
  const box = card.getBoundingClientRect();
  // Held inside the window sideways only: a long line may reach the right edge.
  const left = Math.max(EDGE, Math.min(box.left, window.innerWidth - tip.offsetWidth - EDGE));
  const above = box.top - tip.offsetHeight - TIP_GAP;
  const top = above >= EDGE ? above : box.bottom + TIP_GAP;
  // Two numbers set by name; the policy allows this and blocks a style attribute (security review F-3).
  tip.style.setProperty("left", left + "px");
  tip.style.setProperty("top", top + "px");
}

function hideDefinition() {
  const tip = document.getElementById("definition");
  if (!tip || tip.hidden) return;
  tip.hidden = true;
  tip.textContent = "";
}

// One listener for the whole page: the script runs in the head, before any tile exists.
document.addEventListener("click", (event) => {
  const query = pressed(event, "query");
  if (query) {
    openDialog(query);
    return;
  }
  // A Trend button opens its own pop-up the same way (chart-output R-003).
  const trend = pressed(event, "trend");
  if (trend) {
    openDialog(trend);
    return;
  }
  const configure = pressed(event, "configure");
  if (configure) {
    toggleConfigure(configure);
    return;
  }
  // A tap has no pointer to move away, so it shows the definition until the next tap elsewhere.
  const info = pressed(event, "info");
  if (info) {
    showDefinition(info);
    return;
  }
  hideDefinition();
  // Some events land on the document itself, which has no closest() (review CR-16).
  if (!event.target.closest) return;
  const dialog = event.target.closest("dialog");
  if (!dialog) return;
  if (pressed(event, "copy")) {
    copyQuery(dialog);
  } else if (pressed(event, "close") || isOutside(dialog, event)) {
    dialog.close();
  }
});

// Close, Escape and a click outside all end in the dialog's own close event. It does not bubble,
// so it is caught on the way down.
document.addEventListener("close", (event) => {
  const opener = openers.get(event.target);
  if (opener) opener.focus();
}, true);

document.addEventListener("change", (event) => {
  if (event.target.classList.contains("show")) flipSwitch(event.target);
});

// Pointing at an info icon or focusing it shows the definition; leaving, Escape and scrolling hide it.
for (const shows of ["mouseover", "focusin"]) {
  document.addEventListener(shows, (event) => {
    const info = pressed(event, "info");
    if (info) showDefinition(info);
  });
}
for (const hides of ["mouseout", "focusout"]) {
  document.addEventListener(hides, (event) => {
    if (pressed(event, "info")) hideDefinition();
  });
}
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") hideDefinition();
});
window.addEventListener("scroll", hideDefinition, { passive: true });
