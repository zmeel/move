// Planning pages, overlay: a switch on the map shows the workouts near the plan (or near the
// day, on the page of a day) that are not shown yet, as grey lines. Clicking one offers to add
// it to a day; the day it lay most on is chosen already. With Street View on, a click opens
// Street View there (plan_street_view.js). The data comes from the map's data-candidates-url.
// Uses planView and popupContent from plan_map.js, postForm and actionButton from
// plan_actions.js, fetchJsonOnce and textElement from common.js, and mapSwitch from
// map_switch.js.
"use strict";

const NEARBY_PANE = "nearbyRoutes";
const NEARBY_PANE_Z_INDEX = 350; // under the days (400), so a click on a day still reaches it
const NEARBY_STYLE = { color: "#6b7280", weight: 3, opacity: 0.7 };
const NEARBY_HOVER = { color: "#ff9f00", weight: 6, opacity: 1 }; // as in the list under a day
// count: the number found, shown on the switch only while it is on.
const nearbyView = { url: null, layer: null, checkbox: null, status: null, count: "" };

function daySelect(chosenId) {
  const select = document.createElement("select");
  select.setAttribute("aria-label", "Dag");
  for (const day of planView.days) {
    const option = document.createElement("option");
    option.value = day.id;
    option.textContent = dayLabel(day);
    option.selected = day.id === chosenId;
    select.appendChild(option);
  }
  return select;
}

function nearbyPopup(workout) {
  const box = popupContent([["strong", workout.label], ["div", workout.on_route]]);
  const select = daySelect(workout.day_id);
  const add = () => {
    const fields = { [`workout_${workout.id}`]: "on" };
    postForm(`/plans/${planView.planId}/days/${select.value}/workouts`, fields);
  };
  const actions = document.createElement("div");
  actions.className = "popup-actions nearby-add";
  select.hidden = planView.days.length === 1; // the page of a day: nothing to choose
  actions.append(select, actionButton("Toevoegen", add));
  box.appendChild(actions);
  return box;
}

function nearbyLine(workout) {
  const style = { ...NEARBY_STYLE, pane: NEARBY_PANE, bubblingMouseEvents: false };
  const line = L.polyline(workout.coordinates, style);
  line.bindTooltip(textElement(`${workout.label} · ${workout.on_route}`), { sticky: true });
  line.on("click", (event) => onNearbyClick(workout, event.latlng));
  line.on("mouseover", () => line.setStyle(NEARBY_HOVER));
  line.on("mouseout", () => line.setStyle(NEARBY_STYLE));
  return line;
}

function onNearbyClick(workout, latlng) {
  // With Street View on (plan_street_view.js) a workout is just a place on the map.
  if (typeof streetView !== "undefined" && streetView.on) {
    openStreetViewHere(latlng);
  } else {
    L.popup().setLatLng(latlng).setContent(nearbyPopup(workout)).openOn(planView.map);
  }
}

async function loadNearby() {
  nearbyView.status.textContent = "zoeken…";
  try {
    const data = await fetchJsonOnce(nearbyView.url);
    nearbyView.layer = L.layerGroup(data.workouts.map(nearbyLine));
    nearbyView.count = `${data.workouts.length}`;
  } catch (error) {
    console.error(error);
    nearbyView.status.textContent = "laden mislukt";
  }
}

async function toggleNearby() {
  if (nearbyView.checkbox.checked && !nearbyView.layer) {
    await loadNearby();
  }
  if (nearbyView.layer && nearbyView.checkbox.checked) {
    nearbyView.layer.addTo(planView.map);
    nearbyView.status.textContent = nearbyView.count;
  } else if (nearbyView.layer) {
    nearbyView.layer.remove();
    nearbyView.status.textContent = "";
  }
}

function nearbyControl() {
  const control = L.control({ position: "topright" });
  control.onAdd = () => {
    const options = { className: "nearby-control", icon: "🔍", name: "Routes in de buurt" };
    const { box, checkbox, label } = mapSwitch(options);
    nearbyView.checkbox = checkbox;
    nearbyView.status = document.createElement("span");
    nearbyView.status.className = "muted map-switch-status";
    label.appendChild(nearbyView.status);
    nearbyView.checkbox.addEventListener("change", toggleNearby);
    return box;
  };
  return control;
}

function initPlanNearby() {
  // Only for a plan with days, once plan_map.js has made the map.
  nearbyView.url = planView.map ? document.getElementById("plan-map").dataset.candidatesUrl : null;
  if (!nearbyView.url) {
    return;
  }
  planView.map.createPane(NEARBY_PANE).style.zIndex = NEARBY_PANE_Z_INDEX;
  nearbyControl().addTo(planView.map);
}

document.addEventListener("DOMContentLoaded", initPlanNearby);
