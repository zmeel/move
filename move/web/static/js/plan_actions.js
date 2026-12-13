// Planning pages, actions: with "Waypoint toevoegen" on, a click on a route chooses the place of
// a new waypoint on it (plan_waypoint_add.js). Otherwise, on the plan page, it opens the page of
// that day, or in split mode asks to split the day there (plan_split.js). With "Street View" on
// it opens Google Street View there (plan_street_view.js). The waypoint list on
// the plan page can select several waypoints to delete them at once.
// Hovering a route shows the place in the elevation profile (plan_profile.js).
// Uses planView from plan_map.js, waypointAddView and placeWaypoint from plan_waypoint_add.js,
// splitView, askSplit, showSplitPlace
// and hideSplitPlace from plan_split.js, nearestSplitPlace from plan_split_waypoints.js (both
// plan page only) and textElement from common.js.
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

function actionButton(label, onClick, className = "") {
  // className "secondary" for the button that cancels, next to the one that does it.
  const button = document.createElement("button");
  button.type = "button";
  button.className = className;
  button.textContent = label;
  button.addEventListener("click", onClick);
  return button;
}

function nearestOnLine(line, latlng) {
  // Snap the click to the line itself: zoomed out, the wide hit area is kilometres across.
  const map = planView.map;
  return map.layerPointToLatLng(line.closestLayerPoint(map.latLngToLayerPoint(latlng)));
}

function openDayPage(day) {
  window.location.href = `/plans/${planView.planId}/days/${day.id}`;
}

function onRouteClick(day, hitLine, event) {
  // A new waypoint gets the place on the route nearest to the click. Otherwise, on the plan page,
  // split mode asks to split and a click opens the page of the day; the page of a day stays.
  // In the route editor a tool takes the place (plan_editor.js, loaded on that page only).
  L.DomEvent.stopPropagation(event);
  if (typeof waypointAddView !== "undefined" && waypointAddView.on) {
    placeWaypoint(nearestOnLine(hitLine, event.latlng));
  } else if (typeof streetView !== "undefined" && streetView.on) {
    openStreetView(day, event.latlng);
  } else if (typeof editorView !== "undefined") {
    onEditorTap(nearestOnLine(hitLine, event.latlng));
  } else if (planView.dayId) {
    return;
  } else if (splitView.on) {
    askSplit(day, nearestSplitPlace(day, event.latlng));
  } else {
    openDayPage(day);
  }
}

function addRouteActions(day) {
  const style = { opacity: 0, weight: PLAN_HIT_WEIGHT, className: "plan-hit-line" };
  const hitLine = L.polyline(day.coordinates, style);
  if (!planView.dayId) {
    hitLine.bindTooltip(textElement(`${dayLabel(day)} · ${day.distance}`), { sticky: true });
    hitLine.on("mousemove", (event) => showSplitPlace(day, hitLine, event.latlng));
    hitLine.on("mouseout", hideSplitPlace);
  }
  hitLine.on("click", (event) => onRouteClick(day, hitLine, event));
  hitLine.on("mousemove", (event) => showRoutePlaceOnProfile(day.id, event.latlng));
  hitLine.on("mouseout", clearRoutePlace);
  hitLine.addTo(planView.map);
  // Leaflet makes a line with a tooltip focusable; this invisible one is no stop for the
  // keyboard: the links in the list of days are. (style.css hides a frame after a click.)
  hitLine.getElement()?.removeAttribute("tabindex");
  return hitLine;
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

function showSelectedCount(form, boxes) {
  const count = boxes.filter((box) => box.checked).length;
  document.getElementById("waypoint-bulk-count").textContent = count;
  form.querySelector("button[type=submit]").disabled = count === 0; // nothing to delete
}

function initWaypointSelection() {
  const form = document.getElementById("waypoint-bulk");
  if (!form) {
    return;
  }
  const boxes = [...document.querySelectorAll(".waypoint-check")];
  const showCount = () => showSelectedCount(form, boxes);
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
