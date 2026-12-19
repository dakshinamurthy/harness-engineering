// The monitor's card: a row's icon shows its tile, and a tile's rows button shows its rows (monitor T-005, D-21).
// Joined last into the page's one script block. Every mark, id and word is already in the page; this only
// finds elements by the ids the build wrote, adds or removes one class and moves focus (SA-2). It reads no
// text and writes none.

const HIGHLIGHT = "highlight";

// The elements highlighted by the last press, so the next press clears them first, as the prototype does.
let highlighted = [];

function highlightOnly(ids) {
  for (const element of highlighted) element.classList.remove(HIGHLIGHT);
  highlighted = [];
  for (const id of ids) {
    const element = document.getElementById(id);
    if (!element) continue;
    element.classList.add(HIGHLIGHT);
    highlighted.push(element);
  }
}

document.addEventListener("click", (event) => {
  // The icon's drawing takes no pointer (dashboard_page.css), so a press lands on the button itself.
  const button = event.target;
  if (!button.classList) return;
  if (button.classList.contains("show-tile")) {
    const tile = button.getAttribute("data-tile");
    highlightOnly([tile]);
    document.getElementById(tile).focus();
  } else if (button.classList.contains("rows")) {
    // Focus goes to the first highlighted row, the one row the page lets take focus, so a screen reader names it.
    const rows = button.getAttribute("data-rows").split(" ");
    highlightOnly(rows);
    document.getElementById(rows[0]).focus();
  }
});
