// Map page: the selected routes as a heatmap (where routes overlap) or as separate lines.
// PostGIS does the heavy work; this file asks for the visible area and draws the answer.
// Needs common.js (fetchJson, addOpenStreetMapTiles), glow_layer.js and map_routes.js.
"use strict";

const MAP_MAX_ZOOM = 17;
const HEAT_MAX_ZOOM = 16; // closer in, the 10 m heatmap cells fall apart into separate dots
const DEFAULT_CENTER = [52.2, 5.3]; // the Netherlands, while no route is known
const DEFAULT_ZOOM = 7;
const AREA_PADDING = 0.25; // ask for a bit more than is visible, so panning shows no bare edge
const REFRESH_DELAY_MS = 150; // one request for a burst of map moves
const COORDINATE_DECIMALS = 5;
const FIT_PADDING_PX = [20, 20];
const METRES_PER_PIXEL_AT_EQUATOR = 156543.03392; // at zoom 0, as in move/geo/grid.py
// Cells are a few pixels apart (move/geo/grid.py); dots of this share of a cell touch, also
// along a diagonal, so a route is drawn as an unbroken line.
const HEAT_DOT_RADIUS_SHARE = 0.7;
// Dark red for the least used routes, through red to a glowing orange for the most used.
const HEAT_GRADIENT = { 0.0: "#6e0b0b", 0.3: "#b3141b", 0.55: "#e8361a", 0.8: "#ff7a1a", 1.0: "#ffb24a" };
const view = { map: null, layer: null, mode: "heatmap", timer: null, request: 0 };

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

function cellPixels(heatmap) {
  const latitude = view.map.getCenter().lat;
  const metresPerPixel = (METRES_PER_PIXEL_AT_EQUATOR * Math.cos((latitude * Math.PI) / 180)) / 2 ** view.map.getZoom();
  return heatmap.cell_size_m / metresPerPixel;
}

function heatIntensity(workouts, maxWorkouts) {
  // Logarithmic, so a route used twice differs from one used once, also next to a daily route.
  return maxWorkouts > 1 ? Math.log(workouts) / Math.log(maxWorkouts) : 0;
}

function heatLayer(heatmap) {
  const points = heatmap.cells.map(([lat, lon, workouts]) => [lat, lon, heatIntensity(workouts, heatmap.max_workouts)]);
  return new L.GlowLayer(points, { radius: cellPixels(heatmap) * HEAT_DOT_RADIUS_SHARE, gradient: HEAT_GRADIENT });
}

function heatLegend(data) {
  if (data.cells.length === 0) {
    return [];
  }
  const scale = document.createElement("span");
  scale.className = "heat-scale";
  scale.style.background = `linear-gradient(to right, ${Object.values(HEAT_GRADIENT).join(", ")})`;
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
  if (view.layer) {
    view.layer.remove();
  }
  const heat = view.mode === "heatmap";
  view.layer = (heat ? heatLayer(data) : routeLayer(data, view.map.getZoom())).addTo(view.map);
  view.map.getContainer().classList.toggle("heat-mode", heat);
  document.getElementById("map-legend").replaceChildren(...(heat ? heatLegend(data) : linesLegend(data, view.map.getZoom())));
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
  view.map.setMaxZoom(mode === "heatmap" ? HEAT_MAX_ZOOM : MAP_MAX_ZOOM); // zooms out if needed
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
  document.getElementById("map-filters").addEventListener("change", onFiltersChanged);
  document.querySelectorAll('input[name="view-mode"]').forEach((input) => {
    input.addEventListener("change", onModeChanged);
  });
  loadSummary().catch(showError);
});
