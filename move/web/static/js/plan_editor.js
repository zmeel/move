// Route editor of a plan day: the tools above the map (Verleggen, Stuk eruit: plan_reroute.js;
// Verlengen: plan_extend.js; Inkorten: plan_trim.js) work on the route of the concept. Each
// change is posted and the page comes back with the same view (plan_map_view.js) and the new
// step; ↶ and ↷ (also Ctrl+Z and Ctrl+Y) step back and forth. The surface is always shown.
// Uses planView from plan_map.js, rememberMapView from plan_map_view.js, postForm from
// plan_actions.js, surfaceView and toggleSurfaces from plan_surfaces.js, and clearReroute,
// onRerouteTap, showExtendHandles and cancelExtension, clearTrim and onTrimTap from the tools.
"use strict";

const EDITOR_HINTS = {
  reroute: "Tik op het begin en het eind van het stuk, en sleep ✏ (of tik) naar waar de route langs moet.",
  cut: "Tik op het begin en het eind van het stuk dat eruit moet.",
  extend: "Sleep A (begin) of B (eind) naar waar de route moet beginnen of eindigen.",
  trim: "Tik op de route waar hij moet beginnen of eindigen.",
};
const EDITOR_NO_TOOL_HINT = "Kies hierboven wat je wilt doen.";
const editorView = { tool: null, url: null };

function editorPost(action, fields) {
  rememberMapView(); // the editor comes back where the change was made
  postForm(`${editorView.url}/${action}`, fields);
}

function editorPreviewUrl(action, fields) {
  return `/api${editorView.url}/${action}?${new URLSearchParams(fields)}`;
}

function clearTools() {
  clearReroute();
  cancelExtension();
  showExtendHandles(false);
  clearTrim();
  planView.map.closePopup();
}

function setTool(tool) {
  // Choosing the tool that is on switches it off; one tool at a time.
  editorView.tool = editorView.tool === tool ? null : tool;
  clearTools();
  for (const button of document.querySelectorAll(".editor-tool[data-tool]")) {
    button.setAttribute("aria-pressed", String(button.dataset.tool === editorView.tool));
  }
  planView.map.getContainer().classList.toggle("reroute-mode", editorView.tool !== null);
  document.getElementById("editor-hint").textContent = EDITOR_HINTS[editorView.tool] || EDITOR_NO_TOOL_HINT;
  showExtendHandles(editorView.tool === "extend");
}

function onEditorTap(latlng) {
  // A tap on the map, the route (plan_actions.js) or another day (plan_map.js).
  if (editorView.tool === "reroute" || editorView.tool === "cut") {
    onRerouteTap(latlng);
  } else if (editorView.tool === "trim") {
    onTrimTap(latlng);
  }
}

function pressHistoryButton(action) {
  const button = document.querySelector(`form[action$="/editor/${action}"] button`);
  if (button && !button.disabled) {
    button.form.requestSubmit(); // keeps the view like a click (plan_map_view.js)
  }
}

function onEditorKey(event) {
  const typing = event.target.closest("input, textarea, select");
  if (event.key === "Escape") {
    setTool(null);
  } else if ((event.ctrlKey || event.metaKey) && !typing && ["z", "y"].includes(event.key.toLowerCase())) {
    event.preventDefault();
    pressHistoryButton(event.key.toLowerCase() === "y" || event.shiftKey ? "redo" : "undo");
  }
}

function initEditor() {
  const element = document.getElementById("plan-map");
  if (!element.dataset.editorUrl) {
    return;
  }
  editorView.url = element.dataset.editorUrl;
  for (const button of document.querySelectorAll(".editor-tool[data-tool]")) {
    button.addEventListener("click", () => setTool(button.dataset.tool));
  }
  planView.map.on("click", (event) => onEditorTap(event.latlng));
  document.addEventListener("keydown", onEditorKey);
  surfaceView.checkbox.checked = true; // the editor always shows the surface
  toggleSurfaces();
}

document.addEventListener("plan-map-loaded", initEditor);
