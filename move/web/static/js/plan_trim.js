// Route editor, Inkorten: tap a place on the route; a popup says how much lies before and after
// it, and cuts off either the start or the end there as a step of the concept. Pointing at a
// button (or reaching it with the keyboard) shows in red on the map what would go.
// Uses planView and popupContent from plan_map.js, placeOnRoute, closestSegment and
// ROUTE_PROJECT_ZOOM from plan_geometry.js, actionButton from plan_actions.js, routeMark,
// showPopupAt, showMessageAt and placeText from plan_reroute.js, fetchPreview, decimalText and
// previewPane from plan_preview.js, METRES_PER_KM from plan_profile.js, and editorPost and
// editorPreviewUrl from plan_editor.js.
"use strict";

const TRIM_GONE_STYLE = { color: "#b42318", weight: 6, opacity: 0.9, dashArray: "6 6", interactive: false };
const trimView = { mark: null, gone: null, asked: 0 };

function hideTrimmed() {
  if (trimView.gone) {
    trimView.gone.remove();
    trimView.gone = null;
  }
}

function clearTrim() {
  trimView.asked += 1; // an answer still on its way is no longer wanted
  hideTrimmed();
  if (trimView.mark) {
    trimView.mark.remove();
    trimView.mark = null;
  }
}

function showTrimmed(side) {
  // The part of the day before (start) or after (end) the place, in red dashes.
  const day = planView.days[0];
  const segment = closestSegment(day, trimView.mark.getLatLng());
  const place = planView.map.unproject(segment.place, ROUTE_PROJECT_ZOOM);
  const before = [...day.coordinates.slice(0, segment.index + 1), place];
  const after = [place, ...day.coordinates.slice(segment.index + 1)];
  hideTrimmed();
  const style = { ...TRIM_GONE_STYLE, pane: previewPane() };
  trimView.gone = L.polyline(side === "start" ? before : after, style).addTo(planView.map);
}

function trimButton(side, label, gone, left, place) {
  // What goes, and in a second line what is left.
  const kmGone = decimalText(gone / METRES_PER_KM, 1);
  const button = actionButton(`${label} eraf (−${kmGone} km)`, () => editorPost("trim", { side, place }));
  const rest = document.createElement("small");
  rest.textContent = `blijft over: ${decimalText(left / METRES_PER_KM, 1)} km`;
  button.append(rest);
  ["mouseenter", "focus"].forEach((name) => button.addEventListener(name, () => showTrimmed(side)));
  ["mouseleave", "blur"].forEach((name) => button.addEventListener(name, hideTrimmed));
  return button;
}

function trimChoice(place, data) {
  const box = popupContent([["strong", "Route inkorten"], ["div", "Wat moet eraf?"]]);
  const actions = document.createElement("div");
  actions.className = "popup-actions popup-actions-column trim-choice";
  actions.append(
    trimButton("start", "Begin", data.before_m, data.after_m, place),
    trimButton("end", "Eind", data.after_m, data.before_m, place),
    actionButton("Annuleren", clearTrim, "secondary"),
  );
  box.appendChild(actions);
  return box;
}

async function onTrimTap(latlng) {
  clearTrim();
  const asked = trimView.asked;
  trimView.mark = routeMark(placeOnRoute(planView.days[0], latlng).latlng);
  const place = placeText(trimView.mark.getLatLng());
  showMessageAt(trimView.mark, "Meten…");
  try {
    const data = await fetchPreview(editorPreviewUrl("trim", { place }));
    if (asked === trimView.asked) {
      showPopupAt(trimView.mark, trimChoice(place, data));
    }
  } catch (error) {
    if (asked === trimView.asked) {
      showMessageAt(trimView.mark, error.message);
    }
  }
}
