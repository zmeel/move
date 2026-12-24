// Planning pages: the map stays where you were working. Leaving the page of a trip, or of a day
// and its route editor, puts the view of the map into sessionStorage; the next page of the same
// trip or day opens there at once, before its routes have loaded. So saving, adding a waypoint
// or going from the day to the editor and back does not move the map. Another day starts at its
// own route. Only the page just left counts. Uses planView from plan_map.js, which asks for the
// view kept (keptMapView) and whether to fit the routes after all (showsNewDay).
"use strict";

const MAP_VIEW_KEY = "move.map-view";
// "/plans/2" and "/plans/2/days/5": the editor of day 5, or of an alternative, is day 5 too.
const MAP_VIEW_SCOPE = /^\/plans\/\d+(\/days\/\d+)?/;

function mapViewScope() {
  return location.pathname.match(MAP_VIEW_SCOPE)?.[0] ?? null;
}

function rememberMapView() {
  if (!planView.map || !planView.data) {
    return; // nothing to go back to: the routes had not loaded yet
  }
  const { lat, lng } = planView.map.getCenter();
  const days = planView.days.map((day) => day.id);
  const view = { scope: mapViewScope(), lat, lng, zoom: planView.map.getZoom(), days };
  try {
    sessionStorage.setItem(MAP_VIEW_KEY, JSON.stringify(view));
  } catch (error) {
    console.error(error); // without storage the next page opens at its own view
  }
}

function keptMapView() {
  // The view of the page just left, if that was about the same trip or day; read once.
  try {
    const view = JSON.parse(sessionStorage.getItem(MAP_VIEW_KEY));
    sessionStorage.removeItem(MAP_VIEW_KEY);
    return view && view.scope === mapViewScope() ? view : null;
  } catch (error) {
    console.error(error);
    return null;
  }
}

function showsNewDay(view) {
  // A day added since (a GPX file, a day put back) that the view kept does not show; or the
  // first days of a trip, whose map had nothing to look at.
  const added = planView.days.filter((day) => !view.days.includes(day.id));
  const isInView = (day) => planView.map.getBounds().intersects(L.latLngBounds(day.coordinates));
  return added.length > 0 && (view.days.length === 0 || !added.every(isInView));
}

window.addEventListener("pagehide", rememberMapView);
