// Map page, separate routes: line style, colours, popups and the legend.
// Zoomed out, lines are thicker and coloured by sport; zoomed in, each route has its own colour.
// Needs Leaflet; the colours per sport come from the map element (data-sport-colors).
"use strict";

const ROUTE_OPACITY = 0.85;
// The line width at DETAIL_ZOOM and closer comes from the slider; further out lines get thicker.
const ROUTE_WEIGHT_STEP_PX = 0.75; // per zoom level further out
const ROUTE_WEIGHT_EXTRA_MAX_PX = 4;
const DETAIL_ZOOM = 15;
const SPORT_COLOR_ZOOM = 14; // further out every route gets the colour of its sport
const ROUTE_COLORS = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#ff7f0e", "#17becf", "#8c564b", "#e377c2"];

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

function routeWeight(zoom, closeWidth) {
  const extra = Math.max(0, DETAIL_ZOOM - zoom) * ROUTE_WEIGHT_STEP_PX;
  return closeWidth + Math.min(extra, ROUTE_WEIGHT_EXTRA_MAX_PX);
}

function sportColors() {
  return JSON.parse(document.getElementById("overview-map").dataset.sportColors);
}

function routeColor(feature, zoom) {
  if (zoom >= SPORT_COLOR_ZOOM) {
    return ROUTE_COLORS[feature.id % ROUTE_COLORS.length];
  }
  const colors = sportColors();
  return colors[feature.properties.sport_code] || colors.other;
}

function routeLayer(collection, zoom, closeWidth) {
  const weight = routeWeight(zoom, closeWidth);
  return L.geoJSON(collection, {
    style: (feature) => ({ weight, opacity: ROUTE_OPACITY, color: routeColor(feature, zoom) }),
    onEachFeature: (feature, layer) => layer.bindPopup(() => routePopup(feature.properties)),
  });
}

function legendItem(color, text) {
  const item = document.createElement("span");
  item.className = "legend-item";
  const swatch = document.createElement("span");
  swatch.className = "legend-swatch";
  swatch.style.background = color;
  item.append(swatch, text);
  return item;
}

function linesLegend(data, zoom) {
  const parts = [];
  if (zoom < SPORT_COLOR_ZOOM) {
    const colors = sportColors();
    const sports = new Map(data.features.map((feature) => [feature.properties.sport_code, feature.properties.sport_name]));
    sports.forEach((name, code) => parts.push(legendItem(colors[code] || colors.other, name)));
  }
  if (data.truncated) {
    parts.push(`Alleen de nieuwste ${data.features.length} routes in beeld staan op de kaart.`);
  }
  return parts;
}
