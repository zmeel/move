// Route editor without leaving the page: a step (a tool's change, ↶, ↷, Omdraaien,
// Terugzetten) goes to the server in the background, and then only what changed is drawn
// again: the route, its legs, the saved route under it, the profile, the surface and the
// sidebar. The map and its view stay. Steps go one after another, each on the route the one
// before made, so taps while drawing are not lost. Uses planView, drawDays, drawPreviousRoute
// and PLAN_ROUTE_EDGE from plan_map.js, fetchJson and textElement from common.js,
// updateProfile from plan_profile.js, reloadSurfaces from plan_surfaces.js, and editorView,
// showHint and redrawTool from plan_editor.js.
"use strict";

const STEP_FAILED = "Dat lukte niet. Probeer het opnieuw.";
const STEP_BUSY = "Bezig…";
const PENDING_STYLE = { radius: 6, color: "#1f2933", weight: 2, fillColor: "#ffffff", fillOpacity: 1, interactive: false };
const editorLive = { chain: Promise.resolve(), waiting: 0, marks: [] };
// The concept: with the surface shown, an edge in its day colour around the surface colours,
// so it stands apart from the saved route and the other days. style.css shows the edge only
// then, and makes the surface and the white outline narrower, so the route is no wider than
// elsewhere; without the surface the concept looks like any day.
const CONCEPT_EDGE_WEIGHT = 7;
const CONCEPT_OUTLINE = { ...PLAN_ROUTE_EDGE, className: "plan-concept-outline" };

function conceptEdge(day) {
  // Used by drawDays (plan_map.js) on the editor page.
  const style = {
    color: day.color, weight: CONCEPT_EDGE_WEIGHT, opacity: 1, interactive: false, className: "plan-concept-edge",
  };
  return L.layerGroup([L.polyline(day.coordinates, CONCEPT_OUTLINE), L.polyline(day.coordinates, style)]);
}

function keyRow(label, swatchStyle) {
  const row = document.createElement("li");
  const swatch = document.createElement("span");
  swatch.className = "surface-swatch";
  Object.assign(swatch.style, swatchStyle);
  row.append(swatch, textElement(label));
  return row;
}

function routeKeyRows() {
  // Under the surface legend (plan_surfaces.js), once the concept differs from the saved route.
  const day = planView.days[0];
  if (!day || !planView.previousLine) {
    return [];
  }
  const edge = { border: `3px solid ${day.color}`, boxSizing: "border-box", height: "0.75rem" };
  return [
    keyRow("Concept (rand in de dagkleur)", edge),
    keyRow("Opgeslagen route", { background: "rgba(82, 96, 109, 0.25)", height: "0.75rem" }),
  ];
}

async function sendStep(action, fields) {
  // As a form, with the token of the page; the answer says why a step was refused.
  const body = new FormData();
  body.append("csrf_token", document.querySelector("input[name=csrf_token]").value);
  Object.entries(fields).forEach(([name, value]) => body.append(name, value));
  const response = await fetch(`${editorView.url}/${action}`, {
    method: "POST", body, credentials: "same-origin", headers: { Accept: "application/json" },
  });
  const data = await response.json().catch(() => ({ error: STEP_FAILED }));
  return response.ok ? null : data.error || STEP_FAILED;
}

function showStepError(message) {
  // In the hint above the map (the sidebar may be hidden) and at the top of the sidebar.
  const hint = document.getElementById("editor-hint");
  hint.textContent = message;
  hint.classList.add("editor-hint-error");
  const flash = document.createElement("p");
  flash.className = "flash flash-error";
  flash.textContent = message;
  document.getElementById("editor-panel").prepend(flash);
}

function markPending(latlng) {
  // Where a tap of Tekenen will go, until the route has been drawn there.
  editorLive.marks.push(L.circleMarker(latlng, PENDING_STYLE).addTo(planView.map));
}

function editorStep(action, fields) {
  editorLive.waiting += 1;
  document.getElementById("editor-hint").textContent = STEP_BUSY;
  editorLive.chain = editorLive.chain.then(() => runStep(action, fields));
  return editorLive.chain;
}

async function runStep(action, fields) {
  let error = null;
  try {
    error = await sendStep(action, fields);
  } catch (exception) {
    console.error(exception);
    error = STEP_FAILED;
  }
  editorLive.waiting -= 1;
  if (editorLive.waiting === 0) {
    await refreshEditor(); // once the last step waiting is done
  }
  if (error) {
    showStepError(error);
  }
}

function redrawRoute(data, dataset) {
  [...planView.routeLayers, planView.previousLine].filter(Boolean).forEach((layer) => layer.remove());
  editorLive.marks.forEach((mark) => mark.remove());
  Object.assign(planView, { routeLayers: [], previousLine: null, days: data.days });
  Object.assign(planView, { legs: data.legs, anchors: data.anchors });
  editorLive.marks = [];
  drawPreviousRoute(data.previous_route, dataset);
  drawDays(data.days);
}

function announceStep(panel) {
  // For a screen reader, after each step: the state of the concept and its numbers. The
  // sidebar itself is drawn anew and so is not read out (a live region must stay in place).
  const status = panel.querySelector(".editor-status, .editor-state-text");
  const numbers = document.getElementById("editor-summary").textContent;
  const words = [status ? status.textContent : "", numbers].map((text) => text.replace(/\s+/g, " ").trim());
  document.getElementById("editor-announce").textContent = words.filter(Boolean).join(". ");
}

function showPanel(html) {
  // The sidebar anew (from the server's own template), and the buttons that depend on it.
  const panel = document.getElementById("editor-panel");
  panel.innerHTML = html;
  // The numbers of the bar at the bottom of a phone come with the sidebar (the server's HTML).
  const summary = document.getElementById("editor-summary-next");
  document.getElementById("editor-summary").replaceChildren(summary.content.cloneNode(true));
  announceStep(panel);
  const state = document.getElementById("editor-state").dataset;
  const enabled = { undo: state.canUndo, redo: state.canRedo, save: state.canUndo, discard: state.isOpen };
  for (const [action, flag] of Object.entries(enabled)) {
    document.querySelector(`.editor-bar form[action$="/editor/${action}"] button`).disabled = flag !== "True";
  }
}

async function refreshEditor() {
  const dataset = document.getElementById("plan-map").dataset;
  const fresh = { cache: "no-store" };
  try {
    const panelUrl = document.getElementById("editor-panel").dataset.panelUrl;
    const [map, profile, panel] = await Promise.all([
      fetchJson(dataset.mapUrl, fresh), fetchJson(dataset.profileUrl, fresh),
      fetch(panelUrl, { credentials: "same-origin", ...fresh }).then((response) => response.text()),
    ]);
    redrawRoute(map, dataset);
    updateProfile(profile.days);
    showPanel(panel);
    redrawTool();
    await reloadSurfaces();
  } catch (error) {
    console.error(error);
    showStepError("De kaart kon niet bijwerken. Laad de pagina opnieuw.");
  }
}

function onLiveSubmit(event) {
  // ↶, ↷, Omdraaien and Terugzetten (also in the sidebar, which is drawn anew) stay here.
  const form = event.target.closest("form.editor-live");
  if (!form || event.defaultPrevented) {
    return;
  }
  event.preventDefault();
  const fields = Object.fromEntries([...new FormData(form)].filter(([name]) => name !== "csrf_token"));
  editorStep(form.getAttribute("action").split("/editor/")[1], fields);
}

document.addEventListener("submit", onLiveSubmit);
