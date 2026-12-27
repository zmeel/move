// The page Inspiratie (inspiration.html): every route of the collection on a map. Choosing one,
// in the list or on the map, gives it a dark line in the middle with its start (A) and end (B),
// opens its actions and shows its elevation profile (inspiration_profile.js). With Street View on, a tap opens Google Maps
// there; on a route it snaps to the line (plan_street_view.js, which uses planView of
// plan_map.js, as symbolIcon here). Uses inspirationBand from inspiration_band.js, closestSegment
// from plan_geometry.js, and fetchJson, addOpenStreetMapTiles and textElement from common.js.
"use strict";

const COLLECTION_DEFAULT_CENTER = [52.2, 5.3]; // the Netherlands, while there are no routes
const COLLECTION_DEFAULT_ZOOM = 7;
const COLLECTION_FIT = { padding: [30, 30], animate: false };
const CHOSEN_STYLE = { color: "#1f2933", weight: 3, opacity: 0.9, interactive: false };
const ITEM_ANCHOR = "#inspiration-";
const collection = { map: null, bands: new Map(), chosen: null };

function markChosenItem(id) {
  for (const item of document.querySelectorAll(".archive-item")) {
    const isChosen = item.dataset.inspirationId === id;
    item.classList.toggle("selected", isChosen);
    item.querySelector(".archive-name").setAttribute("aria-expanded", String(isChosen));
  }
}

function endMarker(latlng, letter) {
  return L.marker(latlng, { icon: symbolIcon(letter, "reroute-edge"), interactive: false });
}

function drawChosenLine(lines) {
  // The start above the end: a round trip shows A.
  collection.chosen?.remove();
  const [start, end] = [lines[0][0], lines.at(-1).at(-1)];
  collection.chosen = L.layerGroup([
    L.polyline(lines, CHOSEN_STYLE), endMarker(end, "B"), endMarker(start, "A"),
  ]).addTo(collection.map);
}

function chooseInspiration(id) {
  markChosenItem(id);
  const band = collection.bands.get(id);
  drawChosenLine(band.getLatLngs());
  showInspirationProfile(id);
  return band;
}

function chooseFromList(id) {
  collection.map.fitBounds(chooseInspiration(id).getBounds(), COLLECTION_FIT);
}

function chooseFromMap(id) {
  chooseInspiration(id);
  document.getElementById(`inspiration-${id}`).scrollIntoView({ block: "nearest", behavior: "smooth" });
}

function routeParts(lines) {
  return lines.map((coordinates) => ({ coordinates }));
}

function closestPart(route, latlng) {
  // The stage nearest to the tap: Street View snaps to one line (plan_street_view.js).
  const distances = route.parts.map((part) => closestSegment(part, latlng).distance);
  return route.parts[distances.indexOf(Math.min(...distances))];
}

function onBandClick(route, event) {
  if (streetView.on) {
    openStreetView(closestPart(route, event.latlng), event.latlng);
  } else {
    chooseFromMap(String(route.id));
  }
}

function drawCollection(routes) {
  for (const route of routes) {
    route.parts = routeParts(route.coordinates);
    // Not bubbling: with Street View on, the map would open the same place again.
    const band = inspirationBand(collection.map, route, { bubblingMouseEvents: false });
    band.bindTooltip(textElement(route.name), { sticky: true });
    band.on("click", (event) => onBandClick(route, event));
    band.on("mousemove", (event) => showRoutePlaceOnProfile(route.id, event.latlng));
    band.on("mouseout", clearRoutePlace);
    collection.bands.set(String(route.id), band);
  }
}

function connectCollectionList() {
  document.querySelector(".inspiration-sidebar").classList.add("archive-ready");
  for (const item of document.querySelectorAll(".archive-item")) {
    const choose = () => chooseFromList(item.dataset.inspirationId);
    item.querySelector(".archive-name").addEventListener("click", choose);
  }
}

function showCollection() {
  // After saving, the route that was changed; else all of them.
  const linked = window.location.hash.startsWith(ITEM_ANCHOR) ? window.location.hash.slice(ITEM_ANCHOR.length) : "";
  if (collection.bands.has(linked)) {
    chooseFromList(linked);
  } else if (collection.bands.size > 0) {
    collection.map.fitBounds(L.featureGroup([...collection.bands.values()]).getBounds(), COLLECTION_FIT);
  }
}

async function initCollection() {
  const element = document.getElementById("inspiration-map");
  collection.map = L.map(element).setView(COLLECTION_DEFAULT_CENTER, COLLECTION_DEFAULT_ZOOM);
  const { routes } = await fetchJson(element.dataset.mapUrl);
  Object.assign(planView, { map: collection.map, days: routes });
  drawCollection(routes);
  initStreetView();
  connectCollectionList();
  showCollection();
  addOpenStreetMapTiles(collection.map); // only now: the map would first show the whole country
}

document.addEventListener("DOMContentLoaded", initCollection);
