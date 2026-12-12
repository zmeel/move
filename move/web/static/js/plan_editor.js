// Route editor of a plan day: the tools above the map (Tekenen: here; Steunpunten:
// plan_legs.js; Verleggen, Stuk eruit: plan_reroute.js; Verlengen: plan_extend.js; Inkorten:
// plan_trim.js) work on the route of the concept. New legs get the profile chosen above the
// map, or are straight. Each change is posted and the page comes back with the same view
// (plan_map_view.js), the same tool and the new step; ↶ and ↷ (also Ctrl+Z and Ctrl+Y) step
// back and forth. The surface is always shown. Uses planView from plan_map.js,
// rememberMapView from plan_map_view.js, postForm from plan_actions.js, surfaceView and
// toggleSurfaces from plan_surfaces.js, placeText from plan_reroute.js, and the clear, show
// and tap functions of the tools.
"use strict";

const EDITOR_HINTS = {
  draw: "Tik op de kaart waar de route heen moet: elke tik is een nieuw stuk aan het eind.",
  anchors: "Sleep een steunpunt, of tik op een steunpunt of een stuk om het te veranderen.",
  reroute: "Tik op het begin en het eind van het stuk, en sleep ✏ (of tik) naar waar de route langs moet.",
  cut: "Tik op het begin en het eind van het stuk dat eruit moet.",
  extend: "Sleep A (begin) of B (eind) naar waar de route moet beginnen of eindigen.",
  trim: "Tik op de route waar hij moet beginnen of eindigen.",
};
const EDITOR_NO_TOOL_HINT = "Kies hierboven wat je wilt doen.";
const EDITOR_TOOL_KEY = "move.editor-tool";
const EDITOR_KEPT_TOOLS = ["draw", "anchors"]; // stay on after a change, to go on with
const editorView = { tool: null, url: null };

function styleFields() {
  // How new legs are laid, as the server reads it (plan_reroute_forms.py).
  const straight = document.getElementById("editor-straight").checked;
  return { profile: document.getElementById("editor-profile").value, straight: straight ? "1" : "" };
}

function rememberEditorState() {
  // The tool, profile and "recht" stay as they were when the page comes back.
  const state = { page: location.pathname, tool: editorView.tool, ...styleFields() };
  try {
    sessionStorage.setItem(EDITOR_TOOL_KEY, JSON.stringify(state));
  } catch (error) {
    console.error(error); // without storage the editor comes back as new
  }
}

function editorPost(action, fields) {
  rememberMapView(); // the editor comes back where the change was made
  rememberEditorState();
  postForm(`${editorView.url}/${action}`, { ...styleFields(), ...fields });
}

function editorPreviewUrl(action, fields) {
  return `/api${editorView.url}/${action}?${new URLSearchParams({ ...styleFields(), ...fields })}`;
}

function keptState() {
  // What the editor had before a change on this page; else ?tool=draw for a day just drawn.
  let kept = null;
  try {
    kept = JSON.parse(sessionStorage.getItem(EDITOR_TOOL_KEY));
    sessionStorage.removeItem(EDITOR_TOOL_KEY);
  } catch (error) {
    console.error(error);
  }
  return kept && kept.page === location.pathname ? kept : { tool: new URLSearchParams(location.search).get("tool") };
}

function restoreEditorState() {
  const kept = keptState();
  const select = document.getElementById("editor-profile");
  if (kept.profile && [...select.options].some((option) => option.value === kept.profile)) {
    select.value = kept.profile;
  }
  document.getElementById("editor-straight").checked = kept.straight === "1";
  if (EDITOR_KEPT_TOOLS.includes(kept.tool)) {
    setTool(kept.tool);
  }
}

function clearTools() {
  clearReroute();
  cancelExtension();
  showExtendHandles(false);
  clearTrim();
  showLegs(false);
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
  showLegs(editorView.tool === "anchors");
}

function onEditorTap(latlng) {
  // A tap on the map, the route (plan_actions.js) or another day (plan_map.js).
  if (editorView.tool === "reroute" || editorView.tool === "cut") {
    onRerouteTap(latlng);
  } else if (editorView.tool === "trim") {
    onTrimTap(latlng);
  } else if (editorView.tool === "draw") {
    editorPost("extend", { side: "end", place: placeText(latlng), tool: "draw" });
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
  restoreEditorState();
}

document.addEventListener("plan-map-loaded", initEditor);
