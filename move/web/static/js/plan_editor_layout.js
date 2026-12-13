// Route editor: more room for the map. "Profiel" hides the elevation profile and "Zijbalk"
// the column with text on the right; a second click shows it again. The choice is kept in
// localStorage for every day. On a phone the row of tools fades out where it scrolls on.
// Uses planView from plan_map.js (the map is told its new size).
"use strict";

const EDITOR_LAYOUT_KEY = "move.editor-layout";
const EDITOR_PANELS = { profile: "no-profile", sidebar: "no-sidebar" }; // button -> class

function readEditorLayout() {
  try {
    return JSON.parse(localStorage.getItem(EDITOR_LAYOUT_KEY)) || {};
  } catch (error) {
    console.error(error);
    return {};
  }
}

function showEditorPanel(panel, shown) {
  const layout = document.querySelector(".route-editor");
  layout.classList.toggle(EDITOR_PANELS[panel], !shown);
  document.querySelector(`[data-panel=${panel}]`).setAttribute("aria-pressed", String(shown));
  if (typeof planView !== "undefined" && planView.map) {
    planView.map.invalidateSize({ animate: false }); // the map grew or shrank
  }
}

function toggleEditorPanel(panel) {
  const layout = readEditorLayout();
  layout[panel] = layout[panel] === false; // hidden becomes shown, shown (or unset) hidden
  try {
    localStorage.setItem(EDITOR_LAYOUT_KEY, JSON.stringify(layout));
  } catch (error) {
    console.error(error); // without storage the choice lasts until the page is left
  }
  showEditorPanel(panel, layout[panel]);
}

function markToolsEnd(tools) {
  // On a phone the tools scroll sideways and fade out on the right while more follow.
  const atEnd = tools.scrollLeft + tools.clientWidth >= tools.scrollWidth - 1;
  tools.classList.toggle("editor-tools-end", atEnd);
}

function initEditorLayout() {
  const tools = document.querySelector(".editor-tools");
  tools.addEventListener("scroll", () => markToolsEnd(tools), { passive: true });
  window.addEventListener("resize", () => markToolsEnd(tools));
  markToolsEnd(tools);
  const layout = readEditorLayout();
  for (const button of document.querySelectorAll(".editor-panels [data-panel]")) {
    showEditorPanel(button.dataset.panel, layout[button.dataset.panel] !== false);
    button.addEventListener("click", () => toggleEditorPanel(button.dataset.panel));
  }
}

document.addEventListener("DOMContentLoaded", initEditorLayout);
