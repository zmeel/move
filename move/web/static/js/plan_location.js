// Planning pages, "Waar ben ik?": a button on the map follows your location (GPS, also without
// a connection) and says where you are on the plan: which day is nearest, the kilometres done
// and still to go on that day, how far off the route you are, and the next waypoint ahead.
// The first fix centres the map; after that the map stays where you put it.
// Uses planView from plan_map.js and placeOnRoute and ROUTE_METRES_PER_KM from plan_geometry.js.
"use strict";

const LOCATION_PANE = "myLocation";
const LOCATION_PANE_Z_INDEX = 640; // over waypoint icons (600), under tooltips (650)
const LOCATION_ZOOM = 14;
const LOCATION_DOT = {
  radius: 7, color: "#ffffff", weight: 3, fillColor: "#1a73e8", fillOpacity: 1,
  interactive: false, pane: LOCATION_PANE,
};
const LOCATION_ACCURACY = { color: "#1a73e8", weight: 1, opacity: 0.4, fillOpacity: 0.1, interactive: false };
const GEOLOCATION_OPTIONS = { enableHighAccuracy: true, maximumAge: 10000, timeout: 30000 };
const OFF_ROUTE_M = 150; // further away than this: say how far off the route
const WAYPOINT_NEAR_ROUTE_M = 500; // a waypoint this close to the route lies "on" it
const LOCATION_KM = new Intl.NumberFormat("nl-NL", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
// The codes of GeolocationPositionError, named here so the page also loads where that is missing.
const POSITION_PERMISSION_DENIED = 1;
const POSITION_UNAVAILABLE = 2;
const POSITION_TIMEOUT = 3;
const LOCATION_ERRORS = {
  [POSITION_PERMISSION_DENIED]: "Geen toestemming voor je locatie. Sta locatie toe voor deze site (iPhone: Instellingen › Privacy › Locatievoorzieningen › Safari).",
  [POSITION_UNAVAILABLE]: "Je locatie is niet te bepalen. Probeer het buiten nog eens.",
  [POSITION_TIMEOUT]: "Het duurde te lang om je locatie te bepalen. Probeer het nog eens.",
};
const locationView = { watchId: null, dot: null, circle: null, panel: null, button: null, centred: false };

function nearestDay(latlng) {
  // The day whose route passes closest, with the place on it and the distance to it.
  let best = null;
  for (const day of planView.days) {
    const place = placeOnRoute(day, latlng);
    const offRouteM = place.latlng.distanceTo(latlng);
    if (!best || offRouteM < best.offRouteM) {
      best = { day, place, offRouteM };
    }
  }
  return best;
}

function waypointStops(day) {
  // Per day, worked out once: the waypoints near its route and how far along the route they are.
  if (!day.waypointStops) {
    day.waypointStops = planView.waypoints
      .map((waypoint) => ({ waypoint, point: L.latLng(waypoint.lat, waypoint.lon) }))
      .map(({ waypoint, point }) => ({ waypoint, point, place: placeOnRoute(day, point) }))
      .filter(({ point, place }) => place.latlng.distanceTo(point) <= WAYPOINT_NEAR_ROUTE_M)
      .sort((a, b) => a.place.beforeKm - b.place.beforeKm);
  }
  return day.waypointStops;
}

function nextWaypoint(day, place) {
  return waypointStops(day).find((stop) => stop.place.beforeKm > place.beforeKm) || null;
}

function distanceText(metres) {
  return metres < ROUTE_METRES_PER_KM ? `${Math.round(metres)} m` : `${LOCATION_KM.format(metres / ROUTE_METRES_PER_KM)} km`;
}

function whereText(found, accuracyM) {
  // The lines of the panel, as plain text.
  const { day, place, offRouteM } = found;
  const lines = [
    `📍 ${day.number}. ${day.name}`,
    `${LOCATION_KM.format(place.beforeKm)} km gedaan · nog ${LOCATION_KM.format(place.afterKm)} km`,
  ];
  if (offRouteM > OFF_ROUTE_M) {
    lines.push(`${distanceText(offRouteM)} naast de route`);
  }
  const next = nextWaypoint(day, place);
  if (next) {
    const ahead = (next.place.beforeKm - place.beforeKm) * ROUTE_METRES_PER_KM;
    lines.push(`Volgende: ${next.waypoint.symbol} ${next.waypoint.name} over ${distanceText(ahead)}`);
  }
  lines.push(`Nauwkeurig tot ± ${Math.round(accuracyM)} m`);
  return lines;
}

function showLines(lines, isError = false) {
  const panel = locationView.panel;
  panel.replaceChildren(...lines.map((line) => {
    const row = document.createElement("div");
    row.textContent = line;
    return row;
  }));
  panel.classList.toggle("location-error", isError);
  panel.hidden = lines.length === 0;
}

function drawPosition(latlng, accuracyM) {
  if (!locationView.dot) {
    locationView.circle = L.circle(latlng, { ...LOCATION_ACCURACY, radius: accuracyM }).addTo(planView.map);
    locationView.dot = L.circleMarker(latlng, LOCATION_DOT).addTo(planView.map);
  }
  locationView.dot.setLatLng(latlng);
  locationView.circle.setLatLng(latlng).setRadius(accuracyM);
  if (!locationView.centred) {
    locationView.centred = true;
    planView.map.setView(latlng, Math.max(planView.map.getZoom(), LOCATION_ZOOM));
  }
}

function onPosition(position) {
  const latlng = L.latLng(position.coords.latitude, position.coords.longitude);
  drawPosition(latlng, position.coords.accuracy);
  const found = planView.days.length > 0 ? nearestDay(latlng) : null;
  showLines(found ? whereText(found, position.coords.accuracy) : ["📍 Deze planning heeft nog geen routes."]);
}

function onPositionError(error) {
  showLines([LOCATION_ERRORS[error.code] || "Je locatie is niet te bepalen."], true);
  if (error.code === POSITION_PERMISSION_DENIED) {
    stopLocating();
  }
}

function startLocating() {
  if (!window.isSecureContext || !("geolocation" in navigator)) {
    showLines(["Je locatie werkt alleen via https."], true);
    return;
  }
  showLines(["📍 Locatie zoeken…"]);
  locationView.button.classList.add("active");
  locationView.centred = false;
  locationView.watchId = navigator.geolocation.watchPosition(onPosition, onPositionError, GEOLOCATION_OPTIONS);
}

function stopLocating() {
  if (locationView.watchId !== null) {
    navigator.geolocation.clearWatch(locationView.watchId);
    locationView.watchId = null;
  }
  locationView.dot?.remove();
  locationView.circle?.remove();
  locationView.dot = locationView.circle = null;
  locationView.button.classList.remove("active");
}

function toggleLocating() {
  if (locationView.watchId === null) {
    startLocating();
  } else {
    stopLocating();
    showLines([]);
  }
}

function locationControl() {
  const control = L.control({ position: "topleft" });
  control.onAdd = () => {
    const box = L.DomUtil.create("div", "leaflet-bar location-control");
    locationView.button = document.createElement("button");
    locationView.button.type = "button";
    locationView.button.title = "Waar ben ik?";
    locationView.button.setAttribute("aria-label", "Waar ben ik?");
    locationView.button.textContent = "📍";
    locationView.button.addEventListener("click", toggleLocating);
    box.appendChild(locationView.button);
    L.DomEvent.disableClickPropagation(box);
    return box;
  };
  return control;
}

function locationPanel() {
  const control = L.control({ position: "bottomleft" });
  control.onAdd = () => {
    locationView.panel = L.DomUtil.create("div", "location-panel");
    locationView.panel.setAttribute("role", "status");
    locationView.panel.hidden = true;
    L.DomEvent.disableClickPropagation(locationView.panel);
    return locationView.panel;
  };
  return control;
}

function initPlanLocation() {
  const pane = planView.map.createPane(LOCATION_PANE);
  pane.style.zIndex = LOCATION_PANE_Z_INDEX;
  pane.style.pointerEvents = "none";
  locationControl().addTo(planView.map);
  locationPanel().addTo(planView.map);
}

document.addEventListener("plan-map-loaded", initPlanLocation);
