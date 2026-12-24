// Draw a new day (plan_day_draw.html): a tap on the map (or a grey day) sets the start A, the
// next one the end B; a third tap starts again. The form sends both as "lat,lon" and the
// server asks BRouter for the road. When both lie on the yellow band of one inspiration route, that
// stretch of it can become the day instead: it shows on the map, with its length. Uses planView
// and symbolIcon from plan_map.js, snapToInspiration from inspiration_snap.js, and previewLine,
// decimalText and fetchPreview from plan_preview.js.
"use strict";

const DRAW_DECIMALS = 6; // about 10 cm
const DRAW_HINTS = [
  "Tik op de kaart waar de dag begint.",
  "Tik nu waar de dag eindigt.",
  "Kies het profiel en maak de dag, of tik opnieuw om te beginnen.",
];
const DRAW_METRES_PER_KM = 1000;
// taps: { latlng, snapped } each, snapped (inspiration_snap.js) for a tap on a yellow band;
// route: the inspiration route both taps lie on.
const drawView = { taps: [], markers: [], route: null, stretch: null, asked: 0 };

function drawMarker(latlng, label) {
  return L.marker(latlng, { icon: symbolIcon(label, "reroute-edge"), interactive: false }).addTo(planView.map);
}

function placeText(latlng) {
  return `${latlng.lat.toFixed(DRAW_DECIMALS)},${latlng.lng.toFixed(DRAW_DECIMALS)}`;
}

function takeChosen() {
  // Two taps on the same inspiration route, and the choice (plan_day_draw.html) to copy it.
  return drawView.route !== null && document.getElementById("draw-take").checked;
}

function fillDrawFields() {
  // The places as the server reads them: on the band for a stretch of it, else as tapped.
  const taken = takeChosen();
  const places = drawView.taps.map((tap) => (taken ? tap.snapped.latlng : tap.latlng));
  places.forEach((place, index) => drawView.markers[index].setLatLng(place));
  const [start, end] = places.map(placeText);
  document.getElementById("draw-start").value = start || "";
  document.getElementById("draw-end").value = end || "";
  document.getElementById("draw-inspiration").value = taken ? drawView.route.id : "";
}

function showDrawState(hint = DRAW_HINTS[drawView.taps.length]) {
  fillDrawFields();
  document.getElementById("draw-choices").hidden = drawView.route === null;
  document.getElementById("editor-hint").textContent = hint;
  document.getElementById("draw-submit").disabled = drawView.taps.length < 2;
}

function removeStretch() {
  drawView.asked += 1; // an answer still on its way is no longer wanted
  drawView.stretch?.remove();
  drawView.stretch = null;
}

function resetDraw() {
  removeStretch();
  drawView.markers.forEach((marker) => marker.remove());
  Object.assign(drawView, { taps: [], markers: [], route: null });
  showDrawState();
}

function stretchUrl() {
  const fields = new URLSearchParams(new FormData(document.getElementById("draw-form")));
  fields.delete("csrf_token"); // not in a URL
  return `/api/plans/${planView.planId}/draw/stretch?${fields}`;
}

function showStretch(data) {
  drawView.stretch = previewLine(data.coordinates).addTo(planView.map);
  const length = decimalText(data.length_m / DRAW_METRES_PER_KM, 1);
  showDrawState(`Stuk uit ${drawView.route.name}: ${length} km. Maak de dag, of tik opnieuw om te beginnen.`);
}

async function updateStretch() {
  // The stretch of the inspiration route that becomes the day, or nothing for a road to find.
  removeStretch();
  showDrawState();
  if (!takeChosen()) {
    return;
  }
  const asked = drawView.asked;
  try {
    const data = await fetchPreview(stretchUrl());
    if (asked === drawView.asked) {
      showStretch(data);
    }
  } catch (error) {
    if (asked === drawView.asked) {
      showDrawState(error.message);
      document.getElementById("draw-submit").disabled = true;
    }
  }
}

function addDrawTap(latlng) {
  // The second tap only counts as on the band when it is the band of the first.
  const [first] = drawView.taps;
  const snapped = first && !first.snapped ? null : snapToInspiration(latlng, first?.snapped.route.id);
  drawView.taps.push({ latlng, snapped });
  drawView.markers.push(drawMarker(latlng, first ? "B" : "A"));
  drawView.route = first && snapped ? snapped.route : null;
}

function onDrawTap(latlng) {
  if (drawView.taps.length === 2) {
    resetDraw();
  }
  addDrawTap(latlng);
  if (drawView.route) {
    document.getElementById("draw-take").checked = true;
    document.getElementById("draw-take-name").textContent = `Stuk uit ${drawView.route.name} overnemen`;
  }
  updateStretch();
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
  document.getElementById("draw-choices").addEventListener("change", updateStretch);
  document.getElementById("draw-inspiration-help").hidden = !planView.data.inspirations?.length;
  fitDrawMap();
}

document.addEventListener("plan-map-loaded", initDraw);
