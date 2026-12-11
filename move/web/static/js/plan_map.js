// Planning pages: the route of every day and the waypoints on a map. A click on the map chooses
// the place of a new waypoint; on the plan page the waypoint list zooms to a waypoint.
// On the page of one day (data-day-id) that day's route is drawn and fitted, with the plan's
// other days as grey lines behind it; a click on one opens its page.
// A click on a route itself is handled in plan_actions.js.
// Needs common.js (fetchJson, addOpenStreetMapTiles, textElement) and openDayPage from
// plan_actions.js.
"use strict";

const PLAN_DEFAULT_CENTER = [52.2, 5.3]; // the Netherlands, while the plan has no routes
const PLAN_DEFAULT_ZOOM = 7;
const PLAN_FIT_PADDING_PX = [30, 30];
const PLAN_ROUTE_WEIGHT = 4;
const PLAN_ROUTE_OPACITY = 0.85;
const PLAN_COORDINATE_DECIMALS = 6; // about 10 cm
const WAYPOINT_ZOOM = 15;
const ICON_SIZE_PX = 28;
// Workouts that rode the plan: dark dashes over the coloured days, so both stay visible.
const RIDDEN_STYLE = { color: "#1f2933", weight: 3, opacity: 0.9, dashArray: "6 6", interactive: false };
// The other days on the page of a day: grey, under the nearby workouts (350) and the day (400).
const OTHER_DAYS_PANE = "otherDays";
const OTHER_DAYS_PANE_Z_INDEX = 340;
const OTHER_DAY_STYLE = { color: "#9aa5b1", weight: 4, opacity: 0.8, pane: OTHER_DAYS_PANE };
const OTHER_DAY_HOVER = { color: "#5f6b7a", opacity: 1 };
// Workouts added by hand: dotted instead of dashed, so they stand apart from those found.
const ADDED_STYLE = { dashArray: "1 7", lineCap: "round" };
const planView = {
  planId: null, dayId: null, map: null, days: [], waypoints: [], dayLines: new Map(), markers: new Map(), newMarker: null,
};

function symbolIcon(symbol, extraClass = "") {
  const icon = document.createElement("span");
  icon.textContent = symbol;
  const half = ICON_SIZE_PX / 2;
  return L.divIcon({
    className: `waypoint-icon ${extraClass}`.trim(),
    html: icon.outerHTML,
    iconSize: [ICON_SIZE_PX, ICON_SIZE_PX],
    iconAnchor: [half, half],
  });
}

function popupContent(parts) {
  // Text through textContent, so names and notes typed by people are never read as HTML.
  const box = document.createElement("div");
  for (const [tag, text] of parts) {
    if (text) {
      const element = document.createElement(tag);
      element.textContent = text;
      box.appendChild(element);
    }
  }
  return box;
}

function drawDays(days) {
  for (const day of days) {
    const style = { color: day.color, weight: PLAN_ROUTE_WEIGHT, opacity: PLAN_ROUTE_OPACITY };
    const line = L.polyline(day.coordinates, style);
    line.bindPopup(popupContent([["strong", `${day.number}. ${day.name}`], ["div", day.distance]]));
    line.addTo(planView.map);
    planView.dayLines.set(String(day.id), line);
    addRouteActions(day);
  }
}

function drawOtherDays(days) {
  if (days.length === 0) {
    return;
  }
  planView.map.createPane(OTHER_DAYS_PANE).style.zIndex = OTHER_DAYS_PANE_Z_INDEX;
  for (const day of days) {
    const line = L.polyline(day.coordinates, { ...OTHER_DAY_STYLE, bubblingMouseEvents: false });
    line.bindTooltip(textElement(`${day.number}. ${day.name} · ${day.distance}`), { sticky: true });
    line.on("mouseover", () => line.setStyle(OTHER_DAY_HOVER));
    line.on("mouseout", () => line.setStyle(OTHER_DAY_STYLE));
    line.on("click", () => openDayPage(day));
    line.addTo(planView.map);
  }
}

function drawRidden(workouts, addedIds) {
  const added = new Set((addedIds || "").split(",").filter(Boolean));
  for (const workout of workouts) {
    const style = added.has(String(workout.id)) ? { ...RIDDEN_STYLE, ...ADDED_STYLE } : RIDDEN_STYLE;
    L.polyline(workout.coordinates, style).addTo(planView.map);
  }
}

function drawWaypoints(waypoints) {
  for (const point of waypoints) {
    const options = { icon: symbolIcon(point.symbol), title: point.name };
    const marker = L.marker([point.lat, point.lon], options);
    marker.bindPopup(popupContent([["strong", point.name], ["div", point.label], ["p", point.note]]));
    marker.addTo(planView.map);
    planView.markers.set(String(point.id), marker);
  }
}

function fitPlan() {
  // The page of a day fits the day; its waypoints elsewhere on the trip stay out of view.
  const markers = planView.dayId ? [] : [...planView.markers.values()];
  const layers = [...planView.dayLines.values(), ...markers];
  if (layers.length > 0) {
    planView.map.fitBounds(L.featureGroup(layers).getBounds(), { padding: PLAN_FIT_PADDING_PX });
  }
}

function showNewPlace(latLng) {
  if (planView.newMarker) {
    planView.newMarker.setLatLng(latLng);
  } else {
    planView.newMarker = L.marker(latLng, { icon: symbolIcon("➕", "waypoint-new") });
    planView.newMarker.addTo(planView.map);
  }
}

function chooseWaypointPlace(event) {
  const { lat, lng } = event.latlng;
  document.getElementById("waypoint-lat").value = lat.toFixed(PLAN_COORDINATE_DECIMALS);
  document.getElementById("waypoint-lon").value = lng.toFixed(PLAN_COORDINATE_DECIMALS);
  showNewPlace(event.latlng);
  const hint = document.getElementById("waypoint-hint");
  hint.textContent = "Plek gekozen. Vul een naam in en voeg het waypoint toe.";
  document.getElementById("waypoint-name").focus();
}

function restoreChosenPlace() {
  // After a refused form the chosen place comes back from the server.
  const lat = parseFloat(document.getElementById("waypoint-lat").value);
  const lon = parseFloat(document.getElementById("waypoint-lon").value);
  if (Number.isFinite(lat) && Number.isFinite(lon)) {
    showNewPlace([lat, lon]);
    document.getElementById("waypoint-hint").textContent = "Plek gekozen. Vul een naam in en voeg het waypoint toe.";
  }
}

function showOnMap(layer, zoomTo) {
  document.getElementById("plan-map").scrollIntoView({ block: "nearest" });
  zoomTo(layer);
  layer.openPopup();
}

function connectListLinks() {
  const zoomMarker = (marker) => {
    planView.map.setView(marker.getLatLng(), Math.max(planView.map.getZoom(), WAYPOINT_ZOOM));
  };
  for (const button of document.querySelectorAll(".waypoint-link")) {
    const marker = () => planView.markers.get(button.dataset.waypointId);
    button.addEventListener("click", () => marker() && showOnMap(marker(), zoomMarker));
  }
}

function planMapUrl(planId, dataset) {
  // Also used to keep a plan offline (plan_offline.js): the same URL finds the kept copy.
  const ridden = encodeURIComponent(dataset.riddenIds || "");
  const oneDay = dataset.dayId ? `&day=${encodeURIComponent(dataset.dayId)}` : "";
  return `/api/plans/${planId}/map?ridden=${ridden}${oneDay}`;
}

async function loadPlan(planId, dataset) {
  const data = await fetchJson(planMapUrl(planId, dataset));
  planView.days = data.days;
  planView.waypoints = data.waypoints;
  drawOtherDays(data.other_days);
  drawDays(data.days);
  drawRidden(data.ridden, dataset.addedIds);
  drawWaypoints(data.waypoints);
  fitPlan();
  document.dispatchEvent(new Event("plan-map-loaded"));
}

function initPlanMap() {
  const element = document.getElementById("plan-map");
  if (!element) {
    return;
  }
  planView.planId = element.dataset.planId;
  planView.dayId = element.dataset.dayId || null;
  planView.map = L.map(element).setView(PLAN_DEFAULT_CENTER, PLAN_DEFAULT_ZOOM);
  addOpenStreetMapTiles(planView.map);
  const hasWaypointForm = document.getElementById("waypoint-form") !== null;
  if (hasWaypointForm) {
    planView.map.on("click", chooseWaypointPlace);
    connectListLinks();
    restoreChosenPlace();
  }
  loadPlan(planView.planId, element.dataset).catch((error) => {
    console.error(error);
    element.replaceChildren(textElement("De kaart kon niet laden."));
  });
}

document.addEventListener("DOMContentLoaded", initPlanMap);
