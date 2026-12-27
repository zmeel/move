// Helpers shared by the pages with maps: fetching JSON from our API and the OpenStreetMap tiles.
"use strict";

const TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const TILE_ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>-bijdragers';
const TILE_MAX_ZOOM = 19;
const TILE_REFERRER_POLICY = "strict-origin-when-cross-origin";

async function fetchJson(url, options = {}) {
  const response = await fetch(url, { credentials: "same-origin", ...options });
  if (!response.ok) {
    throw new Error(`${url} gaf HTTP ${response.status}`);
  }
  return response.json();
}

const jsonRequests = new Map();

function fetchJsonOnce(url) {
  // Two parts of a page that need the same data share one request.
  if (!jsonRequests.has(url)) {
    jsonRequests.set(url, fetchJson(url).catch((error) => {
      jsonRequests.delete(url); // a later attempt may succeed
      throw error;
    }));
  }
  return jsonRequests.get(url);
}

function forgetJson(url) {
  // The data changed: the next fetchJsonOnce asks the server again.
  jsonRequests.delete(url);
}

function addOpenStreetMapTiles(map) {
  // The tile usage policy requires a Referer; send the origin, whatever the page's policy.
  // crossOrigin: the tile server allows it, and the service worker then sees a normal answer
  // with a status and size instead of an opaque one, which browsers count as megabytes.
  const options = {
    maxZoom: TILE_MAX_ZOOM,
    attribution: TILE_ATTRIBUTION,
    referrerPolicy: TILE_REFERRER_POLICY,
    crossOrigin: true,
  };
  return L.tileLayer(TILE_URL, options).addTo(map);
}

// Leaflet puts a string tooltip or popup into the page as HTML. Text typed by people (names
// of plans, sports, workouts) goes in as a text node instead, so it can never run as script.
function textElement(text) {
  const element = document.createElement("span");
  element.textContent = text;
  return element;
}
