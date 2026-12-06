// Map page: the selected routes as a heatmap (where routes overlap) or as separate lines.
// PostGIS does the heavy work; this file asks for the visible area and draws the answer.
// Needs common.js (fetchJson, addOpenStreetMapTiles), glow_layer.js, map_routes.js and
// map_view_options.js.
"use strict";

const MAP_MAX_ZOOM = 17;
const DEFAULT_CENTER = [52.2, 5.3]; // the Netherlands, while no route is known
const DEFAULT_ZOOM = 7;
const AREA_PADDING = 0.25; // ask for a bit more than is visible, so panning shows no bare edge
const REFRESH_DELAY_MS = 150; // one request for a burst of map moves
const COORDINATE_DECIMALS = 5;
const FIT_PADDING_PX = [20, 20];
// Violet for the least used routes, through crimson, red and orange to a glowing pale yellow
// for the most used: the colours of a "touring arteries" map, on a dark background.
const HEAT_GRADIENT = {
  0.0: "#6a35b0",
  0.15: "#9a3aa8",
  0.3: "#c8306a",
  0.45: "#dd3a22",
  0.65: "#ff7a1a",
  0.85: "#ffb347",
  1.0: "#fff2cc",
};
// shown: the mode and data of the layer on the map, to redraw it when a slider moves
const view = { map: null, layer: null, shown: null, mode: "heatmap", timer: null, request: 0 };

function filterParameters() {
  const parameters = new URLSearchParams();
  for (const [name, value] of new FormData(document.getElementById("map-filters"))) {
    if (value) {
      parameters.set(name, value);
    }
  }
  return parameters;
}

function areaParameters() {
  const area = view.map.getBounds().pad(AREA_PADDING);
  const edges = [area.getWest(), area.getSouth(), area.getEast(), area.getNorth()];
  const parameters = filterParameters();
  parameters.set("bbox", edges.map((edge) => edge.toFixed(COORDINATE_DECIMALS)).join(","));
  parameters.set("zoom", view.map.getZoom());
  return parameters;
}

function heatIntensity(workouts, maxWorkouts) {
  // Logarithmic, so a route used twice differs from one used once, also next to a daily route.
  return maxWorkouts > 1 ? Math.log(workouts) / Math.log(maxWorkouts) : 0;
}

function heatLayer(heatmap) {
  const segments = heatmap.segments.map(([startLat, startLon, endLat, endLon, workouts]) => {
    return [startLat, startLon, endLat, endLon, heatIntensity(workouts, heatmap.max_workouts)];
  });
  return new L.GlowLayer(segments, { width: lineWidth("heatmap"), gradient: HEAT_GRADIENT });
}

function heatLegend(data) {
  if (data.segments.length === 0) {
    return [];
  }
  const scale = document.createElement("span");
  scale.className = "heat-scale";
  // Explicit stops: JavaScript lists the keys 0 and 1 before 0.3, so the order cannot be trusted.
  const stops = Object.entries(HEAT_GRADIENT).map(([stop, color]) => `${color} ${Number(stop) * 100}%`);
  scale.style.background = `linear-gradient(to right, ${stops.join(", ")})`;
  const cell = Math.round(data.cell_size_m);
  const most = data.max_workouts === 1 ? "1 workout" : `${data.max_workouts} workouts`;
  return [`Aantal verschillende workouts per vak van ongeveer ${cell} m: 1 `, scale, ` ${most}`];
}

async function refreshLayer() {
  const request = ++view.request;
  const path = view.mode === "heatmap" ? "/api/map/heatmap" : "/api/map/routes";
  const data = await fetchJson(`${path}?${areaParameters()}`);
  if (request !== view.request) {
    return; // the map moved again; a newer answer is on its way
  }
  view.shown = { mode: view.mode, data };
  drawLayer();
}

function drawLayer() {
  if (!view.shown) {
    return;
  }
  const { mode, data } = view.shown;
  const heat = mode === "heatmap";
  const zoom = view.map.getZoom();
  if (view.layer) {
    view.layer.remove();
  }
  view.layer = (heat ? heatLayer(data) : routeLayer(data, zoom, lineWidth("lines"), routeColorBy())).addTo(view.map);
  view.map.getContainer().classList.toggle("heat-mode", heat);
  document.getElementById("map-legend").replaceChildren(...(heat ? heatLegend(data) : linesLegend(data, routeColorBy())));
}

function showError(error) {
  document.getElementById("map-info").textContent = "De kaart kon niet worden geladen.";
  console.error(error);
}

function scheduleRefresh() {
  clearTimeout(view.timer);
  view.timer = setTimeout(() => refreshLayer().catch(showError), REFRESH_DELAY_MS);
}

function summaryText(summary) {
  if (summary.route_count === 0) {
    return "Geen routes met GPS bij deze filters.";
  }
  const routes = summary.route_count === 1 ? "1 route" : `${summary.route_count} routes`;
  if (summary.overlapping) {
    return `${routes} met GPS. Ze overlappen elkaar, daarom zie je eerst de heatmap.`;
  }
  return `${routes} met GPS, zonder overlap.`;
}

function applyMode(mode) {
  view.mode = mode;
  showModeOptions(mode);
}

function setMode(mode) {
  applyMode(mode);
  document.querySelector(`input[name="view-mode"][value="${mode}"]`).checked = true;
}

async function loadSummary() {
  const summary = await fetchJson(`/api/map/summary?${filterParameters()}`);
  document.getElementById("map-info").textContent = summaryText(summary);
  setMode(summary.overlapping ? "heatmap" : "lines");
  if (summary.bounds) {
    const { west, south, east, north } = summary.bounds;
    view.map.fitBounds([[south, west], [north, east]], { padding: FIT_PADDING_PX, maxZoom: MAP_MAX_ZOOM });
  }
  scheduleRefresh();
}

function onFiltersChanged() {
  const query = filterParameters().toString();
  history.replaceState(null, "", query ? `/map?${query}` : "/map");
  loadSummary().catch(showError);
}

function onModeChanged(event) {
  applyMode(event.target.value);
  scheduleRefresh();
}

function createMap(element) {
  const map = L.map(element, { maxZoom: MAP_MAX_ZOOM }).setView(DEFAULT_CENTER, DEFAULT_ZOOM);
  addOpenStreetMapTiles(map);
  map.on("moveend", scheduleRefresh);
  return map;
}

document.addEventListener("DOMContentLoaded", () => {
  view.map = createMap(document.getElementById("overview-map"));
  setUpViewOptions(drawLayer);
  document.getElementById("map-filters").addEventListener("change", onFiltersChanged);
  document.querySelectorAll('input[name="view-mode"]').forEach((input) => {
    input.addEventListener("change", onModeChanged);
  });
  loadSummary().catch(showError);
});
