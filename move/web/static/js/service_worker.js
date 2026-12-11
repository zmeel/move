// Service worker of Move, served at /sw.js so it controls every page. It keeps plans usable
// without a connection:
// - pages and data of plans: from the network first, and kept; without a connection (or when the
//   network is too slow and a copy exists) the kept copy;
// - static files with a fingerprint (?v=): from the cache first, one copy per file;
// - map tiles that were shown: kept, and used without a connection. Tiles are never fetched
//   ahead: the OpenStreetMap tile policy forbids bulk downloading;
// - any other page without a connection: the page /offline, with the plans kept offline.
// Logging in or out removes the kept plans and tiles: they belong to the person logged in.
"use strict";

const STATIC_CACHE = "move-static";
const PLAN_CACHE = "move-plans";
const TILE_CACHE = "move-tiles";
const OFFLINE_PAGE = "/offline";
const TILE_HOST = "tile.openstreetmap.org";
const PLAN_PATH = /^\/(api\/)?plans(\/|$)/; // /plans, /plans/3/days/5, /api/plans/3/map
const SESSION_PATHS = ["/login", "/logout"];
const MAX_TILES = 3000; // about 50 MB
const TRIM_EVERY = 50; // tiles kept between two trims
const SLOW_NETWORK_MS = 6000; // then the kept copy, if there is one
let tilesSinceTrim = 0;

self.addEventListener("install", (event) => {
  const keepOfflinePage = caches.open(STATIC_CACHE).then((cache) => cache.add(OFFLINE_PAGE));
  event.waitUntil(keepOfflinePage.then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET") {
    forgetOnSessionChange(event, url);
  } else if (url.hostname === TILE_HOST) {
    event.respondWith(networkFirst(event, TILE_CACHE));
  } else if (url.origin !== self.location.origin) {
    return; // other sites: the browser as usual
  } else if (url.pathname.startsWith("/static/")) {
    event.respondWith(url.searchParams.has("v") ? cacheFirst(event) : networkFirst(event, STATIC_CACHE));
  } else if (PLAN_PATH.test(url.pathname)) {
    event.respondWith(networkFirst(event, PLAN_CACHE));
  } else if (event.request.mode === "navigate") {
    event.respondWith(fetch(event.request).catch(offlinePage));
  }
});

function forgetOnSessionChange(event, url) {
  if (url.origin === self.location.origin && SESSION_PATHS.includes(url.pathname)) {
    event.waitUntil(Promise.all([caches.delete(PLAN_CACHE), caches.delete(TILE_CACHE)]));
  }
}

function isKeepable(response) {
  // Tiles from another site are opaque (status unknown); a redirect is mostly to the login page.
  return response.type === "opaque" || (response.ok && !response.redirected);
}

function slowNetwork() {
  return new Promise((resolve, reject) => {
    setTimeout(() => reject(new Error("The network is too slow")), SLOW_NETWORK_MS);
  });
}

async function networkFirst(event, cacheName) {
  const request = event.request;
  const kept = await caches.match(request, { cacheName });
  try {
    const fetching = fetch(request);
    const response = await (kept ? Promise.race([fetching, slowNetwork()]) : fetching);
    if (isKeepable(response)) {
      event.waitUntil(keep(cacheName, request, response.clone()));
    }
    return response;
  } catch (error) {
    if (kept) {
      return kept;
    }
    if (request.mode === "navigate") {
      return offlinePage();
    }
    throw error;
  }
}

async function keep(cacheName, request, response) {
  const cache = await caches.open(cacheName);
  await cache.put(request, response);
  if (cacheName === TILE_CACHE && ++tilesSinceTrim >= TRIM_EVERY) {
    tilesSinceTrim = 0;
    const keys = await cache.keys(); // oldest first
    await Promise.all(keys.slice(0, Math.max(0, keys.length - MAX_TILES)).map((key) => cache.delete(key)));
  }
}

async function cacheFirst(event) {
  const kept = await caches.match(event.request, { cacheName: STATIC_CACHE });
  if (kept) {
    return kept;
  }
  const response = await fetch(event.request);
  if (response.ok) {
    event.waitUntil(keepOneVersion(event.request, response.clone()));
  }
  return response;
}

async function keepOneVersion(request, response) {
  // A new fingerprint replaces the copy of the older version of the same file.
  const cache = await caches.open(STATIC_CACHE);
  const path = new URL(request.url).pathname;
  const older = (await cache.keys()).filter((key) => new URL(key.url).pathname === path);
  await Promise.all(older.map((key) => cache.delete(key)));
  await cache.put(request, response);
}

async function offlinePage() {
  const kept = await caches.match(OFFLINE_PAGE, { cacheName: STATIC_CACHE });
  const text = "Geen verbinding met Move.";
  return kept || new Response(text, { status: 503, headers: { "Content-Type": "text/plain; charset=utf-8" } });
}
