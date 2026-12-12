// Page of a day: "✏ Route wijzigen" changes a stretch of the route. Tap the start and the end of
// the stretch on the route; a ✏ point appears between them. Drag it (or tap the map) to where
// the route should go: Move's server asks BRouter for the roads, and the new stretch shows
// dashed, with its length and climbing before and after. "Opslaan" stores it and the page comes
// back with the same view, the old route grey under the new one; the sidebar can undo it. Uses planView and symbolIcon from plan_map.js, placeOnRoute from
// plan_geometry.js, rememberMapView from plan_map_view.js, postForm and actionButton from
// plan_actions.js, kmText from plan_profile.js, textElement from common.js and mapSwitch from
// map_switch.js.
"use strict";

const REROUTE_MODE = "reroute";
const REROUTE_END_STYLE = { radius: 7, color: "#ffffff", weight: 2, fillColor: "#1f2933", fillOpacity: 1 };
const REROUTE_PREVIEW_STYLE = { color: "#1f2933", weight: 5, opacity: 0.9, dashArray: "8 6", interactive: false };
const KM_SHOWN_FACTOR = 10; // kmText shows one decimal
const REROUTE_FAILED = "De nieuwe route kon niet laden.";
// The map pans a popup clear of the hint bar at the top and the switches on the right.
const REROUTE_POPUP_OPTIONS = {
  closeButton: false, autoPanPaddingTopLeft: [10, 80], autoPanPaddingBottomRight: [56, 10],
};
const rerouteView = { on: false, checkbox: null, ends: [], via: null, preview: null, asked: 0 };

function placeText(latlng) {
  return `${latlng.lat.toFixed(PLAN_COORDINATE_DECIMALS)},${latlng.lng.toFixed(PLAN_COORDINATE_DECIMALS)}`;
}

function rerouteFields() {
  // The places, as the server reads them (plan_reroute_forms.py).
  const [start, end] = rerouteView.ends.map((marker) => placeText(marker.getLatLng()));
  return { start, end, via: placeText(rerouteView.via.getLatLng()) };
}

function clearReroute() {
  const layers = [...rerouteView.ends, rerouteView.via, rerouteView.preview].filter(Boolean);
  layers.forEach((layer) => layer.remove());
  rerouteView.ends = [];
  rerouteView.via = null;
  rerouteView.preview = null;
  rerouteView.asked += 1; // an answer still on its way is no longer wanted
}

function signedKm(metres) {
  // Rounded as kmText shows it first, so a tiny shortening reads "+0 km" and not "−0 km".
  const km = Math.round((metres / METRES_PER_KM) * KM_SHOWN_FACTOR) / KM_SHOWN_FACTOR;
  return `${km < 0 ? "−" : "+"}${kmText(Math.abs(km))}`;
}

function comparison(data) {
  const lines = [`Dit stuk: ${kmText(data.old_m / METRES_PER_KM)} → ${kmText(data.new_m / METRES_PER_KM)} (${signedKm(data.new_m - data.old_m)})`];
  if (data.old_ascent_m !== null && data.new_ascent_m !== null) {
    lines.push(`Klimmen: ${Math.round(data.old_ascent_m)} m → ${Math.round(data.new_ascent_m)} m`);
  }
  return lines.map((line) => ["div", line]);
}

function previewPopup(data) {
  const box = popupContent([["strong", "Nieuw stuk route"], ...comparison(data)]);
  const actions = document.createElement("div");
  actions.className = "popup-actions";
  const save = () => {
    rememberMapView(); // the page comes back where the change was made
    postForm(`/plans/${planView.planId}/days/${planView.dayId}/route`, rerouteFields());
  };
  actions.append(actionButton("Opslaan", save), actionButton("Annuleren", clearReroute));
  box.appendChild(actions);
  return box;
}

async function fetchPreview(url) {
  // Like fetchJson, but a refusal brings its reason (in Dutch) from the server.
  const response = await fetch(url, { credentials: "same-origin" });
  const data = await response.json().catch(() => ({ error: REROUTE_FAILED }));
  if (!response.ok) {
    throw new Error(data.error || REROUTE_FAILED);
  }
  return data;
}

function showViaPopup(content) {
  rerouteView.via.unbindPopup().bindPopup(content, REROUTE_POPUP_OPTIONS).openPopup();
}

function showPreview(data) {
  if (rerouteView.preview) {
    rerouteView.preview.remove();
  }
  rerouteView.preview = L.polyline(data.coordinates, REROUTE_PREVIEW_STYLE).addTo(planView.map);
  showViaPopup(previewPopup(data));
}

async function askPreview() {
  const asked = ++rerouteView.asked;
  const query = new URLSearchParams(rerouteFields());
  showViaPopup(textElement("Route zoeken…"));
  try {
    const data = await fetchPreview(`/api/plans/${planView.planId}/days/${planView.dayId}/reroute?${query}`);
    if (asked === rerouteView.asked) {
      showPreview(data);
    }
  } catch (error) {
    if (asked === rerouteView.asked) {
      showViaPopup(textElement(error.message));
    }
  }
}

function placeVia(latlng) {
  rerouteView.via = L.marker(latlng, { icon: symbolIcon("✏", "reroute-via"), draggable: true });
  rerouteView.via.on("dragend", askPreview);
  rerouteView.via.addTo(planView.map);
}

function placeEnd(latlng) {
  // Start and end lie on the route; the ✏ point starts between them, on the route too.
  const day = planView.days[0]; // the page of a day shows one day
  const place = placeOnRoute(day, latlng).latlng;
  rerouteView.ends.push(L.circleMarker(place, { ...REROUTE_END_STYLE, interactive: false }).addTo(planView.map));
  if (rerouteView.ends.length === 2) {
    const [start, end] = rerouteView.ends.map((marker) => marker.getLatLng());
    const middle = L.latLng((start.lat + end.lat) / 2, (start.lng + end.lng) / 2);
    placeVia(placeOnRoute(day, middle).latlng);
  }
}

function onRerouteTap(latlng) {
  // Also called for a tap on the route itself (plan_actions.js) or on another day (plan_map.js).
  if (rerouteView.ends.length < 2) {
    placeEnd(latlng);
  } else {
    rerouteView.via.setLatLng(latlng);
    askPreview();
  }
}

function onRerouteMapTap(event) {
  onRerouteTap(event.latlng);
}

function setRerouteMode(on) {
  rerouteView.on = on;
  rerouteView.checkbox.checked = on;
  planView.map.getContainer().classList.toggle("reroute-mode", on);
  planView.map[on ? "on" : "off"]("click", onRerouteMapTap);
  if (on) {
    document.dispatchEvent(new CustomEvent("plan-map-mode", { detail: REROUTE_MODE }));
  } else {
    clearReroute();
  }
}

function rerouteControl() {
  const control = L.control({ position: "topright" });
  control.onAdd = () => {
    const hint = "Tik op begin en eind van het stuk en sleep dan ✏";
    const { box, checkbox } = mapSwitch({ className: "reroute-control", icon: "✏", name: "Route wijzigen", hint });
    rerouteView.checkbox = checkbox;
    checkbox.addEventListener("change", () => setRerouteMode(checkbox.checked));
    return box;
  };
  return control;
}

function initPlanReroute() {
  // The page of one day, with a route to change.
  if (!planView.dayId || planView.days.length !== 1) {
    return;
  }
  rerouteControl().addTo(planView.map);
  document.addEventListener("plan-map-mode", (event) => {
    if (event.detail !== REROUTE_MODE && rerouteView.on) {
      setRerouteMode(false);
    }
  });
}

document.addEventListener("plan-map-loaded", initPlanReroute);
