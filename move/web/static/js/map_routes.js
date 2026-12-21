// Map page, separate routes: line style, colours, highlighting, popups and the legend.
// Zoomed out, lines are thicker. Routes are coloured per sport or each in its own colour (the
// choice in the sidebar). Pointing at a route highlights it and dims the others.
// Needs Leaflet; the colours per sport come from the map element (data-sport-colors).
"use strict";

const ROUTE_OPACITY = 0.85;
// The line width at DETAIL_ZOOM and closer comes from the slider; further out lines get thicker.
const ROUTE_WEIGHT_STEP_PX = 0.75; // per zoom level further out
const ROUTE_WEIGHT_EXTRA_MAX_PX = 4;
const DETAIL_ZOOM = 15;
const ROUTE_DIMMED_OPACITY = 0.25; // the other routes while one is highlighted
const ROUTE_HIGHLIGHT_EXTRA_PX = 3;
const ROUTE_HIT_TOLERANCE_PX = 6; // pointing this close to a thin line still finds it
const ROUTE_COLORS = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#ff7f0e", "#17becf", "#8c564b", "#e377c2"];

function formatStart(isoTime) {
  const timeZone = document.getElementById("overview-map").dataset.timezone;
  const format = new Intl.DateTimeFormat("nl-NL", { dateStyle: "medium", timeStyle: "short", timeZone });
  return format.format(new Date(isoTime));
}

function routeLabel(properties) {
  return `${properties.sport_name} · ${formatStart(properties.start_time)}`;
}

function workoutTitle(properties) {
  // A link to the workout page, except for a viewer who sees only the map and the plans.
  if (document.getElementById("overview-map").dataset.workoutLinks === "false") {
    return textElement(routeLabel(properties));
  }
  const link = document.createElement("a");
  link.href = `/workouts/${properties.workout_id}`;
  link.textContent = routeLabel(properties);
  return link;
}

function routePopup(properties) {
  const link = workoutTitle(properties);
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

function routeColor(feature, colorBy) {
  if (colorBy === "route") {
    return ROUTE_COLORS[feature.id % ROUTE_COLORS.length];
  }
  const colors = sportColors();
  return colors[feature.properties.sport_code] || colors.other;
}

function highlightRoute(group, layer, weight) {
  group.eachLayer((other) => other.setStyle({ opacity: ROUTE_DIMMED_OPACITY }));
  layer.setStyle({ opacity: 1, weight: weight + ROUTE_HIGHLIGHT_EXTRA_PX });
  layer.bringToFront();
}

function routeLayer(collection, zoom, closeWidth, colorBy) {
  const weight = routeWeight(zoom, closeWidth);
  const group = L.geoJSON(collection, {
    renderer: L.canvas({ tolerance: ROUTE_HIT_TOLERANCE_PX }),
    style: (feature) => ({ weight, opacity: ROUTE_OPACITY, color: routeColor(feature, colorBy) }),
    onEachFeature: (feature, layer) => {
      layer.bindPopup(() => routePopup(feature.properties));
      layer.bindTooltip(textElement(routeLabel(feature.properties)), { sticky: true });
      layer.on("mouseover", () => highlightRoute(group, layer, weight));
      layer.on("mouseout", () => group.resetStyle());
    },
  });
  return group;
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

function linesLegend(data, colorBy) {
  const parts = [];
  if (colorBy === "sport") {
    const colors = sportColors();
    const sports = new Map(data.features.map((feature) => [feature.properties.sport_code, feature.properties.sport_name]));
    sports.forEach((name, code) => parts.push(legendItem(colors[code] || colors.other, name)));
  }
  if (data.truncated) {
    parts.push(`Alleen de nieuwste ${data.features.length} routes in beeld staan op de kaart.`);
  }
  return parts;
}
