// Planning pages, adding a waypoint: with "Waypoint toevoegen" switched on, a tap on the map (on
// a route: the nearest place on its line) puts a ➕ there with a small form on the map for kind
// and name; the ➕ can be dragged. Off, a tap on the map does nothing, so touching the map on a
// phone never starts a waypoint. The form under the map (_plan_waypoint_new.html) keeps the same
// place: it is the one sent, so a note typed there comes along, and it shows refused fields.
// Sent from the map, the page comes back at the map with the same view (plan_map_view.js),
// with the mode off. Only one map mode is on at a time: an event "plan-map-mode" names
// the mode switched on.
// Uses planView, symbolIcon and PLAN_COORDINATE_DECIMALS from plan_map.js, rememberMapView from
// plan_map_view.js, actionButton from plan_actions.js, textElement from common.js and mapSwitch
// from map_switch.js.
"use strict";

const WAYPOINT_MODE = "waypoint";
const WAYPOINT_POPUP_MARGIN_PX = 6;
const WAYPOINT_CHOSEN_TEXT = "Plek gekozen. Vul een naam in en voeg het waypoint toe.";
// With a mouse the name field gets the focus; on a touch screen that would open the keyboard.
const FINE_POINTER = window.matchMedia("(pointer: fine)");
// On a phone the form does not fit below the switches: it goes to the top of the map, and the
// switches and the hint step aside while it is open (style.css, .waypoint-form-open).
const NARROW_MAP = window.matchMedia("(max-width: 640px)");
const waypointAddView = { on: false, checkbox: null, marker: null, nameField: null, hint: "" };

function waypointFormField(selector) {
  return document.querySelector(`#waypoint-form ${selector}`);
}

function setChosenPlace(latlng) {
  waypointFormField("#waypoint-lat").value = latlng.lat.toFixed(PLAN_COORDINATE_DECIMALS);
  waypointFormField("#waypoint-lon").value = latlng.lng.toFixed(PLAN_COORDINATE_DECIMALS);
  waypointFormField("#waypoint-hint").textContent = WAYPOINT_CHOSEN_TEXT;
  document.getElementById("waypoint-new").open = true; // the note can be typed there
}

function labelled(text, field) {
  const label = document.createElement("label");
  label.append(textElement(text), field);
  return label;
}

function popupFields() {
  const kind = waypointFormField("select[name=category]").cloneNode(true);
  kind.removeAttribute("name");
  kind.value = waypointFormField("select[name=category]").value;
  const name = document.createElement("input");
  name.maxLength = waypointFormField("#waypoint-name").maxLength;
  name.required = true;
  name.value = waypointFormField("#waypoint-name").value;
  return { kind, name };
}

function sendFromPopup(event, fields) {
  // The form under the map is sent: it has the place, the note and the CSRF token.
  event.preventDefault();
  const form = document.getElementById("waypoint-form");
  waypointFormField("select[name=category]").value = fields.kind.value;
  waypointFormField("#waypoint-name").value = fields.name.value;
  const back = document.createElement("input");
  Object.assign(back, { type: "hidden", name: "back", value: "map" });
  form.appendChild(back);
  rememberMapView();
  form.requestSubmit();
}

function waypointPopupForm() {
  const form = document.createElement("form");
  form.className = "waypoint-popup";
  const fields = popupFields();
  const add = document.createElement("button");
  add.type = "submit";
  add.textContent = "Toevoegen";
  const cancel = actionButton("Annuleren", removeNewPlace, "secondary");
  const actions = document.createElement("div");
  actions.className = "popup-actions";
  actions.append(add, cancel);
  form.append(labelled("Soort", fields.kind), labelled("Naam", fields.name), actions);
  form.addEventListener("submit", (event) => sendFromPopup(event, fields));
  waypointAddView.nameField = fields.name;
  return form;
}

function showNewPlace(latlng) {
  if (waypointAddView.marker) {
    waypointAddView.marker.setLatLng(latlng);
    return;
  }
  const icon = symbolIcon("➕", "waypoint-new");
  waypointAddView.marker = L.marker(latlng, { icon, draggable: true }).addTo(planView.map);
  waypointAddView.marker.bindPopup(waypointPopupForm(), { closeOnClick: false });
  const mapClasses = planView.map.getContainer().classList;
  waypointAddView.marker.on("popupopen", () => mapClasses.add("waypoint-form-open"));
  waypointAddView.marker.on("popupclose", () => mapClasses.remove("waypoint-form-open"));
  waypointAddView.marker.on("dragend", () => {
    setChosenPlace(waypointAddView.marker.getLatLng());
    openWaypointPopup();
  });
}

function popupTopPadding() {
  // Below the switches in the top right corner, which lie over popups; on a phone at the top.
  if (NARROW_MAP.matches) {
    return WAYPOINT_POPUP_MARGIN_PX;
  }
  const map = planView.map.getContainer();
  const switches = map.querySelector(".leaflet-top.leaflet-right").getBoundingClientRect();
  return switches.bottom - map.getBoundingClientRect().top + WAYPOINT_POPUP_MARGIN_PX;
}

function openWaypointPopup() {
  // The map moves so the form is in view.
  const top = popupTopPadding();
  const popup = waypointAddView.marker.getPopup();
  popup.options.autoPanPaddingTopLeft = [WAYPOINT_POPUP_MARGIN_PX, top];
  waypointAddView.marker.openPopup();
}

function placeWaypoint(latlng) {
  // From a tap on the map or on a route (plan_actions.js, plan_map.js).
  showNewPlace(latlng);
  setChosenPlace(latlng);
  openWaypointPopup();
  if (FINE_POINTER.matches) {
    waypointAddView.nameField.focus();
  }
}

function removeNewPlace() {
  if (waypointAddView.marker) {
    waypointAddView.marker.remove();
    waypointAddView.marker = null;
  }
  waypointFormField("#waypoint-lat").value = "";
  waypointFormField("#waypoint-lon").value = "";
  waypointFormField("#waypoint-hint").textContent = waypointAddView.hint;
}

function onMapTap(event) {
  placeWaypoint(event.latlng);
}

function setWaypointMode(on) {
  waypointAddView.on = on;
  waypointAddView.checkbox.checked = on;
  planView.map.getContainer().classList.toggle("waypoint-mode", on);
  planView.map[on ? "on" : "off"]("click", onMapTap);
  if (on) {
    document.dispatchEvent(new CustomEvent("plan-map-mode", { detail: WAYPOINT_MODE }));
  } else {
    removeNewPlace();
  }
}

function waypointControl() {
  const control = L.control({ position: "topright" });
  control.onAdd = () => {
    const hint = "Tik op de kaart of op een route";
    const options = { className: "waypoint-control", icon: "➕", name: "Waypoint toevoegen", hint };
    const { box, checkbox } = mapSwitch(options);
    waypointAddView.checkbox = checkbox;
    waypointAddView.checkbox.addEventListener("change", () => setWaypointMode(waypointAddView.checkbox.checked));
    return box;
  };
  return control;
}

function restoreChosenPlace() {
  // After a refused form the chosen place comes back from the server, with the mode off.
  const lat = parseFloat(waypointFormField("#waypoint-lat").value);
  const lon = parseFloat(waypointFormField("#waypoint-lon").value);
  if (Number.isFinite(lat) && Number.isFinite(lon)) {
    showNewPlace(L.latLng(lat, lon));
    waypointFormField("#waypoint-hint").textContent = WAYPOINT_CHOSEN_TEXT;
  }
}

function initWaypointAdd() {
  // Only for people who may add waypoints: the form is on the page.
  if (!document.getElementById("waypoint-form")) {
    return;
  }
  waypointAddView.hint = waypointFormField("#waypoint-hint").textContent;
  waypointControl().addTo(planView.map);
  document.addEventListener("plan-map-mode", (event) => {
    if (event.detail !== WAYPOINT_MODE && waypointAddView.on) {
      setWaypointMode(false);
    }
  });
  restoreChosenPlace();
}

document.addEventListener("plan-map-loaded", initWaypointAdd);
