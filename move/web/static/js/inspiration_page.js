// The page Inspiratie (inspiration.html): every route of the collection on a map. Choosing one,
// in the list or on the map, gives it a dark line in the middle and opens its actions. Uses
// inspirationBand from inspiration_band.js, and fetchJson, addOpenStreetMapTiles and textElement
// from common.js.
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

function chooseInspiration(id) {
  collection.chosen?.remove();
  markChosenItem(id);
  const band = collection.bands.get(id);
  collection.chosen = L.polyline(band.getLatLngs(), CHOSEN_STYLE).addTo(collection.map);
  return band;
}

function chooseFromList(id) {
  collection.map.fitBounds(chooseInspiration(id).getBounds(), COLLECTION_FIT);
}

function chooseFromMap(id) {
  chooseInspiration(id);
  document.getElementById(`inspiration-${id}`).scrollIntoView({ block: "nearest", behavior: "smooth" });
}

function drawCollection(routes) {
  for (const route of routes) {
    const id = String(route.id);
    const band = inspirationBand(collection.map, route);
    band.bindTooltip(textElement(route.name), { sticky: true });
    band.on("click", () => chooseFromMap(id));
    collection.bands.set(id, band);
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
  addOpenStreetMapTiles(collection.map);
  drawCollection((await fetchJson(element.dataset.mapUrl)).routes);
  connectCollectionList();
  showCollection();
}

document.addEventListener("DOMContentLoaded", initCollection);
