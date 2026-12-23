// Draw a new day (plan_day_draw.html): a tap on the map (or a grey day) sets the start A, the
// next one the end B; a third tap starts again. The form sends both as "lat,lon" and the
// server asks BRouter for the road. Uses planView and symbolIcon from plan_map.js.
"use strict";

const DRAW_DECIMALS = 6; // about 10 cm
const DRAW_HINTS = [
  "Tik op de kaart waar de dag begint.",
  "Tik nu waar de dag eindigt.",
  "Kies het profiel en maak de dag, of tik opnieuw om te beginnen.",
];
const drawView = { markers: [] };

function drawMarker(latlng, label) {
  return L.marker(latlng, { icon: symbolIcon(label, "reroute-edge"), interactive: false }).addTo(planView.map);
}

function placeText(latlng) {
  return `${latlng.lat.toFixed(DRAW_DECIMALS)},${latlng.lng.toFixed(DRAW_DECIMALS)}`;
}

function showDrawState() {
  const count = drawView.markers.length;
  document.getElementById("editor-hint").textContent = DRAW_HINTS[count];
  document.getElementById("draw-submit").disabled = count < 2;
}

function resetDraw() {
  drawView.markers.forEach((marker) => marker.remove());
  drawView.markers = [];
  document.getElementById("draw-start").value = "";
  document.getElementById("draw-end").value = "";
  showDrawState();
}

function onDrawTap(latlng) {
  if (drawView.markers.length === 2) {
    resetDraw();
  }
  const first = drawView.markers.length === 0;
  drawView.markers.push(drawMarker(latlng, first ? "A" : "B"));
  document.getElementById(first ? "draw-start" : "draw-end").value = placeText(latlng);
  showDrawState();
}

function isPlanLine(layer) {
  return layer instanceof L.Polyline && layer.options.pane !== INSPIRATION_PANE;
}

function fitDrawMap() {
  // Fit the plan's days, so the new day can start where the last one ended. Without days the
  // map shows the inspiration (plan_inspiration.js).
  const lines = [];
  planView.map.eachLayer((layer) => isPlanLine(layer) && lines.push(layer));
  if (lines.length > 0) {
    planView.map.fitBounds(L.featureGroup(lines).getBounds(), { animate: false });
  }
}

function initDraw() {
  planView.map.on("click", (event) => onDrawTap(event.latlng));
  document.getElementById("draw-reset").addEventListener("click", resetDraw);
  fitDrawMap();
}

document.addEventListener("plan-map-loaded", initDraw);
