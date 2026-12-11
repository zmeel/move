// Every page: start the service worker (service_worker.js, at /sw.js), say so when there is no
// connection, and stop a form from being sent without one, so typed text is not lost (the notes
// editor keeps its draft). What Move kept in this browser belongs to one person: logging out
// removes it, and so does a page of someone else (a session that ended without logging out).
"use strict";

const MOVE_STORAGE_PREFIX = "move."; // drafts of notes, plans kept offline, split mode
const OWNER_KEY = "move.user"; // who the kept data belongs to
const PERSONAL_CACHES = ["move-plans", "move-tiles"]; // as named in service_worker.js
const OFFLINE_TEXT = "Geen verbinding: je ziet de bewaarde versie. Opslaan kan weer zodra je verbinding hebt.";
const NOT_SENT_TEXT = "Geen verbinding: dit is niet opgeslagen. Probeer het opnieuw zodra je verbinding hebt.";

function startServiceWorker() {
  // Browsers only allow service workers on https (and on localhost while developing).
  if ("serviceWorker" in navigator && window.isSecureContext) {
    navigator.serviceWorker.register("/sw.js").catch((error) => console.error(error));
  }
}

function offlineBanner() {
  let banner = document.getElementById("offline-banner");
  if (!banner) {
    banner = document.createElement("div");
    banner.id = "offline-banner";
    banner.className = "offline-banner";
    banner.setAttribute("role", "status");
    document.body.prepend(banner);
  }
  return banner;
}

function showConnection(text = OFFLINE_TEXT) {
  const banner = offlineBanner();
  banner.textContent = text;
  banner.hidden = navigator.onLine;
}

function forgetStoredData() {
  for (const storage of [localStorage, sessionStorage]) {
    Object.keys(storage).filter((key) => key.startsWith(MOVE_STORAGE_PREFIX)).forEach((key) => storage.removeItem(key));
  }
}

function forgetOtherPersonsData() {
  // Runs before any page script reads a draft: those wait for DOMContentLoaded.
  const user = document.body.dataset.user;
  if (!user || localStorage.getItem(OWNER_KEY) === user) {
    return;
  }
  forgetStoredData();
  PERSONAL_CACHES.forEach((name) => window.caches?.delete(name));
  localStorage.setItem(OWNER_KEY, user);
}

function onSubmit(event) {
  // Capturing, before the form's own listeners: an unsent form must not clear a draft.
  if (!navigator.onLine) {
    event.preventDefault();
    event.stopPropagation();
    showConnection(NOT_SENT_TEXT);
  } else if (new URL(event.target.action, location.href).pathname === "/logout") {
    try {
      forgetStoredData();
    } catch (error) {
      console.error(error);
    }
  }
}

function initPwa() {
  startServiceWorker();
  showConnection();
  window.addEventListener("online", () => showConnection());
  window.addEventListener("offline", () => showConnection());
  document.addEventListener("submit", onSubmit, true);
}

try {
  forgetOtherPersonsData();
} catch (error) {
  console.error(error); // storage can be switched off; the page still works
}
document.addEventListener("DOMContentLoaded", initPwa);
