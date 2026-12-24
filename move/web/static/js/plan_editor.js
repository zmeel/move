// Route editor of a plan day: the tools above the map (Tekenen: here; Steunpunten:
// plan_legs.js; Verleggen, Stuk eruit: plan_reroute.js; Verlengen: plan_extend.js; Inkorten:
// plan_trim.js; Overnemen: plan_takeover.js) work on the route of the concept. New legs get the profile chosen above the
// map, or are straight ("Rechte lijn" in the same choice). The tool's hint shows in the bar on
// the map, with the hint of Street View (map_switch.js). Each change is a step sent without
// leaving the page (plan_editor_live.js): the tool stays on and only the route and what goes
// with it are drawn anew. ↶ and ↷ (also Ctrl+Z and Ctrl+Y) step back and forth. The surface is always shown.
// Uses planView from plan_map.js, modeHintBar from map_switch.js, editorStep and markPending from plan_editor_live.js,
// surfaceView and toggleSurfaces from plan_surfaces.js, placeText from plan_reroute.js, and
// the clear, show and tap functions of the tools.
"use strict";

const EDITOR_HINTS = {
  draw: "Tik op de kaart waar de route heen moet: elke tik is een nieuw stuk aan het eind.",
  anchors: "Sleep een steunpunt, of tik op een steunpunt of een stuk om het te veranderen.",
  reroute: "Tik op het begin en het eind van het stuk, en sleep ✏ (of tik) naar waar de route langs moet.",
  cut: "Tik op het begin en het eind van het stuk dat eruit moet.",
  extend: "Sleep A (begin) of B (eind) naar waar de route moet beginnen of eindigen.",
  takeover: "Tik op de gele band op het begin en het eind van het stuk dat je wilt overnemen.",
  trim: "Tik op de route waar hij moet beginnen of eindigen.",
};
// Tools that lay no new legs: the choice for them is off meanwhile.
const EDITOR_TOOLS_WITHOUT_LEGS = ["trim", "anchors"];
const EDITOR_NO_LEGS_TITLE = "Dit gereedschap legt geen nieuwe stukken";
const EDITOR_START_TOOLS = ["draw", "anchors"]; // ?tool= when the editor opens
// In the event "plan-map-mode": a tool and Street View (plan_street_view.js) are never on
// together, so a tap on the route is either a change or a look.
const EDITOR_MODE = "editor";
const editorView = { tool: null, url: null };

function styleFields() {
  // How new legs are laid, as the server reads it (plan_reroute_forms.py): a profile or "straight".
  return { profile: document.getElementById("editor-profile").value };
}

function editorPost(action, fields) {
  editorStep(action, { ...styleFields(), ...fields });
}

function editorPreviewUrl(action, fields) {
  return `/api${editorView.url}/${action}?${new URLSearchParams({ ...styleFields(), ...fields })}`;
}

function startTool() {
  // A day just drawn opens with ?tool=draw.
  const tool = new URLSearchParams(location.search).get("tool");
  if (EDITOR_START_TOOLS.includes(tool)) {
    setTool(tool);
  }
}

function clearTools() {
  clearReroute();
  cancelExtension();
  showExtendHandles(false);
  clearTrim();
  clearTakeOver();
  showLegs(false);
  planView.map.closePopup();
}

function setTool(tool) {
  // Choosing the tool that is on switches it off; one tool at a time.
  editorView.tool = editorView.tool === tool ? null : tool;
  for (const button of document.querySelectorAll(".editor-tool[data-tool]")) {
    button.setAttribute("aria-pressed", String(button.dataset.tool === editorView.tool));
  }
  planView.map.getContainer().classList.toggle("reroute-mode", editorView.tool !== null);
  if (editorView.tool !== null) {
    document.dispatchEvent(new CustomEvent("plan-map-mode", { detail: EDITOR_MODE }));
  }
  redrawTool();
}

function onMapMode(event) {
  // Another mode switched on (Street View): the tool goes off.
  if (event.detail !== EDITOR_MODE && editorView.tool !== null) {
    setTool(editorView.tool);
  }
}

function showHint() {
  // Nothing without a tool: the buttons say what they do.
  const hint = document.getElementById("editor-hint");
  hint.textContent = EDITOR_HINTS[editorView.tool] || "";
  hint.classList.remove("editor-hint-error");
}

function showStyleChoice() {
  const select = document.getElementById("editor-profile");
  select.disabled = EDITOR_TOOLS_WITHOUT_LEGS.includes(editorView.tool);
  select.title = select.disabled ? EDITOR_NO_LEGS_TITLE : "";
}

function redrawTool() {
  // The tool's points on the route as it is now: after choosing it, or after a step.
  clearTools();
  showHint();
  showStyleChoice();
  showExtendHandles(editorView.tool === "extend");
  showLegs(editorView.tool === "anchors");
  if (editorView.tool === "takeover") {
    showBands();
  }
}

function onEditorTap(latlng) {
  // A tap on the map, the route (plan_actions.js) or another day (plan_map.js).
  if (editorView.tool === "reroute" || editorView.tool === "cut") {
    onRerouteTap(latlng);
  } else if (editorView.tool === "trim") {
    onTrimTap(latlng);
  } else if (editorView.tool === "takeover") {
    onTakeOverTap(latlng);
  } else if (editorView.tool === "draw") {
    markPending(latlng);
    editorPost("extend", { side: "end", place: placeText(latlng), tool: "draw" });
  }
}

function pressHistoryButton(action) {
  const button = document.querySelector(`form[action$="/editor/${action}"] button`);
  if (button && !button.disabled) {
    button.form.requestSubmit(); // sent like a click (plan_editor_live.js)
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

function placeEditorHints() {
  // Into the bar on the map (map_switch.js): whose alternative you edit, always; the tool's hint.
  const subject = document.getElementById("editor-subject");
  if (subject) {
    modeHintBar().appendChild(subject);
  }
  modeHintBar().appendChild(document.getElementById("editor-hint"));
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
  placeEditorHints();
  document.addEventListener("keydown", onEditorKey);
  document.addEventListener("plan-map-mode", onMapMode);
  surfaceView.checkbox.checked = true; // the editor always shows the surface
  toggleSurfaces();
  startTool();
}

document.addEventListener("plan-map-loaded", initEditor);
