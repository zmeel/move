// Plan page: "Offline bewaren" keeps this plan, the pages of all its days, the overview of plans,
// their map and profile data and the files those pages load, so they open without a connection.
// Everything is fetched through the service worker (service_worker.js), which keeps what passes.
// Map tiles are not fetched ahead (the OpenStreetMap tile policy forbids bulk downloading): the
// parts of the map that were looked at stay available. The page /offline lists the kept plans.
// Uses planMapUrl (plan_map.js), planProfileUrl (plan_profile.js) and planSurfacesUrl
// (plan_surfaces.js).
"use strict";

const OFFLINE_PLANS_KEY = "move.offline.plans"; // [{id, name, savedAt}]
const OVERVIEW_DATA_URL = "/api/plans/overview"; // fetched by plans_overview.js
const OFFLINE_DATE = new Intl.DateTimeFormat("nl-NL", { dateStyle: "short", timeStyle: "short" });

function keptPlans() {
  try {
    return JSON.parse(localStorage.getItem(OFFLINE_PLANS_KEY)) || [];
  } catch (error) {
    console.error(error);
    return [];
  }
}

function rememberKeptPlan(id, name) {
  const plans = keptPlans().filter((plan) => plan.id !== id);
  plans.push({ id, name, savedAt: OFFLINE_DATE.format(new Date()) });
  localStorage.setItem(OFFLINE_PLANS_KEY, JSON.stringify(plans));
}

async function fetchToKeep(url) {
  const response = await fetch(url, { credentials: "same-origin" });
  if (!response.ok || response.redirected) {
    throw new Error(`${url} gave ${response.status}`); // mostly: logged out meanwhile
  }
  return response;
}

function filesOfPage(page) {
  // The scripts, stylesheets and icons a page loads, and the data its map, profile and surface
  // switch fetch.
  const elements = page.querySelectorAll("script[src], link[rel=stylesheet], link[rel=icon]");
  const files = [...elements].map((element) => element.getAttribute("src") || element.getAttribute("href"));
  const map = page.getElementById("plan-map");
  if (map) {
    const { planId, dayId } = map.dataset;
    files.push(planMapUrl(planId, map.dataset), planProfileUrl(planId, dayId), planSurfacesUrl(planId, dayId));
  }
  return files;
}

async function keepPage(url, kept) {
  const html = await (await fetchToKeep(url)).text();
  const page = new DOMParser().parseFromString(html, "text/html");
  for (const file of filesOfPage(page).filter((file) => !kept.has(file))) {
    await fetchToKeep(file); // one at a time: Move runs on a small server
    kept.add(file);
  }
}

function pagesOfPlan() {
  const days = [...document.querySelectorAll(".day-page-link")].map((link) => link.getAttribute("href"));
  return [location.pathname, ...days, "/plans"];
}

function showKept(box) {
  const plan = keptPlans().find((kept) => kept.id === box.dataset.planId);
  box.querySelector(".plan-offline-status").textContent = plan
    ? `Offline bewaard op ${plan.savedAt}. Kaartdelen die je hebt bekeken, blijven ook beschikbaar.`
    : "";
}

async function keepPages(status) {
  const pages = pagesOfPlan();
  const kept = new Set([OVERVIEW_DATA_URL]);
  await fetchToKeep(OVERVIEW_DATA_URL);
  for (const [index, page] of pages.entries()) {
    status.textContent = `Bewaren… ${index + 1} van ${pages.length}`;
    await keepPage(page, kept);
  }
}

async function keepPlanOffline(box) {
  const button = box.querySelector("button");
  const status = box.querySelector(".plan-offline-status");
  button.disabled = true;
  try {
    await keepPages(status);
    rememberKeptPlan(box.dataset.planId, box.dataset.planName);
    showKept(box);
  } catch (error) {
    console.error(error);
    status.textContent = "Bewaren mislukt. Probeer het opnieuw met een goede verbinding.";
  } finally {
    button.disabled = false;
  }
}

function onKeepClick(box) {
  if (!navigator.serviceWorker.controller) {
    const status = box.querySelector(".plan-offline-status");
    status.textContent = "Move wordt nog klaargezet voor offline gebruik. Laad de pagina opnieuw en probeer het nog eens.";
    return;
  }
  keepPlanOffline(box);
}

function initPlanOffline() {
  const box = document.querySelector(".plan-offline");
  if (!box || !("serviceWorker" in navigator)) {
    return;
  }
  box.hidden = false;
  if (!window.isSecureContext) {
    box.querySelector("button").disabled = true;
    box.querySelector(".plan-offline-status").textContent = "Offline bewaren werkt alleen via https.";
    return;
  }
  showKept(box);
  box.querySelector("button").addEventListener("click", () => onKeepClick(box));
}

document.addEventListener("DOMContentLoaded", initPlanOffline);
