// Map page: the selected routes as a heatmap (where routes overlap) or as separate lines.
// PostGIS does the heavy work; this file asks for the visible area and draws the answer.
// Needs common.js (fetchJson, addOpenStreetMapTiles) and the Leaflet.heat plugin.
"use strict";

const MAP_MAX_ZOOM = 17; // closer in, the 10 m heatmap cells fall apart into separate dots
const DEFAULT_CENTER = [52.2, 5.3]; // the Netherlands, while no route is known
const DEFAULT_ZOOM = 7;
const AREA_PADDING = 0.25; // ask for a bit more than is visible, so panning shows no bare edge
const REFRESH_DELAY_MS = 150; // one request for a burst of map moves
const COORDINATE_DECIMALS = 5;
const FIT_PADDING_PX = [20, 20];
// Leaflet.heat merges points per (radius + blur) / 2 = 9 px; the server's cells are at least 10 px,
// so every drawn point is one cell. A radius above 10 px lets neighbouring cells blend into a band. maxZoom 0 switches off the plugin's fading when zoomed out:
// the server already scales the cells to the zoom.
const HEAT_OPTIONS = { radius: 12, blur: 6, minOpacity: 0.3, maxZoom: 0 };
const ROUTE_STYLE = { weight: 3, opacity: 0.85 };
const ROUTE_COLORS = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#ff7f0e", "#17becf", "#8c564b", "#e377c2"];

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

function formatStart(isoTime) {
  const timeZone = document.getElementById("overview-map").dataset.timezone;
  const format = new Intl.DateTimeFormat("nl-NL", { dateStyle: "medium", timeStyle: "short", timeZone });
  return format.format(new Date(isoTime));
}

function routePopup(properties) {
  const link = document.createElement("a");
  link.href = `/workouts/${properties.workout_id}`;
  link.textContent = `${properties.sport_name} · ${formatStart(properties.start_time)}`;
  const account = document.createElement("div");
  account.textContent = properties.account_name;
  const popup = document.createElement("div");
  popup.append(link, account);
  return popup;
}

function routeLayer(collection) {
  return L.geoJSON(collection, {
    style: (feature) => ({ ...ROUTE_STYLE, color: ROUTE_COLORS[feature.id % ROUTE_COLORS.length] }),
    onEachFeature: (feature, layer) => layer.bindPopup(() => routePopup(feature.properties)),
  });
}

function heatLayer(heatmap) {
  return L.heatLayer(heatmap.cells, { ...HEAT_OPTIONS, max: Math.max(1, heatmap.max_workouts) });
}

function legendText(data) {
  if (view.mode === "lines") {
    return data.truncated ? `Alleen de nieuwste ${data.features.length} routes in beeld staan op de kaart.` : "";
  }
  if (data.cells.length === 0) {
    return "";
  }
  const cell = Math.round(data.cell_size_m);
  return `Kleur: aantal verschillende workouts per vak van ongeveer ${cell} m (blauw: weinig, rood: ${data.max_workouts}).`;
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
  view.layer = (view.mode === "heatmap" ? heatLayer(data) : routeLayer(data)).addTo(view.map);
  document.getElementById("map-legend").textContent = legendText(data);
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

function setMode(mode) {
  view.mode = mode;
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
  view.mode = event.target.value;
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
