// Planning pages, overlay: the switch "Ondergrond" on the map colours the routes by their surface
// (asphalt, setts, gravel, unpaved) from OpenStreetMap, with the share of each in a legend, and
// puts the same colours in a band under the elevation profile. The worker looks the surface up
// (move/osm/surface_lookup.py); a day it has not done yet is named under the legend. While the
// surface shows, the days themselves turn grey (style.css, .surface-mode), so a day without a
// surface is not read as one.
// Uses planView from plan_map.js, profileView, kmText and METRES_PER_KM from plan_profile.js,
// fetchJsonOnce and textElement from common.js, and mapSwitch from map_switch.js.
"use strict";

const SURFACE_PANE = "surfaces";
const SURFACE_PANE_Z_INDEX = 450; // over the days (400), under the waypoints (600)
const SURFACE_STYLE = { weight: 6, opacity: 0.95, interactive: false, pane: SURFACE_PANE };
const SURFACE_COLORS = {
  paved: "#52606d", sett: "#7c3aed", gravel: "#f59e0b", unpaved: "#92400e", unknown: "#9aa5b1",
};
const NO_SURFACE_COLOR = "#cbd2d9"; // the grey of the days in surface mode (style.css)
const SURFACE_DASHES = { unknown: "4 6" }; // unknown is not a surface: dashed, faint
const SURFACE_BAND_HEIGHT_PX = 7;
const SURFACE_PERCENT = 100;
const surfaceView = { data: null, layer: null, loading: null, checkbox: null, details: null, shown: false };

function planSurfacesUrl(planId, dayId) {
  // dayId on the page of one day; also used to keep a plan offline (plan_offline.js).
  const oneDay = dayId ? `?day=${encodeURIComponent(dayId)}` : "";
  return `/api/plans/${planId}/surfaces${oneDay}`;
}

function surfaceLine(stretch) {
  const style = { ...SURFACE_STYLE, color: SURFACE_COLORS[stretch.surface] };
  return L.polyline(stretch.coordinates, { ...style, dashArray: SURFACE_DASHES[stretch.surface] });
}

function allStretches(data) {
  return data.days.flatMap((day) => day.stretches);
}

function metresPerSurface(stretches) {
  const metres = {};
  for (const stretch of stretches) {
    metres[stretch.surface] = (metres[stretch.surface] || 0) + stretch.end_m - stretch.start_m;
  }
  return metres;
}

function legendRow(surface, label, metres, totalM) {
  const row = document.createElement("li");
  const swatch = document.createElement("span");
  swatch.className = "surface-swatch";
  swatch.style.background = SURFACE_COLORS[surface];
  const share = Math.round((SURFACE_PERCENT * metres) / totalM);
  row.append(swatch, textElement(`${label} ${kmText(metres / METRES_PER_KM)} · ${share} %`));
  return row;
}

function surfaceLegend(data) {
  const metres = metresPerSurface(allStretches(data));
  const totalM = Object.values(metres).reduce((sum, value) => sum + value, 0);
  const list = document.createElement("ul");
  list.className = "surface-legend";
  for (const [surface, label] of Object.entries(data.labels)) {
    if (metres[surface] > 0) {
      list.appendChild(legendRow(surface, label, metres[surface], totalM));
    }
  }
  return list;
}

function dayNumbers(data, status) {
  return data.days.filter((day) => day.status === status).map((day) => day.number).join(", ");
}

function missingRow(data) {
  // The grey of the days that have no surface (yet), named.
  const missing = data.days.filter((day) => day.status !== "done").map((day) => day.number);
  if (missing.length === 0) {
    return null;
  }
  const row = document.createElement("li");
  const swatch = document.createElement("span");
  swatch.className = "surface-swatch";
  swatch.style.background = NO_SURFACE_COLOR;
  const which = data.days.length === 1 ? "" : `: dag ${missing.join(", ")}`;
  row.append(swatch, textElement(`Nog geen gegevens${which}`));
  return row;
}

function surfaceNote(data) {
  // Which days have no surface yet, and why; the page of a day has only its own day.
  const pending = dayNumbers(data, "pending");
  const failed = dayNumbers(data, "failed");
  const notes = [];
  if (pending && !data.lookup) {
    notes.push("Ondergrond ophalen staat uit; de beheerder kan het aanzetten.");
  } else if (pending) {
    notes.push(data.days.length === 1 ? "Wordt nog opgehaald." : `Dag ${pending} wordt nog opgehaald.`);
  }
  if (failed) {
    notes.push(data.days.length === 1 ? "Ophalen mislukt." : `Dag ${failed}: ophalen mislukt.`);
  }
  return notes.join(" ");
}

function showSurfaceDetails(data) {
  const note = textElement(surfaceNote(data));
  note.className = "muted surface-note";
  const legend = surfaceLegend(data);
  const missing = missingRow(data);
  if (missing) {
    legend.appendChild(missing);
  }
  if (typeof routeKeyRows === "function") {
    legend.append(...routeKeyRows()); // the route editor: concept and saved route
  }
  surfaceView.details.replaceChildren(legend, note);
}

function drawSurfaceBand(chart) {
  if (!surfaceView.shown || chart !== profileView.chart) {
    return;
  }
  const { ctx, chartArea } = chart;
  const scale = chart.scales.x;
  ctx.save();
  ctx.beginPath();
  ctx.rect(chartArea.left, chartArea.top, chartArea.right - chartArea.left, chartArea.bottom - chartArea.top);
  ctx.clip();
  for (const stretch of allStretches(surfaceView.data)) {
    const left = scale.getPixelForValue(stretch.start_m / METRES_PER_KM);
    const right = scale.getPixelForValue(stretch.end_m / METRES_PER_KM);
    ctx.fillStyle = SURFACE_COLORS[stretch.surface];
    ctx.fillRect(left, chartArea.bottom - SURFACE_BAND_HEIGHT_PX, right - left, SURFACE_BAND_HEIGHT_PX);
  }
  ctx.restore();
}

async function loadSurfaces(fresh = false) {
  // fresh: the route editor after a step, whose surface changed.
  const { planId, dayId, surfacesUrl } = document.getElementById("plan-map").dataset;
  const url = surfacesUrl || planSurfacesUrl(planId, dayId);
  surfaceView.details.replaceChildren(textElement("laden…"));
  try {
    surfaceView.data = await (fresh ? fetchJson(url, { cache: "no-store" }) : fetchJsonOnce(url));
    surfaceView.layer = L.layerGroup(allStretches(surfaceView.data).map(surfaceLine));
    showSurfaceDetails(surfaceView.data);
  } catch (error) {
    console.error(error);
    surfaceView.details.replaceChildren(textElement("laden mislukt"));
  }
}

async function toggleSurfaces() {
  if (surfaceView.checkbox.checked && !surfaceView.layer) {
    // Switched off and on again while loading: wait for the same load, so one layer is made.
    surfaceView.loading = surfaceView.loading || loadSurfaces();
    await surfaceView.loading;
    surfaceView.loading = null;
  }
  surfaceView.shown = surfaceView.checkbox.checked && surfaceView.layer !== null;
  surfaceView.details.hidden = !surfaceView.checkbox.checked;
  planView.map.getContainer().classList.toggle("surface-mode", surfaceView.shown);
  if (surfaceView.layer) {
    surfaceView.layer[surfaceView.shown ? "addTo" : "remove"](planView.map);
  }
  if (profileView.chart) {
    profileView.chart.update("none"); // draws or clears the band under the profile
  }
}

async function reloadSurfaces() {
  // The route editor after a step: the new surface replaces the old one at once.
  const old = surfaceView.layer;
  await loadSurfaces(true);
  if (old) {
    old.remove();
  }
  if (surfaceView.shown && surfaceView.layer) {
    surfaceView.layer.addTo(planView.map);
  }
  if (profileView.chart) {
    profileView.chart.update("none");
  }
}

function surfaceControl() {
  const control = L.control({ position: "topright" });
  control.onAdd = () => {
    const { box, checkbox } = mapSwitch({ className: "surface-control", icon: "🛣", name: "Ondergrond" });
    surfaceView.checkbox = checkbox;
    surfaceView.checkbox.addEventListener("change", toggleSurfaces);
    return box;
  };
  return control;
}

function surfaceLegendControl() {
  // Bottom left, apart from the switches: on a phone it would push them down over the routes.
  const control = L.control({ position: "bottomleft" });
  control.onAdd = () => {
    surfaceView.details = L.DomUtil.create("div", "leaflet-bar map-panel surface-details");
    surfaceView.details.hidden = true;
    L.DomEvent.disableClickPropagation(surfaceView.details);
    return surfaceView.details;
  };
  return control;
}

function initPlanSurfaces() {
  // Only for a plan with days (or the route editor), once plan_map.js has made the map.
  const dataset = planView.map ? document.getElementById("plan-map").dataset : {};
  if (!dataset.candidatesUrl && !dataset.surfacesUrl) {
    return;
  }
  const pane = planView.map.createPane(SURFACE_PANE);
  pane.style.zIndex = SURFACE_PANE_Z_INDEX;
  pane.style.pointerEvents = "none"; // clicks and hovers go to the day underneath
  Chart.register({ id: "surfaceBand", afterDatasetsDraw: drawSurfaceBand });
  surfaceControl().addTo(planView.map);
  surfaceLegendControl().addTo(planView.map);
}

document.addEventListener("DOMContentLoaded", initPlanSurfaces);
