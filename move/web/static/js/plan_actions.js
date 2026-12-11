// Planning pages, actions: on the plan page a click on a route opens the page of that day; on
// the page of a day it offers to split the day there or to put a waypoint there (on the plan
// page, with the place chosen). The waypoint list can select several waypoints to delete them.
// Hovering a route shows the place in the elevation profile (plan_profile.js).
// Uses planView and popupContent from plan_map.js and textElement from common.js.
"use strict";

const PLAN_HIT_WEIGHT = 16; // an invisible wide line, so a route is easy to tap

function postForm(action, fields) {
  const form = document.createElement("form");
  form.method = "post";
  form.action = action;
  const csrfToken = document.querySelector("input[name=csrf_token]").value;
  for (const [name, value] of Object.entries({ csrf_token: csrfToken, ...fields })) {
    const input = document.createElement("input");
    input.type = "hidden";
    input.name = name;
    input.value = value;
    form.appendChild(input);
  }
  document.body.appendChild(form);
  form.submit();
}

function actionButton(label, onClick) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = label;
  button.addEventListener("click", onClick);
  return button;
}

function routeActions(day, latlng) {
  const box = popupContent([["strong", `${day.number}. ${day.name}`], ["div", day.distance]]);
  const split = () => {
    const lat = latlng.lat.toFixed(PLAN_COORDINATE_DECIMALS);
    const lon = latlng.lng.toFixed(PLAN_COORDINATE_DECIMALS);
    postForm(`/plans/${planView.planId}/days/${day.id}/split`, { lat, lon });
  };
  const waypoint = () => {
    const lat = latlng.lat.toFixed(PLAN_COORDINATE_DECIMALS);
    const lon = latlng.lng.toFixed(PLAN_COORDINATE_DECIMALS);
    window.location.href = `/plans/${planView.planId}?lat=${lat}&lon=${lon}#waypoints`;
  };
  const actions = document.createElement("div");
  actions.className = "popup-actions";
  actions.append(actionButton("Hier splitsen", split), actionButton("Waypoint hier", waypoint));
  box.appendChild(actions);
  return box;
}

function nearestOnLine(line, latlng) {
  // Snap the click to the line itself: zoomed out, the wide hit area is kilometres across.
  const map = planView.map;
  return map.layerPointToLatLng(line.closestLayerPoint(map.latLngToLayerPoint(latlng)));
}

function openDayPage(day) {
  window.location.href = `/plans/${planView.planId}/days/${day.id}`;
}

function addRouteActions(day) {
  const hitLine = L.polyline(day.coordinates, { opacity: 0, weight: PLAN_HIT_WEIGHT });
  if (!planView.dayId) {
    hitLine.bindTooltip(textElement(`${day.number}. ${day.name} · ${day.distance}`), { sticky: true });
  }
  hitLine.on("click", (event) => {
    L.DomEvent.stopPropagation(event);
    if (!planView.dayId) {
      openDayPage(day);
      return;
    }
    const place = nearestOnLine(hitLine, event.latlng);
    L.popup().setLatLng(place).setContent(routeActions(day, place)).openOn(planView.map);
  });
  hitLine.on("mousemove", (event) => showRoutePlaceOnProfile(day.id, event.latlng));
  hitLine.on("mouseout", clearRoutePlace);
  hitLine.addTo(planView.map);
}

function selectWaypoints(boxes, choice) {
  for (const box of boxes) {
    if (choice === "all" || choice === "none") {
      box.checked = choice === "all";
    } else if (box.dataset.category === choice) {
      box.checked = true;
    }
  }
}

function confirmWaypointDelete(event, boxes) {
  const count = boxes.filter((box) => box.checked).length;
  const text = count === 1 ? "1 waypoint" : `${count} waypoints`;
  if (count > 0 && !confirm(`${text} verwijderen?`)) {
    event.preventDefault();
  }
}

function initWaypointSelection() {
  const form = document.getElementById("waypoint-bulk");
  if (!form) {
    return;
  }
  const boxes = [...document.querySelectorAll(".waypoint-check")];
  const counter = document.getElementById("waypoint-bulk-count");
  const showCount = () => { counter.textContent = boxes.filter((box) => box.checked).length; };
  boxes.forEach((box) => box.addEventListener("change", showCount));
  document.getElementById("waypoint-select").addEventListener("change", (event) => {
    selectWaypoints(boxes, event.target.value);
    event.target.value = "";
    showCount();
  });
  form.addEventListener("submit", (event) => confirmWaypointDelete(event, boxes));
  showCount();
}

document.addEventListener("DOMContentLoaded", initWaypointSelection);
