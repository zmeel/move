// "Routes op de kaart": a panel at the bottom left of the map of a day and of the route editor
// to switch routes on and off, so lines that lie on top of each other stay readable: the route
// being edited (or the day's own), the saved route or previous version, the route of the day
// when you edit an alternative, the other alternatives, the other days, and the archive (off at
// first, fetched when switched on). The browser remembers the choices; the route itself always
// starts on. On a phone the panel is a button that opens it. Uses planView and SAVED_ROUTE_PANE
// from plan_map.js, OTHER_DAYS_PANE too, the archive lines of plan_archive_map.js, and
// textElement from common.js.
"use strict";

const ROUTE_LAYERS_KEY = "move.route-layers";
const ROUTE_LAYERS_PHONE = "(max-width: 640px)";
const DAY_ROUTE_PANE = "dayRoute";
const DAY_ROUTE_PANE_Z_INDEX = 380;
const ALTERNATIVES_PANE = "alternatives";
const ALTERNATIVES_PANE_Z_INDEX = 350;
const ALTERNATIVE_EDGE_STYLE = { color: "#ffffff", weight: 7, opacity: 0.8, interactive: false };
const ALTERNATIVE_STYLE = { color: "#334e68", weight: 4, opacity: 0.95, dashArray: "1 8", lineCap: "round" };
const routeLayers = { archive: null, boxes: new Map() };

function ensurePane(name, zIndex) {
  if (!planView.map.getPane(name)) {
    planView.map.createPane(name).style.zIndex = zIndex;
  }
  return name;
}

function drawDayRoute(coordinates) {
  // Editing an alternative: the route of the day itself as a hollow line, to compare with.
  const pane = ensurePane(DAY_ROUTE_PANE, DAY_ROUTE_PANE_Z_INDEX);
  const outer = L.polyline(coordinates, { ...ARCHIVE_HOLLOW_OUTER, pane });
  outer.bindTooltip(textElement("Route van de dag"), { sticky: true });
  L.layerGroup([outer, L.polyline(coordinates, { ...ARCHIVE_HOLLOW_INNER, pane, interactive: false })]).addTo(planView.map);
}

function drawAlternatives(alternatives) {
  const pane = ensurePane(ALTERNATIVES_PANE, ALTERNATIVES_PANE_Z_INDEX);
  for (const alternative of alternatives) {
    L.polyline(alternative.coordinates, { ...ALTERNATIVE_EDGE_STYLE, pane }).addTo(planView.map);
    const line = L.polyline(alternative.coordinates, { ...ALTERNATIVE_STYLE, pane }).addTo(planView.map);
    line.bindTooltip(textElement(`${alternative.name} · van ${alternative.owner}`), { sticky: true });
  }
}

async function drawArchive() {
  // Once, when the archive is switched on for the first time.
  const data = await fetchJson(`/api/plans/${planView.planId}/archive/map`);
  makeArchivePanes(planView.map);
  routeLayers.archive = data.archived.map((route) => archiveLine(route).group.addTo(planView.map));
}

function layerChoices() {
  // [key, name, whether it starts on] for what this map has.
  const data = planView.data;
  const editing = typeof editorView !== "undefined";
  const choices = [["own", editing ? "Concept" : "Route van de dag", true]];
  if (editing || planView.previousLine) {
    choices.push(["saved", editing ? "Opgeslagen route" : "Vorige versie", true]);
  }
  if (data.day_route) {
    choices.push(["dayRoute", "Route van de dag", true]);
  }
  if (data.alternatives?.length) {
    choices.push(["alternatives", editing ? "Andere alternatieven" : "Alternatieven", true]);
  }
  if (data.other_days?.length) {
    choices.push(["otherDays", "Andere dagen", true]);
  }
  return [...choices, ["archive", "Archief", false]];
}

const LAYER_PANES = {
  saved: () => SAVED_ROUTE_PANE, dayRoute: () => DAY_ROUTE_PANE, alternatives: () => ALTERNATIVES_PANE,
  otherDays: () => OTHER_DAYS_PANE, archive: () => ARCHIVE_PANE,
};

async function showLayer(key, shown) {
  if (key === "own") {
    planView.map.getContainer().classList.toggle("routes-hide-own", !shown);
    return;
  }
  if (key === "archive" && shown && !routeLayers.archive) {
    await drawArchive();
  }
  const pane = planView.map.getPane(LAYER_PANES[key]());
  if (pane) {
    pane.style.display = shown ? "" : "none";
  }
}

function rememberedLayers() {
  try {
    return JSON.parse(localStorage.getItem(ROUTE_LAYERS_KEY)) || {};
  } catch {
    return {};
  }
}

function rememberLayers() {
  const choices = {};
  routeLayers.boxes.forEach((box, key) => {
    choices[key] = box.checked;
  });
  delete choices.own; // the route itself always starts on
  localStorage.setItem(ROUTE_LAYERS_KEY, JSON.stringify(choices));
}

function layerRow([key, name, startsOn], remembered) {
  const label = document.createElement("label");
  const box = document.createElement("input");
  box.type = "checkbox";
  box.checked = key in remembered && key !== "own" ? remembered[key] : startsOn;
  box.addEventListener("change", () => {
    showLayer(key, box.checked).catch(() => (box.checked = false));
    rememberLayers();
  });
  routeLayers.boxes.set(key, box);
  label.append(box, textElement(name));
  return label;
}

function routeLayersPanel() {
  const panel = L.DomUtil.create("details", "leaflet-bar map-panel route-layers");
  panel.open = !window.matchMedia(ROUTE_LAYERS_PHONE).matches;
  const summary = document.createElement("summary");
  summary.append(textElement("☰ Routes op de kaart"));
  const fields = document.createElement("fieldset");
  const legend = document.createElement("legend");
  legend.className = "visually-hidden";
  legend.textContent = "Routes op de kaart";
  const remembered = rememberedLayers();
  fields.append(legend, ...layerChoices().map((choice) => layerRow(choice, remembered)));
  panel.append(summary, fields);
  L.DomEvent.disableClickPropagation(panel);
  return panel;
}

function initRouteLayers() {
  const data = planView.data;
  if (!planView.dayId || !data) {
    return; // only the map of one day and the route editor
  }
  if (data.day_route) {
    drawDayRoute(data.day_route);
  }
  drawAlternatives(data.alternatives || []);
  const control = L.control({ position: "bottomleft" });
  control.onAdd = routeLayersPanel;
  control.addTo(planView.map);
  routeLayers.boxes.forEach((box, key) => showLayer(key, box.checked));
}

document.addEventListener("plan-map-loaded", initRouteLayers);
