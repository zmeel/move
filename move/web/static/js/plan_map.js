// Planning pages: the route of every day and the waypoints on a map; on the plan page the
// waypoint list zooms to a waypoint. On the page of one day (data-day-id) that day's route is
// drawn and fitted, with the plan's other days as grey lines behind it; a click on one opens its
// page. A click on a route itself is handled in plan_actions.js, adding a waypoint in
// plan_waypoint_add.js. Needs common.js (fetchJson, addOpenStreetMapTiles, textElement),
// openDayPage from plan_actions.js, keptMapView and showsNewDay from plan_map_view.js (not on
// every page) and waypointAddView and placeWaypoint from
// plan_waypoint_add.js.
"use strict";

const PLAN_DEFAULT_CENTER = [52.2, 5.3]; // the Netherlands, while the plan has no routes
const PLAN_DEFAULT_ZOOM = 7;
const PLAN_FIT_PADDING_PX = [30, 30];
const PLAN_ROUTE_WEIGHT = 4;
const PLAN_ROUTE_OPACITY = 0.85;
// A white edge under every day: the line stands out against the tiles in any colour, and where
// two days meet the edge shows where one ends.
const PLAN_ROUTE_EDGE = {
  color: "#ffffff", weight: PLAN_ROUTE_WEIGHT + 3, opacity: 0.9, interactive: false, className: "plan-day-edge",
};
const PLAN_COORDINATE_DECIMALS = 6; // about 10 cm
const WAYPOINT_ZOOM = 15;
const ICON_SIZE_PX = 28;
// Workouts that rode the plan: dark dashes over the coloured days, so both stay visible.
const RIDDEN_STYLE = { color: "#1f2933", weight: 3, opacity: 0.9, dashArray: "6 6", interactive: false };
// The other days on the page of a day: grey, under the nearby workouts (350) and the day (400).
const OTHER_DAYS_PANE = "otherDays";
const OTHER_DAYS_PANE_Z_INDEX = 340;
// Thin and light, so they stand apart from the previous route, which is wide and dark.
const OTHER_DAY_STYLE = { color: "#9aa5b1", weight: 3, opacity: 0.6, pane: OTHER_DAYS_PANE };
const OTHER_DAY_HOVER = { color: "#5f6b7a", opacity: 1 };
// The day's route before its last save, or in the route editor the saved route, under the day:
// a wide, soft band, solid because dashes and dots are the workouts that rode the plan. Where
// it runs with the day it is a shadow around it; where it went elsewhere it stands apart from
// the day's line in any colour, also from asphalt in the surface colours.
const SAVED_ROUTE_PANE = "savedRoute"; // switched on and off apart (plan_route_layers.js)
const SAVED_ROUTE_PANE_Z_INDEX = 360;
const PREVIOUS_ROUTE_STYLE = { color: "#52606d", weight: 14, opacity: 0.25, lineCap: "butt", pane: SAVED_ROUTE_PANE };
// Workouts added by hand: dotted instead of dashed, so they stand apart from those found.
const ADDED_STYLE = { dashArray: "1 7", lineCap: "round" };
// routeLayers and previousLine: what the route editor draws anew after a step (plan_editor_live.js).
const planView = {
  planId: null, dayId: null, map: null, days: [], waypoints: [], dayLines: new Map(), markers: new Map(),
  routeLayers: [], previousLine: null, keptView: null,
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

function dayLabel(day) {
  // "Dag 2: door het bos" already says which day it is; another name gets its number: "2. Bos".
  // An inspiration route has no number (inspiration_page.js).
  if (!day.number) {
    return day.name;
  }
  const ownNumber = new RegExp(`^dag\\s*${day.number}\\b`, "i");
  return ownNumber.test(day.name) ? day.name : `${day.number}. ${day.name}`;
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

function dayEdge(day) {
  // In the route editor the concept gets an edge in its day colour (plan_editor_live.js).
  return typeof conceptEdge === "function" ? conceptEdge(day) : L.polyline(day.coordinates, PLAN_ROUTE_EDGE);
}

function drawDays(days) {
  for (const day of days) {
    const style = {
      color: day.color, weight: PLAN_ROUTE_WEIGHT, opacity: PLAN_ROUTE_OPACITY, className: "plan-day-line",
    };
    const edge = dayEdge(day).addTo(planView.map);
    const line = L.polyline(day.coordinates, style);
    line.bindPopup(popupContent([["strong", dayLabel(day)], ["div", day.distance]]));
    line.addTo(planView.map);
    planView.dayLines.set(String(day.id), line);
    planView.routeLayers.push(edge, line, addRouteActions(day));
  }
}

function onOtherDayClick(day, event) {
  // In a map mode or the route editor (plan_editor.js) a grey day is just a place on the map;
  // otherwise it opens that day's page.
  if (typeof waypointAddView !== "undefined" && waypointAddView.on) {
    placeWaypoint(event.latlng);
  } else if (typeof streetView !== "undefined" && streetView.on) {
    openStreetView(day, event.latlng); // plan_street_view.js
  } else if (typeof editorView !== "undefined") {
    onEditorTap(event.latlng);
  } else if (typeof drawView !== "undefined") {
    onDrawTap(event.latlng); // drawing a new day (plan_draw.js)
  } else {
    openDayPage(day);
  }
}

function drawOtherDays(days) {
  if (days.length === 0) {
    return;
  }
  planView.map.createPane(OTHER_DAYS_PANE).style.zIndex = OTHER_DAYS_PANE_Z_INDEX;
  for (const day of days) {
    const line = L.polyline(day.coordinates, { ...OTHER_DAY_STYLE, bubblingMouseEvents: false });
    line.bindTooltip(textElement(`${dayLabel(day)} · ${day.distance}`), { sticky: true });
    line.on("mouseover", () => line.setStyle(OTHER_DAY_HOVER));
    line.on("mouseout", () => line.setStyle(OTHER_DAY_STYLE));
    line.on("click", (event) => onOtherDayClick(day, event));
    line.addTo(planView.map);
  }
}

function drawPreviousRoute(coordinates, dataset) {
  // Only the page of a day that was changed has one; a tap on it counts as a tap on the map.
  if (!planView.map.getPane(SAVED_ROUTE_PANE)) {
    planView.map.createPane(SAVED_ROUTE_PANE).style.zIndex = SAVED_ROUTE_PANE_Z_INDEX;
  }
  if (coordinates) {
    planView.previousLine = L.polyline(coordinates, PREVIOUS_ROUTE_STYLE).addTo(planView.map);
    const name = dataset.editorUrl ? "Opgeslagen route" : "Vorige versie van de route";
    planView.previousLine.bindTooltip(textElement(name), { sticky: true });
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
    // riseOnHover: of waypoints close together, the one under the pointer comes on top.
    const options = { icon: symbolIcon(point.symbol), title: point.name, riseOnHover: true };
    const marker = L.marker([point.lat, point.lon], options);
    marker.bindPopup(popupContent([["strong", point.name], ["div", point.label], ["p", point.note]]));
    marker.addTo(planView.map);
    planView.markers.set(String(point.id), marker);
  }
}

function fitPlan() {
  // The page of a day fits the day; its waypoints elsewhere on the trip stay out of view. Not
  // animated: while Leaflet zooms it ignores a new view, such as the one kept (plan_map_view.js).
  const markers = planView.dayId ? [] : [...planView.markers.values()];
  const layers = [...planView.dayLines.values(), ...markers];
  if (layers.length > 0) {
    const options = { padding: PLAN_FIT_PADDING_PX, animate: false };
    planView.map.fitBounds(L.featureGroup(layers).getBounds(), options);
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
  // Also used to keep a plan offline (plan_offline.js): the same URL finds the kept copy. The
  // route editor has its own (data-map-url).
  if (dataset.mapUrl) {
    return dataset.mapUrl;
  }
  const ridden = encodeURIComponent(dataset.riddenIds || "");
  const oneDay = dataset.dayId ? `&day=${encodeURIComponent(dataset.dayId)}` : "";
  return `/api/plans/${planId}/map?ridden=${ridden}${oneDay}`;
}

async function loadPlan(planId, dataset) {
  const data = await fetchJson(planMapUrl(planId, dataset));
  planView.data = data; // also for the switches of the routes (plan_route_layers.js)
  planView.days = data.days;
  planView.waypoints = data.waypoints;
  planView.legs = data.legs || []; // the route editor's legs and support points (plan_legs.js)
  planView.anchors = data.anchors || [];
  drawOtherDays(data.other_days);
  drawPreviousRoute(data.previous_route, dataset);
  drawDays(data.days);
  drawRidden(data.ridden, dataset.addedIds);
  drawWaypoints(data.waypoints);
  if (!planView.keptView || showsNewDay(planView.keptView)) {
    fitPlan();
  }
  document.dispatchEvent(new Event("plan-map-loaded")); // some of these set the view too
  document.dispatchEvent(new Event("plan-map-ready"));
}

function startPlanMap(element) {
  // At the view kept from the page before (plan_map_view.js), with the map at once. Without
  // one, the map waits until the routes say where to look: it would first show the whole
  // country and then jump. Without zoom and fade animations for people who ask for less motion.
  const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const motion = { zoomAnimation: !still, fadeAnimation: !still, markerZoomAnimation: !still };
  const view = typeof keptMapView === "undefined" ? null : keptMapView();
  planView.keptView = view;
  planView.map = L.map(element, motion);
  if (view) {
    planView.map.setView([view.lat, view.lng], view.zoom);
    addOpenStreetMapTiles(planView.map);
  } else {
    planView.map.setView(PLAN_DEFAULT_CENTER, PLAN_DEFAULT_ZOOM);
    document.addEventListener("plan-map-ready", () => addOpenStreetMapTiles(planView.map), { once: true });
  }
}

function initPlanMap() {
  const element = document.getElementById("plan-map");
  if (!element) {
    return;
  }
  planView.planId = element.dataset.planId;
  planView.dayId = element.dataset.dayId || null;
  startPlanMap(element);
  connectListLinks();
  loadPlan(planView.planId, element.dataset).catch((error) => {
    console.error(error);
    element.replaceChildren(textElement("De kaart kon niet laden."));
  });
}

document.addEventListener("DOMContentLoaded", initPlanMap);
