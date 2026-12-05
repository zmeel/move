// Workout page: the route on an OpenStreetMap map and the charts against elapsed time.
// The data comes from the JSON API in SI units; this file converts speed to km/h.
"use strict";

const MS_TO_KMH = 3.6;
const SECONDS_PER_HOUR = 3600;
const SECONDS_PER_MINUTE = 60;
const ROUTE_COLOR = "#0b6e4f";
const TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const TILE_ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>-bijdragers';
const CHART_DEFINITIONS = [
  { key: "hr_bpm", label: "Hartslag", unit: "bpm", color: "#c0392b", factor: 1 },
  { key: "speed_ms", label: "Snelheid", unit: "km/u", color: ROUTE_COLOR, factor: MS_TO_KMH },
  { key: "elevation_m", label: "Hoogte", unit: "m", color: "#7f8c8d", factor: 1 },
  { key: "cadence_per_min", label: "Cadans", unit: "/min", color: "#8e44ad", factor: 1 },
  { key: "power_w", label: "Vermogen", unit: "W", color: "#d35400", factor: 1 },
];

async function fetchJson(url) {
  const response = await fetch(url, { credentials: "same-origin" });
  if (!response.ok) {
    throw new Error(`${url} gaf HTTP ${response.status}`);
  }
  return response.json();
}

function formatElapsed(totalSeconds) {
  const hours = Math.floor(totalSeconds / SECONDS_PER_HOUR);
  const minutes = Math.floor((totalSeconds % SECONDS_PER_HOUR) / SECONDS_PER_MINUTE);
  const seconds = Math.floor(totalSeconds % SECONDS_PER_MINUTE);
  const padded = (value) => String(value).padStart(2, "0");
  return hours > 0 ? `${hours}:${padded(minutes)}` : `${minutes}:${padded(seconds)}`;
}

function endpointMarker(latLng, color, label) {
  const style = { radius: 7, color: "#ffffff", weight: 2, fillColor: color, fillOpacity: 1 };
  return L.circleMarker(latLng, style).bindTooltip(label);
}

function drawRoute(element, feature) {
  const map = L.map(element, { scrollWheelZoom: false });
  L.tileLayer(TILE_URL, { maxZoom: 19, attribution: TILE_ATTRIBUTION }).addTo(map);
  const latLngs = feature.geometry.coordinates.map(([longitude, latitude]) => [latitude, longitude]);
  const line = L.polyline(latLngs, { color: ROUTE_COLOR, weight: 4 }).addTo(map);
  endpointMarker(latLngs[0], "#2e7d32", "Start").addTo(map);
  endpointMarker(latLngs[latLngs.length - 1], "#c62828", "Finish").addTo(map);
  map.fitBounds(line.getBounds(), { padding: [20, 20] });
}

function chartPoints(series, definition) {
  return series.elapsed_s.map((elapsed, index) => {
    const value = series[definition.key][index];
    return { x: elapsed, y: value === null ? null : value * definition.factor };
  });
}

function chartOptions(definition) {
  return {
    animation: false,
    locale: "nl-NL",
    maintainAspectRatio: false,
    plugins: { legend: { display: false }, title: { display: true, text: `${definition.label} (${definition.unit})` } },
    scales: {
      x: { type: "linear", ticks: { callback: formatElapsed, maxTicksLimit: 10 } },
      y: { title: { display: false } },
    },
    interaction: { mode: "index", intersect: false },
  };
}

function drawChart(container, series, definition) {
  const wrapper = document.createElement("div");
  wrapper.className = "chart";
  const canvas = document.createElement("canvas");
  wrapper.appendChild(canvas);
  container.appendChild(wrapper);
  const dataset = {
    data: chartPoints(series, definition),
    borderColor: definition.color,
    borderWidth: 1.5,
    pointRadius: 0,
    spanGaps: false,
  };
  return new Chart(canvas, { type: "line", data: { datasets: [dataset] }, options: chartOptions(definition) });
}

function drawCharts(container, series) {
  container.replaceChildren();
  const available = CHART_DEFINITIONS.filter((definition) => definition.key in series);
  if (available.length === 0) {
    container.textContent = "Geen meetwaarden om te tonen.";
  }
  available.forEach((definition) => drawChart(container, series, definition));
}

async function showRoute() {
  const element = document.getElementById("route-map");
  if (element) {
    drawRoute(element, await fetchJson(element.dataset.routeUrl));
  }
}

async function showCharts() {
  const container = document.getElementById("charts");
  if (container) {
    drawCharts(container, await fetchJson(container.dataset.seriesUrl));
  }
}

document.addEventListener("DOMContentLoaded", () => {
  showRoute().catch((error) => console.error(error));
  showCharts().catch((error) => {
    document.getElementById("charts").textContent = "De grafieken konden niet worden geladen.";
    console.error(error);
  });
});
