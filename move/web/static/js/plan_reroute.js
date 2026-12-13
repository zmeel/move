// Route editor, Verleggen and Stuk eruit: tap the start and the end of a stretch on the route.
// To change it (Verleggen) a ✏ point appears between them: drag it (or tap the map) to where
// the route should go. To take it out (Stuk eruit) its ends are joined at once. Move's server
// asks BRouter for the roads, and the new stretch shows dashed, with its length, climbing and
// surface before and after (plan_preview.js). "Toepassen" makes it a step of the concept
// (plan_editor.js). Uses planView and symbolIcon from plan_map.js, placeOnRoute from
// plan_geometry.js, actionButton from plan_actions.js, textElement from common.js, previewLine,
// previewTable, previewSurface and showPreviewPopup from plan_preview.js, and editorView,
// editorPost and editorPreviewUrl from plan_editor.js.
"use strict";

const REROUTE_END_STYLE = { radius: 7, color: "#ffffff", weight: 2, fillColor: "#1f2933", fillOpacity: 1 };
const REROUTE_FAILED = "De nieuwe route kon niet laden.";
// The map pans a popup clear of the buttons on the left, the hint bar at the top and the
// switches on the right.
const POPUP_SIDE_MARGIN_PX = 56;
const REROUTE_POPUP_OPTIONS = {
  closeButton: false,
  autoPanPaddingTopLeft: [POPUP_SIDE_MARGIN_PX, 80],
  autoPanPaddingBottomRight: [POPUP_SIDE_MARGIN_PX, 10],
};
const REROUTE_POPUP_MAX_WIDTH_PX = 300; // Leaflet's own maximum
const POPUP_PADDING_PX = 40; // the popup's padding and border, outside its content
const rerouteView = { ends: [], via: null, preview: null, asked: 0 };

function placeText(latlng) {
  return `${latlng.lat.toFixed(PLAN_COORDINATE_DECIMALS)},${latlng.lng.toFixed(PLAN_COORDINATE_DECIMALS)}`;
}

function rerouteFields() {
  // The places, as the server reads them (plan_reroute_forms.py); no ✏ point: Stuk eruit.
  const [start, end] = rerouteView.ends.map((marker) => placeText(marker.getLatLng()));
  return { start, end, via: rerouteView.via ? placeText(rerouteView.via.getLatLng()) : "" };
}

function rerouteAnchor() {
  // The popup stands at the ✏ point, or at the end of a stretch taken out.
  return rerouteView.via || rerouteView.ends[1];
}

function clearReroute() {
  const layers = [...rerouteView.ends, rerouteView.via, rerouteView.preview].filter(Boolean);
  layers.forEach((layer) => layer.remove());
  rerouteView.ends = [];
  rerouteView.via = null;
  rerouteView.preview = null;
  rerouteView.asked += 1; // an answer still on its way is no longer wanted
  planView.map.closePopup(); // the preview's popup stands on its own
}

function choicePopup(title, parts, onSave, onCancel) {
  // A new route to take or not; also for making the route longer (plan_extend.js). The parts
  // are lines of text or elements (plan_preview.js).
  const box = popupContent([["strong", title]]);
  parts.forEach((part) => box.append(typeof part === "string" ? textElement(part) : part));
  const actions = document.createElement("div");
  actions.className = "popup-actions";
  actions.append(actionButton("Toepassen", onSave), actionButton("Annuleren", onCancel, "secondary"));
  box.appendChild(actions);
  return box;
}

function saveReroute() {
  editorPost("reroute", rerouteFields());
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

function popupMaxWidth() {
  // On a narrow map the popup fits between the buttons on the left and the switches.
  const room = planView.map.getSize().x - 2 * POPUP_SIDE_MARGIN_PX - POPUP_PADDING_PX;
  return Math.min(REROUTE_POPUP_MAX_WIDTH_PX, room);
}

function editorPopupOptions() {
  // Every popup of the editor: no wider than the room between the buttons and the switches.
  return { ...REROUTE_POPUP_OPTIONS, maxWidth: popupMaxWidth() };
}

function showPopupAt(marker, content, options = {}) {
  const all = { ...editorPopupOptions(), ...options };
  marker.unbindPopup().bindPopup(content, all).openPopup();
}

function showMessageAt(marker, text) {
  // Only words, such as "Route zoeken…" or why a place does not do: a × closes it, since a
  // tap beside it is a tap for the tool.
  showPopupAt(marker, textElement(text), { closeButton: true });
}

function showPreview(data) {
  if (rerouteView.preview) {
    rerouteView.preview.remove();
  }
  rerouteView.preview = previewLine(data.coordinates).addTo(planView.map);
  const title = rerouteView.via ? "Nieuw stuk route" : "Stuk eruit";
  const content = choicePopup(title, [previewTable(data), previewSurface(data)], saveReroute, clearReroute);
  showPreviewPopup([...data.coordinates, ...rerouteView.ends.map((end) => end.getLatLng())], content);
}

async function askPreview() {
  const asked = ++rerouteView.asked;
  showMessageAt(rerouteAnchor(), "Route zoeken…");
  try {
    const data = await fetchPreview(editorPreviewUrl("reroute", rerouteFields()));
    if (asked === rerouteView.asked) {
      showPreview(data);
    }
  } catch (error) {
    if (asked === rerouteView.asked) {
      showMessageAt(rerouteAnchor(), error.message);
    }
  }
}

function placeVia(latlng) {
  rerouteView.via = L.marker(latlng, { icon: symbolIcon("✏", "reroute-via"), draggable: true });
  rerouteView.via.on("dragend", askPreview);
  rerouteView.via.addTo(planView.map);
}

function routeMark(latlng) {
  // A place chosen on the route: the start or end of a stretch, or where to cut (plan_trim.js).
  return L.circleMarker(latlng, { ...REROUTE_END_STYLE, interactive: false }).addTo(planView.map);
}

function placeEnd(latlng) {
  // Start and end lie on the route; the ✏ point starts between them, on the route too.
  const day = planView.days[0]; // the editor shows one day
  rerouteView.ends.push(routeMark(placeOnRoute(day, latlng).latlng));
  if (rerouteView.ends.length < 2) {
    return;
  }
  if (editorView.tool === "cut") {
    askPreview();
    return;
  }
  const [start, end] = rerouteView.ends.map((marker) => marker.getLatLng());
  placeVia(placeOnRoute(day, L.latLng((start.lat + end.lat) / 2, (start.lng + end.lng) / 2)).latlng);
}

function onRerouteTap(latlng) {
  // A tap on the map, the route or another day (plan_editor.js); a third tap moves ✏ or, for
  // a stretch taken out, starts again.
  if (rerouteView.ends.length === 2 && rerouteView.via) {
    rerouteView.via.setLatLng(latlng);
    askPreview();
    return;
  }
  if (rerouteView.ends.length === 2) {
    clearReroute();
  }
  placeEnd(latlng);
}
