// Planning pages: the map keeps its view when something sent from the page comes back to the
// same page, such as a waypoint added on the map, a changed or turned route, or an undo. The
// view goes into sessionStorage just before sending (rememberMapView, or a form with class
// "keeps-map-view") and is read once, when the map has loaded. Uses planView from plan_map.js.
"use strict";

const MAP_VIEW_KEY = "move.map-view";

function rememberMapView() {
  const center = planView.map.getCenter();
  const view = { page: location.pathname, lat: center.lat, lng: center.lng, zoom: planView.map.getZoom() };
  try {
    sessionStorage.setItem(MAP_VIEW_KEY, JSON.stringify(view));
  } catch (error) {
    console.error(error); // without storage the page comes back at its own view
  }
}

function restoreMapView() {
  // Back from sending: the view the map had, on the same page only.
  let view = null;
  try {
    view = JSON.parse(sessionStorage.getItem(MAP_VIEW_KEY));
    sessionStorage.removeItem(MAP_VIEW_KEY);
  } catch (error) {
    console.error(error);
  }
  if (view && view.page === location.pathname) {
    planView.map.setView([view.lat, view.lng], view.zoom);
  }
}

function initMapView() {
  // A form's own confirm() runs first: a form that was not sent remembers nothing.
  for (const form of document.querySelectorAll("form.keeps-map-view")) {
    form.addEventListener("submit", (event) => event.defaultPrevented || rememberMapView());
  }
  restoreMapView();
}

document.addEventListener("plan-map-loaded", initMapView);
