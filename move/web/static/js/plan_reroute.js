// Route editor, Verleggen and Stuk eruit: tap the start and the end of a stretch on the route.
// To change it (Verleggen) a ✏ point appears between them: drag it (or tap the map) to where
// the route should go. To take it out (Stuk eruit) its ends are joined at once. Move's server
// asks BRouter for the roads, and the new stretch shows dashed, with its length, climbing and
// surface before and after. "Toepassen" makes it a step of the concept (plan_editor.js).
// Uses planView and symbolIcon from plan_map.js, placeOnRoute from plan_geometry.js,
// actionButton from plan_actions.js, kmText from plan_profile.js, textElement from common.js,
// and editorView, editorPost and editorPreviewUrl from plan_editor.js.
"use strict";

const REROUTE_END_STYLE = { radius: 7, color: "#ffffff", weight: 2, fillColor: "#1f2933", fillOpacity: 1 };
const REROUTE_PREVIEW_STYLE = { color: "#1f2933", weight: 5, opacity: 0.9, dashArray: "8 6", interactive: false };
const KM_SHOWN_FACTOR = 10; // kmText shows one decimal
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
}

function signedKm(metres) {
  // Rounded as kmText shows it first, so a tiny shortening reads "+0 km" and not "−0 km".
  const km = Math.round((metres / METRES_PER_KM) * KM_SHOWN_FACTOR) / KM_SHOWN_FACTOR;
  return `${km < 0 ? "−" : "+"}${kmText(Math.abs(km))}`;
}

function sharesText(shares) {
  // [["Gravel", 60], ["Onverhard", 40]] as "Gravel 60 % · Onverhard 40 %"; a line only
  // breaks between surfaces (non-breaking spaces within one).
  return shares.map(([label, percent]) => `${label}\u00a0${percent}\u00a0%`).join(" · ");
}

function surfaceLines(data) {
  // The roads of the new stretch come from BRouter; the old stretch has them if looked up.
  const lines = [];
  if (data.old_surface.length > 0) {
    lines.push(`Ondergrond nu: ${sharesText(data.old_surface)}`);
  }
  if (data.new_surface.length > 0) {
    lines.push(`Ondergrond straks: ${sharesText(data.new_surface)}`);
  }
  return lines;
}

function comparison(data) {
  const lines = [`Dit stuk: ${kmText(data.old_m / METRES_PER_KM)} → ${kmText(data.new_m / METRES_PER_KM)} (${signedKm(data.new_m - data.old_m)})`];
  if (data.old_ascent_m !== null && data.new_ascent_m !== null) {
    lines.push(`Klimmen: ${Math.round(data.old_ascent_m)} m → ${Math.round(data.new_ascent_m)} m`);
  }
  return [...lines, ...surfaceLines(data)];
}

function choicePopup(title, lines, onSave, onCancel) {
  // A new route to take or not; also for making the route longer (plan_extend.js).
  const box = popupContent([["strong", title], ...lines.map((line) => ["div", line])]);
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

function showPopupAt(marker, content) {
  // On a narrow map the popup fits between the buttons on the left and the switches.
  const room = planView.map.getSize().x - 2 * POPUP_SIDE_MARGIN_PX - POPUP_PADDING_PX;
  const maxWidth = Math.min(REROUTE_POPUP_MAX_WIDTH_PX, room);
  marker.unbindPopup().bindPopup(content, { ...REROUTE_POPUP_OPTIONS, maxWidth }).openPopup();
}

function showPreview(data) {
  if (rerouteView.preview) {
    rerouteView.preview.remove();
  }
  rerouteView.preview = L.polyline(data.coordinates, REROUTE_PREVIEW_STYLE).addTo(planView.map);
  const title = rerouteView.via ? "Nieuw stuk route" : "Stuk eruit";
  showPopupAt(rerouteAnchor(), choicePopup(title, comparison(data), saveReroute, clearReroute));
}

async function askPreview() {
  const asked = ++rerouteView.asked;
  showPopupAt(rerouteAnchor(), textElement("Route zoeken…"));
  try {
    const data = await fetchPreview(editorPreviewUrl("reroute", rerouteFields()));
    if (asked === rerouteView.asked) {
      showPreview(data);
    }
  } catch (error) {
    if (asked === rerouteView.asked) {
      showPopupAt(rerouteAnchor(), textElement(error.message));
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
