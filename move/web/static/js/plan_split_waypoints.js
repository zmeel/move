// Plan page, split mode: a split snaps to a waypoint near a route, such as a campsite, so the day
// ends exactly there. A waypoint counts for a day when it lies within SNAP_ROUTE_MAX_M of the
// day's route and not at its very start or end. Hovering a route within SNAP_PX of such a place
// snaps to it; clicking the waypoint itself asks to split the day that passes closest.
// Uses planView from plan_map.js, placeOnRoute and ROUTE_METRES_PER_KM from plan_geometry.js,
// and splitView and askSplit from plan_split.js.
"use strict";

const SNAP_ROUTE_MAX_M = 500; // as MAX_CLICK_DISTANCE_M in move/planning/day_edits.py
const SNAP_END_MIN_M = 100; // as MIN_PART_M there: a part must be at least this long
const SNAP_PX = 20; // how close on the screen the pointer must come to the waypoint's place

function isSnapPlace(place) {
  const beforeM = place.beforeKm * ROUTE_METRES_PER_KM;
  const afterM = place.afterKm * ROUTE_METRES_PER_KM;
  return place.offRouteM <= SNAP_ROUTE_MAX_M && Math.min(beforeM, afterM) >= SNAP_END_MIN_M;
}

function waypointPlaces(day) {
  // Per day, worked out once: the place on its route nearest to each waypoint close enough.
  if (!day.waypointPlaces) {
    day.waypointPlaces = [];
    for (const waypoint of planView.waypoints) {
      const point = L.latLng(waypoint.lat, waypoint.lon);
      const place = placeOnRoute(day, point);
      const snap = { ...place, waypoint, offRouteM: place.latlng.distanceTo(point) };
      if (isSnapPlace(snap)) {
        day.waypointPlaces.push(snap);
      }
    }
  }
  return day.waypointPlaces;
}

function nearestSplitPlace(day, latlng) {
  // The place a split at latlng would cut, snapped to the nearest waypoint within SNAP_PX.
  const place = placeOnRoute(day, latlng);
  const map = planView.map;
  const here = map.latLngToContainerPoint(place.latlng);
  let best = place;
  let bestPx = SNAP_PX;
  for (const snap of waypointPlaces(day)) {
    const px = map.latLngToContainerPoint(snap.latlng).distanceTo(here);
    if (px <= bestPx) {
      best = snap;
      bestPx = px;
    }
  }
  return best;
}

function splitAtWaypoint(waypoint) {
  // A click on a waypoint in split mode: split the day whose route passes closest to it.
  let best = null;
  for (const day of planView.days) {
    const snap = waypointPlaces(day).find((place) => place.waypoint === waypoint);
    if (snap && (!best || snap.offRouteM < best.snap.offRouteM)) {
      best = { day, snap };
    }
  }
  if (best) {
    askSplit(best.day, best.snap); // replaces the waypoint's own popup
  }
}

function initSplitWaypoints() {
  if (planView.dayId) {
    return;
  }
  for (const waypoint of planView.waypoints) {
    const marker = planView.markers.get(String(waypoint.id));
    marker.on("click", () => splitView.on && splitAtWaypoint(waypoint));
  }
}

document.addEventListener("plan-map-loaded", initSplitWaypoints);
