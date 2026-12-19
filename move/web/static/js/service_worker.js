// Service worker of Move, served at /sw.js so it controls every page. It keeps plans usable
// without a connection:
// - pages and data of plans: from the network first, and kept; only when the network fails the
//   kept copy. A slow network is waited for: a kept copy then could hide what was just saved;
// - static files with a fingerprint (?v=): from the cache first, one copy per file;
// - map tiles that were shown: kept, and used without a connection. Tiles are never fetched
//   ahead: the OpenStreetMap tile policy forbids bulk downloading;
// - any other page without a connection: the page /offline (and its script), with the plans
//   kept offline.
// Logging out removes the kept plans and tiles: they belong to the person logged in. A page
// of someone else asks for the same (pwa.js), so a session that ended without logging out
// does not show its plans to the next person; a failed login removes nothing.
"use strict";

const STATIC_CACHE = "move-static";
const PLAN_CACHE = "move-plans"; // also emptied by pwa.js
const TILE_CACHE = "move-tiles"; // also emptied by pwa.js
const OFFLINE_PAGE = "/offline";
const OFFLINE_SCRIPT = "/static/js/offline.js"; // the page's script, without a fingerprint
const TILE_HOST = "tile.openstreetmap.org";
const PLAN_PATH = /^\/(api\/)?plans(\/|$)/; // /plans, /plans/3/days/5, /api/plans/3/map
const EDITOR_PATH = /\/(editor|draw)(\/|$)/; // the route editor and drawing a day: online only
const LOGOUT_PATH = "/logout";
// Most answers kept per cache, oldest out first. Tiles are about 20 kB, plan pages and data
// mostly less than 1 MB; a plan with ten days is about 25 answers.
const MAX_KEPT = { [TILE_CACHE]: 3000, [PLAN_CACHE]: 500 };
const TRIM_EVERY = 50; // answers kept between two trims of a cache
const keptSinceTrim = {};

self.addEventListener("install", (event) => {
  const keepOfflinePage = caches.open(STATIC_CACHE)
    .then((cache) => cache.addAll([OFFLINE_PAGE, OFFLINE_SCRIPT]));
  event.waitUntil(keepOfflinePage.then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET") {
    forgetOnLogout(event, url);
  } else if (url.hostname === TILE_HOST) {
    event.respondWith(networkFirst(event, TILE_CACHE));
  } else if (url.origin !== self.location.origin) {
    return; // other sites: the browser as usual
  } else if (url.pathname.startsWith("/static/")) {
    event.respondWith(url.searchParams.has("v") ? cacheFirst(event) : networkFirst(event, STATIC_CACHE));
  } else if (PLAN_PATH.test(url.pathname) && !EDITOR_PATH.test(url.pathname)) {
    event.respondWith(networkFirst(event, PLAN_CACHE));
  } else if (event.request.mode === "navigate") {
    event.respondWith(fetch(event.request).catch(offlinePage));
  }
});

function forgetOnLogout(event, url) {
  if (url.origin === self.location.origin && url.pathname === LOGOUT_PATH) {
    event.waitUntil(forgetKeptPlans());
  }
}

function forgetKeptPlans() {
  return Promise.all([caches.delete(PLAN_CACHE), caches.delete(TILE_CACHE)]);
}

function isKeepable(response) {
  // Not a redirect: that is mostly to the login page. Tiles are fetched with CORS (common.js),
  // so they have a status too; opaque answers are not kept, as browsers count each as megabytes.
  return response.ok && !response.redirected;
}

async function networkFirst(event, cacheName) {
  const request = event.request;
  try {
    const response = await fetch(request);
    if (isKeepable(response)) {
      event.waitUntil(keep(cacheName, request, response.clone()));
    }
    return response;
  } catch (error) {
    const kept = await caches.match(request, { cacheName });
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
  keptSinceTrim[cacheName] = (keptSinceTrim[cacheName] || 0) + 1;
  if (cacheName in MAX_KEPT && keptSinceTrim[cacheName] >= TRIM_EVERY) {
    keptSinceTrim[cacheName] = 0;
    const keys = await cache.keys(); // oldest first
    const surplus = Math.max(0, keys.length - MAX_KEPT[cacheName]);
    await Promise.all(keys.slice(0, surplus).map((key) => cache.delete(key)));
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
