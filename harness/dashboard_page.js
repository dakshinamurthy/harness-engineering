// The dashboard page's one script, copied into the page whole (dashboard-tile D-17, D-18).
// It holds no data: every tile and Query pop-up is already complete in the page. It only opens and
// closes the pop-ups and copies a query. It writes text through textContent alone and never builds
// markup (security review F-1, amendment SA-1), and it stores and loads nothing (D-11, N-1).
"use strict";

const COPIED = "Copied";
const NOT_COPIED = "Could not copy; the query is selected, press Ctrl or Cmd+C";

// The Query button that opened each pop-up, so focus can go back to it when the pop-up closes (R-009).
const openers = new Map();

// The button of this kind that the click landed on or inside, else null.
function pressed(event, kind) {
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

// One listener for the whole page: the script runs in the head, before any tile exists.
document.addEventListener("click", (event) => {
  const query = pressed(event, "query");
  if (query) {
    openDialog(query);
    return;
  }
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
