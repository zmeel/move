// A selector that shows one of several panels, e.g. the TRIMP or the PTE chart.
// Markup: an element with data-measure-switch holds a <select data-measure-select> and panels
// with data-measure-panel="<option value>"; only the panel of the chosen option is visible.
"use strict";

function showMeasure(select) {
  const container = select.closest("[data-measure-switch]");
  container.querySelectorAll("[data-measure-panel]").forEach((panel) => {
    panel.hidden = panel.dataset.measurePanel !== select.value;
  });
}

document.addEventListener("change", (event) => {
  if (event.target.matches("[data-measure-select]")) showMeasure(event.target);
});

// A browser may restore the previous choice on "back": show the matching panel.
document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("[data-measure-select]").forEach(showMeasure);
});
