// Planning pages, Street View: with "Street View" switched on, a tap anywhere on the map opens
// Google Maps in Street View there. A tap on a route snaps to the nearest place on the line and
// looks the way the day runs. It opens in a new tab (or the Google Maps app on a phone); Move
// itself sends nothing to Google. Off, a tap does what it did (plan_actions.js). One map mode
// at a time: the event "plan-map-mode" names the mode switched on (plan_waypoint_add.js,
// plan_split.js, and in the route editor a tool, plan_editor.js).
// Uses planView from plan_map.js, closestSegment from plan_geometry.js and mapSwitch from
// map_switch.js.
"use strict";

const STREET_VIEW_MODE = "street-view";
// Google Maps URLs, "Street View panorama" (developers.google.com/maps/documentation/urls).
const STREET_VIEW_URL = "https://www.google.com/maps/@";
const STREET_VIEW_DECIMALS = 6; // about 0.1 m
const DEGREES_PER_TURN = 360;
const streetView = { on: false, checkbox: null };

function radians(degrees) {
  return (degrees * Math.PI) / (DEGREES_PER_TURN / 2);
}

function bearingDegrees(from, to) {
  // Initial great-circle bearing, 0-360 clockwise from north (Veness, "Calculate distance,
  // bearing and more between latitude/longitude points", movable-type.co.uk).
  const [lat1, lat2] = [radians(from.lat), radians(to.lat)];
  const deltaLon = radians(to.lng - from.lng);
  const y = Math.sin(deltaLon) * Math.cos(lat2);
  const x =
    Math.cos(lat1) * Math.sin(lat2) - Math.sin(lat1) * Math.cos(lat2) * Math.cos(deltaLon);
  const degrees = (Math.atan2(y, x) * DEGREES_PER_TURN) / (2 * Math.PI);
  return (degrees + DEGREES_PER_TURN) % DEGREES_PER_TURN;
}

function routeHeading(day, index) {
  // The way the day runs from its point index on; null where the line does not move.
  const from = L.latLng(day.coordinates[index]);
  for (let next = index + 1; next < day.coordinates.length; next++) {
    const to = L.latLng(day.coordinates[next]);
    if (!from.equals(to)) {
      return bearingDegrees(from, to);
    }
  }
  return null;
}

function streetViewUrl(latlng, heading) {
  const params = new URLSearchParams({ api: "1", map_action: "pano" });
  const lat = latlng.lat.toFixed(STREET_VIEW_DECIMALS);
  params.set("viewpoint", `${lat},${latlng.lng.toFixed(STREET_VIEW_DECIMALS)}`);
  if (heading !== null) {
    params.set("heading", String(Math.round(heading)));
  }
  return `${STREET_VIEW_URL}?${params}`;
}

function openStreetViewHere(latlng, heading = null) {
  window.open(streetViewUrl(latlng, heading), "_blank", "noopener");
}

function openStreetView(day, latlng) {
  // From a tap on a route (plan_actions.js, plan_map.js) while Street View is on.
  const segment = closestSegment(day, latlng);
  const place = planView.map.unproject(segment.place, ROUTE_PROJECT_ZOOM);
  openStreetViewHere(place, routeHeading(day, segment.index));
}

function setStreetViewMode(on) {
  streetView.on = on;
  streetView.checkbox.checked = on;
  planView.map.getContainer().classList.toggle("street-view-mode", on);
  if (on) {
    document.dispatchEvent(new CustomEvent("plan-map-mode", { detail: STREET_VIEW_MODE }));
  }
}

function streetViewControl() {
  const control = L.control({ position: "topright" });
  control.onAdd = () => {
    const hint = "Tik op de kaart om Street View te openen";
    const options = { className: "street-view-control", icon: "🚶", name: "Street View", hint };
    const { box, checkbox } = mapSwitch(options);
    streetView.checkbox = checkbox;
    checkbox.addEventListener("change", () => setStreetViewMode(checkbox.checked));
    return box;
  };
  return control;
}

function initStreetView() {
  // Only on a map with routes; for everyone who sees the plan, also without editing rights.
  if (planView.days.length === 0) {
    return;
  }
  streetViewControl().addTo(planView.map);
  // A tap beside the routes: a tap on a route stops in plan_actions.js, which snaps it.
  planView.map.on("click", (event) => streetView.on && openStreetViewHere(event.latlng));
  document.addEventListener("plan-map-mode", (event) => {
    if (event.detail !== STREET_VIEW_MODE && streetView.on) {
      setStreetViewMode(false);
    }
  });
}

document.addEventListener("plan-map-loaded", initStreetView);
