// Helpers shared by the pages with maps: fetching JSON from our API and the OpenStreetMap tiles.
"use strict";

const TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const TILE_ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>-bijdragers';
const TILE_MAX_ZOOM = 19;

async function fetchJson(url) {
  const response = await fetch(url, { credentials: "same-origin" });
  if (!response.ok) {
    throw new Error(`${url} gaf HTTP ${response.status}`);
  }
  return response.json();
}

function addOpenStreetMapTiles(map) {
  return L.tileLayer(TILE_URL, { maxZoom: TILE_MAX_ZOOM, attribution: TILE_ATTRIBUTION }).addTo(map);
}
