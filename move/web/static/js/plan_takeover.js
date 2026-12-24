// Route editor, Overnemen: tap the begin and the end of a stretch on the yellow band of an
// inspiration route, and Move copies it into the route: instead of the part it runs along, or
// at the start or the end. Move suggests where; the popup lets you choose, turn the stretch
// around, and shows the whole route now and after. "Toepassen" makes it a step of the concept.
// The button is there only when the plan shows inspiration. Uses planView from plan_map.js,
// snapToInspiration from inspiration_snap.js, routeMark, placeText, choicePopup and
// showMessageAt from plan_reroute.js, fetchPreview, previewLine, previewTable, decimalText and
// showPreviewPopup from plan_preview.js, showLayer from plan_route_layers.js, actionButton from plan_actions.js, METRES_PER_KM from
// plan_profile.js, and editorPost and editorPreviewUrl from plan_editor.js.
"use strict";

const TAKE_BESIDE_BAND = "Tik op de gele band van de inspiratieroute.";
const TAKE_BESIDE_ROUTE = "Tik voor het eind op dezelfde inspiratieroute.";
const TAKE_PHONE = "(max-width: 50rem)"; // as style.css for .take-choices
const TAKE_WHERE = "Waar komt het stuk?";
const TAKE_ESTIMATED = "Van dit stuk is de hoogte niet (overal) bekend: Move schat die.";
const takeView = { route: null, ends: [], preview: null, asked: 0, where: "", turned: false };

function clearTakeOver() {
  [...takeView.ends, takeView.preview].filter(Boolean).forEach((layer) => layer.remove());
  // asked + 1: an answer still on its way is no longer wanted.
  Object.assign(takeView, {
    route: null, ends: [], preview: null, asked: takeView.asked + 1, where: "", turned: false,
  });
  planView.map.closePopup();
}

function takeFields() {
  // As the server reads them (plan_reroute_forms.py); where is empty until it is chosen.
  const [start, end] = takeView.ends.map((marker) => placeText(marker.getLatLng()));
  const turned = takeView.turned ? "1" : "";
  return { inspiration_id: takeView.route.id, start, end, where: takeView.where, turned };
}

function stretchText(metres) {
  return `${decimalText(metres / METRES_PER_KM, 1)} km`;
}

function takePlaces(data) {
  // [value, name, whether it can be chosen] of where the stretch can go.
  const along = data.replaceable_m === null ? "een stuk (loopt er niet langs)" : `${stretchText(data.replaceable_m)} van je route`;
  return [
    ["start", "Aan het begin", true],
    ["replace", `In plaats van ${along}`, data.replaceable_m !== null],
    ["end", "Aan het eind", true],
  ];
}

function takeRadio([value, name, possible], chosen) {
  const label = document.createElement("label");
  const radio = document.createElement("input");
  Object.assign(radio, { type: "radio", name: "take-where", value, checked: value === chosen, disabled: !possible });
  label.append(radio, textElement(name));
  return label;
}

function takeSelect(places, chosen) {
  // On a phone the map is low: one line instead of three.
  const select = document.createElement("select");
  select.setAttribute("aria-label", TAKE_WHERE);
  for (const [value, name, possible] of places) {
    const option = new Option(name, value, false, value === chosen);
    option.disabled = !possible;
    select.append(option);
  }
  return select;
}

function takeChoices(data) {
  // Where the stretch goes, and which way it runs.
  const isPhone = window.matchMedia(TAKE_PHONE).matches;
  const places = takePlaces(data);
  const box = document.createElement("div");
  box.className = "take-choices";
  box.setAttribute("role", "group");
  box.setAttribute("aria-label", TAKE_WHERE);
  box.append(...(isPhone ? [takeSelect(places, data.where)] : places.map((place) => takeRadio(place, data.where))));
  box.addEventListener("change", (event) => askTakeOver({ where: event.target.value }));
  const turn = () => askTakeOver({ where: data.where, turned: !takeView.turned });
  box.append(actionButton("⇄ Omdraaien", turn, "secondary"));
  return box;
}

function takeLengths(data) {
  const text = textElement(`Overgenomen ${stretchText(data.taken_m)} · aansluiten ${stretchText(data.connecting_m)}`);
  text.className = "take-lengths";
  return text;
}

function showTakeOver(data) {
  if (takeView.preview) {
    takeView.preview.remove();
  }
  takeView.preview = previewLine(data.coordinates).addTo(planView.map);
  const parts = [takeChoices(data), takeLengths(data), previewTable(data)];
  if (data.estimated) {
    parts.push(TAKE_ESTIMATED);
  }
  // Applied as shown, also where Move suggested the place.
  const save = () => editorPost("takeover", { ...takeFields(), where: data.where });
  const content = choicePopup(`Overnemen uit ${data.name}`, parts, save, clearTakeOver);
  showPreviewPopup(data.coordinates, content);
}

async function askTakeOver(choice = {}) {
  Object.assign(takeView, choice);
  const asked = ++takeView.asked;
  const marker = takeView.ends[1];
  showMessageAt(marker, "Route zoeken…");
  try {
    const data = await fetchPreview(editorPreviewUrl("takeover", takeFields()));
    if (asked === takeView.asked) {
      showTakeOver(data);
    }
  } catch (error) {
    if (asked === takeView.asked) {
      showMessageAt(marker, error.message);
    }
  }
}

function showTakeHint(text) {
  document.getElementById("editor-hint").textContent = text;
}

function onTakeOverTap(latlng) {
  // The first and second tap on the band; a third starts again.
  if (takeView.ends.length === 2) {
    clearTakeOver();
  }
  const place = snapToInspiration(latlng, takeView.route?.id);
  if (!place) {
    showTakeHint(takeView.route ? TAKE_BESIDE_ROUTE : TAKE_BESIDE_BAND);
    return;
  }
  takeView.route = place.route;
  takeView.ends.push(routeMark(place.latlng));
  showTakeHint(takeView.ends.length === 1 ? "Tik nu op de band waar het stuk eindigt." : EDITOR_HINTS.takeover);
  if (takeView.ends.length === 2) {
    askTakeOver();
  }
}

function showBands() {
  // The band has to show to tap on it, also when it was switched off (plan_route_layers.js).
  const box = routeLayers.boxes.get("inspiration");
  if (box && !box.checked) {
    box.checked = true;
    showLayer("inspiration", true);
  }
}

function initTakeOver() {
  const button = document.querySelector('.editor-tool[data-tool="takeover"]');
  if (button) {
    button.hidden = !planView.data.inspirations?.length;
  }
}

document.addEventListener("plan-map-loaded", initTakeOver);
