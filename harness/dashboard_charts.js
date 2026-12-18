// Reading one point of a chart with the pointer or the arrow keys (chart-output R-004, D-10).
// The build joins this file after dashboard_page.js in the page's one script block (D-11), so it runs under
// that file's strict mode and shares its top level: no name declared here may be declared there (SA-1).
// It holds no data and builds no markup. The build drew every month's marker (its dot and its vertical
// line) and wrote that month's label on it; this file shows one marker at a time by a class and copies
// that marker's label into the line under the chart through textContent. It moves and draws nothing
// (security review F-1, amendment SA-1), and it works the same on a card's small chart and a pop-up's full one.

// The class that shows a marker; dashboard_page.css keeps every other marker out of sight but in its
// place (plan decision P-6), because the nearest month is found from the markers' places on screen.
const SHOWN = "on";

// The chart the event happened on or inside, else null.
function chartOf(event) {
  // Some events land on the document itself, which has no closest().
  if (!event.target.closest) return null;
  const chart = event.target.closest("svg");
  return chart && chart.classList.contains("chart") ? chart : null;
}

// One marker per month with a value, in month order, as the build wrote them. A month that is a gap
// has no marker, so stepping from one marker to the next skips it (plan decision P-9 (c)).
function markersOf(chart) {
  return Array.from(chart.getElementsByClassName("marker"));
}

// The line under the chart that a point is read on: the build writes one beside each chart.
function readingOf(chart) {
  return chart.parentNode.getElementsByClassName("reading")[0];
}

function clearReading(chart) {
  for (const marker of markersOf(chart)) marker.classList.remove(SHOWN);
  const reading = readingOf(chart);
  if (reading) reading.textContent = "";
}

function showMarker(chart, marker) {
  // A pointer that moves within one month's reach has nothing to change.
  if (!marker || marker.classList.contains(SHOWN)) return;
  clearReading(chart);
  marker.classList.add(SHOWN);
  const reading = readingOf(chart);
  // The label was written by the build, escaped; it is copied as text and never put together here.
  if (reading) reading.textContent = marker.getAttribute("data-label");
}

function shownIndex(markers) {
  return markers.findIndex((marker) => marker.classList.contains(SHOWN));
}

// The marker whose middle is closest to the pointer, left to right; of two equally close, the earlier
// month. Only the distance across counts, so a point is read from anywhere above or below it.
function nearestMarker(chart, clientX) {
  let nearest = null;
  let least = Infinity;
  for (const marker of markersOf(chart)) {
    const box = marker.getBoundingClientRect();
    const distance = Math.abs((box.left + box.right) / 2 - clientX);
    if (distance < least) {
      nearest = marker;
      least = distance;
    }
  }
  return nearest;
}

function showLatest(chart) {
  const markers = markersOf(chart);
  showMarker(chart, markers[markers.length - 1]);
}

// One month back or forward. At either end the key does nothing (P-9 (c)); with no point shown,
// which is how a pointer that left a focused chart leaves it, the key starts from the latest month.
function stepMarker(chart, step) {
  const markers = markersOf(chart);
  const at = shownIndex(markers);
  if (at < 0) {
    showLatest(chart);
    return;
  }
  const next = at + step;
  if (next >= 0 && next < markers.length) showMarker(chart, markers[next]);
}

// Listeners for the whole page, as in dashboard_page.js: the script runs in the head, before any chart exists.
document.addEventListener("pointermove", (event) => {
  const chart = chartOf(event);
  if (chart) showMarker(chart, nearestMarker(chart, event.clientX));
});

document.addEventListener("pointerout", (event) => {
  const chart = chartOf(event);
  // Moving from the line onto the chart's own background is not leaving the chart.
  if (chart && !chart.contains(event.relatedTarget)) clearReading(chart);
});

// A chart reached with the Tab key shows its latest point. One focused by a click keeps the point the
// pointer is already on.
document.addEventListener("focusin", (event) => {
  const chart = chartOf(event);
  if (chart && shownIndex(markersOf(chart)) < 0) showLatest(chart);
});

document.addEventListener("focusout", (event) => {
  const chart = chartOf(event);
  if (chart) clearReading(chart);
});

document.addEventListener("keydown", (event) => {
  if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
  const chart = chartOf(event);
  if (!chart) return;
  // The keys read the chart; they must not also scroll the page or the pop-up sideways.
  event.preventDefault();
  stepMarker(chart, event.key === "ArrowRight" ? 1 : -1);
});
