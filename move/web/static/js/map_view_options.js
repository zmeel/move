// Map page: the view options in the sidebar. Line width for the heatmap and for the separate
// routes, and whether separate routes are coloured per sport or per route. Each option shows
// only with the view it belongs to. The browser remembers the choices (localStorage); the
// server stores nothing.
"use strict";

const VIEW_OPTION_STORAGE_PREFIX = "move.map.";

function rememberViewOption(name, value) {
  localStorage.setItem(VIEW_OPTION_STORAGE_PREFIX + name, value);
}

function recallViewOption(name) {
  return localStorage.getItem(VIEW_OPTION_STORAGE_PREFIX + name);
}

function lineWidth(mode) {
  return Number(document.getElementById(`line-width-${mode}`).value);
}

function routeColorBy() {
  return document.querySelector('input[name="route-color"]:checked').value;
}

function showModeOptions(mode) {
  document.querySelectorAll(".mode-option").forEach((element) => {
    element.hidden = element.dataset.mode !== mode;
  });
}

function showLineWidthValue(input) {
  document.querySelector(`output[for="${input.id}"]`).textContent = `${input.value} px`;
}

function setUpLineWidths(onChange) {
  document.querySelectorAll(".line-width input").forEach((input) => {
    const stored = recallViewOption(`lineWidth.${input.dataset.mode}`);
    if (stored !== null) {
      input.value = stored;
    }
    showLineWidthValue(input);
    input.addEventListener("input", () => {
      rememberViewOption(`lineWidth.${input.dataset.mode}`, input.value);
      showLineWidthValue(input);
      onChange();
    });
  });
}

function setUpRouteColor(onChange) {
  const stored = recallViewOption("routeColor");
  document.querySelectorAll('input[name="route-color"]').forEach((input) => {
    if (stored !== null) {
      input.checked = input.value === stored;
    }
    input.addEventListener("change", () => {
      rememberViewOption("routeColor", input.value);
      onChange();
    });
  });
}

function setUpViewOptions(onChange) {
  setUpLineWidths(onChange);
  setUpRouteColor(onChange);
}
