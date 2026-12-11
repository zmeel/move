// Plan page, split mode: with "Route splitsen" switched on, a click on a route asks to cut that
// day in two at the nearest place on its line, and hovering shows the kilometres before and
// after that place. Off, a click opens the page of the day (plan_actions.js). After a split the
// page comes back with split mode on and the same view (sessionStorage, read once). Near a
// waypoint the split snaps to it (plan_split_waypoints.js).
// Uses planView and popupContent from plan_map.js, placeOnRoute from
// plan_geometry.js, postForm and actionButton from plan_actions.js, and textElement from
// common.js.
"use strict";

const SPLIT_STORAGE_PREFIX = "move.split."; // + plan id
// The split place gets its own pane over the waypoint icons (600) and the tooltip that follows
// the pointer (650), under popups (700): it stays visible however close they come.
const SPLIT_PANE = "splitPlace";
const SPLIT_PANE_Z_INDEX = 660;
const SPLIT_MARKER_STYLE = {
  radius: 6, color: "#1f2933", weight: 2, fillColor: "#ffffff", fillOpacity: 1,
  interactive: false, pane: SPLIT_PANE,
};
const SPLIT_SNAPPED_STYLE = { ...SPLIT_MARKER_STYLE, radius: 9, fillColor: "#ff9f00" }; // at a waypoint
const SPLIT_MODE = "split"; // in the event "plan-map-mode" (plan_waypoint_add.js)
const SPLIT_KM_FORMAT = new Intl.NumberFormat("nl-NL", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const splitView = { on: false, checkbox: null, marker: null };

function splitLabel(day, place) {
  const before = SPLIT_KM_FORMAT.format(place.beforeKm);
  const label = `${day.number}. ${day.name}: ${before} km | ${SPLIT_KM_FORMAT.format(place.afterKm)} km`;
  return place.waypoint ? `${label} · bij ${place.waypoint.symbol} ${place.waypoint.name}` : label;
}

function splitQuestion(day, place) {
  const where = `${SPLIT_KM_FORMAT.format(place.beforeKm)} km`;
  if (place.waypoint) {
    return `Dag ${day.number} splitsen bij ${place.waypoint.name} (${where})?`;
  }
  return `Dag ${day.number} splitsen bij ${where}?`;
}

function showSplitPlace(day, hitLine, latlng) {
  // In split mode the tooltip shows where the cut would be; otherwise the day's own name.
  if (!splitView.on) {
    hitLine.setTooltipContent(textElement(`${day.number}. ${day.name} · ${day.distance}`));
    return;
  }
  const place = nearestSplitPlace(day, latlng);
  if (!splitView.marker) {
    splitView.marker = L.circleMarker(place.latlng, SPLIT_MARKER_STYLE).addTo(planView.map);
  }
  splitView.marker.setLatLng(place.latlng);
  splitView.marker.setStyle(place.waypoint ? SPLIT_SNAPPED_STYLE : SPLIT_MARKER_STYLE);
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

function askSplit(day, place) {
  // place: from placeOnRoute or nearestSplitPlace; the form gets its point on the line.
  const box = popupContent([["strong", splitQuestion(day, place)], ["div", splitLabel(day, place)]]);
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
  // Switching it on switches adding a waypoint off: one map mode at a time.
  splitView.on = on;
  splitView.checkbox.checked = on;
  planView.map.getContainer().classList.toggle("split-mode", on);
  if (on) {
    document.dispatchEvent(new CustomEvent("plan-map-mode", { detail: SPLIT_MODE }));
  } else {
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
  const pane = planView.map.createPane(SPLIT_PANE);
  pane.style.zIndex = SPLIT_PANE_Z_INDEX;
  pane.style.pointerEvents = "none"; // a click goes through to the waypoint below
  splitControl().addTo(planView.map);
  document.addEventListener("plan-map-mode", (event) => {
    if (event.detail !== SPLIT_MODE && splitView.on) {
      setSplitMode(false);
    }
  });
  restoreSplitView();
}

document.addEventListener("plan-map-loaded", initPlanSplit);
