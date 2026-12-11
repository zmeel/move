// Plan page, split mode: with "Route splitsen" switched on, a click on a route asks to cut that
// day in two at the nearest place on its line, and hovering shows the kilometres before and
// after that place. Off, a click opens the page of the day (plan_actions.js). After a split the
// page comes back with split mode on and the same view (sessionStorage, read once).
// Uses planView, popupContent and chooseWaypointPlace from plan_map.js, postForm and actionButton from
// plan_actions.js, and textElement from common.js.
"use strict";

const SPLIT_STORAGE_PREFIX = "move.split."; // + plan id
const SPLIT_MARKER_STYLE = {
  radius: 6, color: "#1f2933", weight: 2, fillColor: "#ffffff", fillOpacity: 1, interactive: false,
};
const SPLIT_METRES_PER_KM = 1000;
const SPLIT_KM_FORMAT = new Intl.NumberFormat("nl-NL", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const splitView = { on: false, checkbox: null, marker: null };

function cumulativeMetres(day) {
  // Metres from the start of the day to each point of its line, worked out once per day.
  if (!day.cumulative_m) {
    day.cumulative_m = [0];
    for (let i = 1; i < day.coordinates.length; i++) {
      const step = L.latLng(day.coordinates[i - 1]).distanceTo(day.coordinates[i]);
      day.cumulative_m.push(day.cumulative_m[i - 1] + step);
    }
  }
  return day.cumulative_m;
}

function closestSegment(day, point) {
  // The segment of the day's line closest to a point on the screen, and the place on it.
  const map = planView.map;
  let best = { index: 0, place: null, distance: Infinity };
  for (let i = 1; i < day.coordinates.length; i++) {
    const a = map.latLngToLayerPoint(day.coordinates[i - 1]);
    const b = map.latLngToLayerPoint(day.coordinates[i]);
    const place = L.LineUtil.closestPointOnSegment(point, a, b);
    const distance = place.distanceTo(point);
    if (distance < best.distance) {
      best = { index: i - 1, place, distance };
    }
  }
  return best;
}

function splitPlace(day, latlng) {
  // Where a split at latlng would cut the day: the place on the line and km before and after.
  const segment = closestSegment(day, planView.map.latLngToLayerPoint(latlng));
  const place = planView.map.layerPointToLatLng(segment.place);
  const cumulative = cumulativeMetres(day);
  const along = cumulative[segment.index] + place.distanceTo(day.coordinates[segment.index]);
  const total = cumulative[cumulative.length - 1] || 1;
  const beforeKm = (day.distance_m * along) / total / SPLIT_METRES_PER_KM;
  return { latlng: place, beforeKm, afterKm: day.distance_m / SPLIT_METRES_PER_KM - beforeKm };
}

function splitLabel(day, place) {
  const before = SPLIT_KM_FORMAT.format(place.beforeKm);
  return `${day.number}. ${day.name}: ${before} km | ${SPLIT_KM_FORMAT.format(place.afterKm)} km`;
}

function showSplitPlace(day, hitLine, latlng) {
  // In split mode the tooltip shows where the cut would be; otherwise the day's own name.
  if (!splitView.on) {
    hitLine.setTooltipContent(textElement(`${day.number}. ${day.name} · ${day.distance}`));
    return;
  }
  const place = splitPlace(day, latlng);
  if (!splitView.marker) {
    splitView.marker = L.circleMarker(place.latlng, SPLIT_MARKER_STYLE).addTo(planView.map);
  }
  splitView.marker.setLatLng(place.latlng);
  hitLine.setTooltipContent(textElement(splitLabel(day, place)));
}

function hideSplitPlace() {
  if (splitView.marker) {
    splitView.marker.remove();
    splitView.marker = null;
  }
}

function rememberView() {
  const center = planView.map.getCenter();
  const view = { lat: center.lat, lng: center.lng, zoom: planView.map.getZoom() };
  try {
    sessionStorage.setItem(SPLIT_STORAGE_PREFIX + planView.planId, JSON.stringify(view));
  } catch (error) {
    console.error(error); // without storage the page simply comes back at the plan's own view
  }
}

function askSplit(day, latlng) {
  const place = splitPlace(day, latlng);
  const question = `Dag ${day.number} splitsen bij ${SPLIT_KM_FORMAT.format(place.beforeKm)} km?`;
  const box = popupContent([["strong", question], ["div", splitLabel(day, place)]]);
  const split = () => {
    rememberView();
    const lat = place.latlng.lat.toFixed(PLAN_COORDINATE_DECIMALS);
    const lon = place.latlng.lng.toFixed(PLAN_COORDINATE_DECIMALS);
    postForm(`/plans/${planView.planId}/days/${day.id}/split`, { lat, lon });
  };
  const actions = document.createElement("div");
  actions.className = "popup-actions";
  const cancel = () => planView.map.closePopup();
  actions.append(actionButton("Splitsen", split), actionButton("Annuleren", cancel));
  box.appendChild(actions);
  L.popup().setLatLng(place.latlng).setContent(box).openOn(planView.map);
}

function setSplitMode(on) {
  // Split mode turns the map's own click (a new waypoint) off, so a near miss does nothing.
  splitView.on = on;
  splitView.checkbox.checked = on;
  planView.map.getContainer().classList.toggle("split-mode", on);
  const hasWaypointForm = document.getElementById("waypoint-form") !== null;
  if (hasWaypointForm) {
    planView.map[on ? "off" : "on"]("click", chooseWaypointPlace);
  }
  if (!on) {
    hideSplitPlace();
  }
  planView.map.closePopup();
}

function splitControl() {
  const control = L.control({ position: "topright" });
  control.onAdd = () => {
    const box = L.DomUtil.create("div", "leaflet-bar nearby-control split-control");
    const label = document.createElement("label");
    splitView.checkbox = document.createElement("input");
    splitView.checkbox.type = "checkbox";
    const hint = textElement("Klik op een route om de dag daar te splitsen");
    hint.className = "muted split-hint";
    label.append(splitView.checkbox, textElement("✂ Route splitsen"));
    box.append(label, hint);
    L.DomEvent.disableClickPropagation(box);
    splitView.checkbox.addEventListener("change", () => setSplitMode(splitView.checkbox.checked));
    return box;
  };
  return control;
}

function restoreSplitView() {
  // Back from a split: split mode on again, at the view the split was made in.
  const key = SPLIT_STORAGE_PREFIX + planView.planId;
  let view = null;
  try {
    view = JSON.parse(sessionStorage.getItem(key));
    sessionStorage.removeItem(key);
  } catch (error) {
    console.error(error);
  }
  if (view) {
    setSplitMode(true);
    planView.map.setView([view.lat, view.lng], view.zoom);
  }
}

function initPlanSplit() {
  // Only on the plan page (not the page of a day), once the map has its days.
  if (planView.dayId || planView.days.length === 0) {
    return;
  }
  splitControl().addTo(planView.map);
  restoreSplitView();
}

document.addEventListener("plan-map-loaded", initPlanSplit);
