// Planning pages: where a point lies along the route of a day. Used to split a day (plan_split.js,
// plan_split_waypoints.js) and to say where you are (plan_location.js). The kilometres are scaled
// to the day's distance_m, so they add up to the distance shown in the list of days.
// Uses planView from plan_map.js.
"use strict";

// Lines are measured in unrounded map pixels at one fixed zoom, so a place on the line is as
// exact zoomed out as zoomed in (about 0.6 m per pixel at zoom 18).
const ROUTE_PROJECT_ZOOM = 18;
const ROUTE_METRES_PER_KM = 1000;

function cumulativeMetres(day) {
  // Metres from the start of the day to each point of its line, worked out once per day.
  if (!day.cumulative_m) {
    day.cumulative_m = [0];
    for (let i = 1; i < day.coordinates.length; i++) {
      const step = L.latLng(day.coordinates[i - 1]).distanceTo(day.coordinates[i]);
      day.cumulative_m.push(day.cumulative_m[i - 1] + step);
    }
  }
  return day.cumulative_m;
}

function projectedLine(day) {
  if (!day.projected) {
    day.projected = day.coordinates.map((point) => planView.map.project(point, ROUTE_PROJECT_ZOOM));
  }
  return day.projected;
}

function closestSegment(day, latlng) {
  // The segment of the day's line closest to latlng, and the place on it (projected).
  const point = planView.map.project(latlng, ROUTE_PROJECT_ZOOM);
  const line = projectedLine(day);
  let best = { index: 0, place: null, distance: Infinity };
  for (let i = 1; i < line.length; i++) {
    const place = L.LineUtil.closestPointOnSegment(point, line[i - 1], line[i]);
    const distance = place.distanceTo(point);
    if (distance < best.distance) {
      best = { index: i - 1, place, distance };
    }
  }
  return best;
}

function placeOnRoute(day, latlng) {
  // The place on the day's line nearest to latlng, and the km of the day before and after it.
  const segment = closestSegment(day, latlng);
  const place = planView.map.unproject(segment.place, ROUTE_PROJECT_ZOOM);
  const cumulative = cumulativeMetres(day);
  const along = cumulative[segment.index] + place.distanceTo(day.coordinates[segment.index]);
  const total = cumulative[cumulative.length - 1] || 1;
  const beforeKm = (day.distance_m * along) / total / ROUTE_METRES_PER_KM;
  return { latlng: place, beforeKm, afterKm: day.distance_m / ROUTE_METRES_PER_KM - beforeKm };
}
