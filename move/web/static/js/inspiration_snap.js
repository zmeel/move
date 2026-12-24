// The place on an inspiration route nearest to a tap: to take a stretch of it over into the
// route (plan_takeover.js) or to make it a new day (plan_draw.js). A tap counts when it lies on
// the yellow band or just beside it, also zoomed in and with a finger. Uses planView from
// plan_map.js, and closestSegment and ROUTE_PROJECT_ZOOM from plan_geometry.js.
"use strict";

const INSPIRATION_TAP_PX = 24; // half the band is 7: the rest is room for a finger

function inspirationLines(route) {
  // The parts of the route as lines plan_geometry.js can measure, made once per route.
  route.lines ??= route.coordinates.map((coordinates) => ({ coordinates }));
  return route.lines;
}

function nearestOnInspiration(route, latlng) {
  const segments = inspirationLines(route).map((line) => closestSegment(line, latlng));
  return segments.reduce((best, segment) => (segment.distance < best.distance ? segment : best));
}

function snapToInspiration(latlng, onlyId = null) {
  // { route, latlng } on the nearest route the plan shows, or only on that with onlyId; null
  // for a tap beside it.
  const routes = (planView.data.inspirations || []).filter((route) => onlyId === null || route.id === onlyId);
  const found = routes.map((route) => ({ route, segment: nearestOnInspiration(route, latlng) }));
  found.sort((one, other) => one.segment.distance - other.segment.distance);
  const reach = INSPIRATION_TAP_PX * planView.map.getZoomScale(ROUTE_PROJECT_ZOOM, planView.map.getZoom());
  if (found.length === 0 || found[0].segment.distance > reach) {
    return null;
  }
  return { route: found[0].route, latlng: planView.map.unproject(found[0].segment.place, ROUTE_PROJECT_ZOOM) };
}
