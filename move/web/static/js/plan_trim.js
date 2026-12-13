// Route editor, Inkorten: tap a place on the route; a popup says how much lies before and after
// it, and cuts off either the start or the end there as a step of the concept.
// Uses planView and popupContent from plan_map.js, placeOnRoute from plan_geometry.js,
// actionButton from plan_actions.js, routeMark, showPopupAt, fetchPreview and placeText from
// plan_reroute.js, kmText and METRES_PER_KM from plan_profile.js, textElement from common.js,
// and editorPost and editorPreviewUrl from plan_editor.js.
"use strict";

const trimView = { mark: null, asked: 0 };

function clearTrim() {
  trimView.asked += 1; // an answer still on its way is no longer wanted
  if (trimView.mark) {
    trimView.mark.remove();
    trimView.mark = null;
  }
}

function trimButton(side, label, metres, place) {
  const text = `${label} eraf (−${kmText(metres / METRES_PER_KM)})`;
  return actionButton(text, () => editorPost("trim", { side, place }));
}

function trimChoice(place, data) {
  const box = popupContent([["strong", "Route inkorten"], ["div", "Wat moet eraf?"]]);
  const actions = document.createElement("div");
  actions.className = "popup-actions popup-actions-column";
  actions.append(
    trimButton("start", "Begin", data.before_m, place),
    trimButton("end", "Eind", data.after_m, place),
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
  showPopupAt(trimView.mark, textElement("Meten…"));
  try {
    const data = await fetchPreview(editorPreviewUrl("trim", { place }));
    if (asked === trimView.asked) {
      showPopupAt(trimView.mark, trimChoice(place, data));
    }
  } catch (error) {
    if (asked === trimView.asked) {
      showPopupAt(trimView.mark, textElement(error.message));
    }
  }
}
