// Map page: the sliders for the line width of the heatmap and of the separate routes.
// The browser remembers the chosen widths (localStorage); the server stores nothing.
"use strict";

const LINE_WIDTH_STORAGE_PREFIX = "move.map.lineWidth.";

function lineWidth(mode) {
  return Number(document.getElementById(`line-width-${mode}`).value);
}

function showLineWidthSlider(mode) {
  document.querySelectorAll(".line-width").forEach((label) => {
    label.hidden = label.dataset.mode !== mode;
  });
}

function showLineWidthValue(input) {
  document.querySelector(`output[for="${input.id}"]`).textContent = `${input.value} px`;
}

function setUpLineWidths(onChange) {
  document.querySelectorAll(".line-width input").forEach((input) => {
    const stored = localStorage.getItem(LINE_WIDTH_STORAGE_PREFIX + input.dataset.mode);
    if (stored !== null) {
      input.value = stored;
    }
    showLineWidthValue(input);
    input.addEventListener("input", () => {
      localStorage.setItem(LINE_WIDTH_STORAGE_PREFIX + input.dataset.mode, input.value);
      showLineWidthValue(input);
      onChange();
    });
  });
}
