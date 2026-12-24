// Planning overview: every plan on one map, each in its own colour. A click on a plan's
// route opens it; hovering a plan in the list or on the map makes it stand out in both.
// Needs common.js (fetchJson, addOpenStreetMapTiles).
"use strict";

const OVERVIEW_DEFAULT_CENTER = [52.2, 5.3]; // the Netherlands, while no plan has routes
const OVERVIEW_DEFAULT_ZOOM = 7;
const OVERVIEW_FIT_PADDING_PX = [30, 30];
const OVERVIEW_LINE_WEIGHT = 4;
const OVERVIEW_HIGHLIGHT_WEIGHT = 7;
const OVERVIEW_HIT_WEIGHT = 16; // an invisible wide line, so a route is easy to tap
const overview = { map: null, lines: new Map() };

function highlightPlan(planId, isOn) {
  const weight = isOn ? OVERVIEW_HIGHLIGHT_WEIGHT : OVERVIEW_LINE_WEIGHT;
  (overview.lines.get(planId) || []).forEach((line) => {
    line.setStyle({ weight });
    if (isOn) line.bringToFront();
  });
  const item = document.querySelector(`.plan-list li[data-plan-id="${planId}"]`);
  if (item) item.classList.toggle("highlighted", isOn);
}

function drawPlan(plan) {
  const planId = String(plan.id);
  const style = { color: plan.color, weight: OVERVIEW_LINE_WEIGHT, opacity: 0.85, interactive: false };
  overview.lines.set(planId, plan.lines.map((line) => L.polyline(line, style).addTo(overview.map)));
  const hitArea = L.polyline(plan.lines, { opacity: 0, weight: OVERVIEW_HIT_WEIGHT });
  hitArea.bindTooltip(textElement(`${plan.name} · ${plan.size}`), { sticky: true });
  hitArea.on("click", () => { window.location.href = plan.url; });
  hitArea.on("mouseover", () => highlightPlan(planId, true));
  hitArea.on("mouseout", () => highlightPlan(planId, false));
  hitArea.addTo(overview.map);
}

function fitAllPlans() {
  const lines = [...overview.lines.values()].flat();
  if (lines.length > 0) {
    overview.map.fitBounds(L.featureGroup(lines).getBounds(), { padding: OVERVIEW_FIT_PADDING_PX, animate: false });
  }
}

function connectPlanList() {
  for (const item of document.querySelectorAll(".plan-list li")) {
    item.addEventListener("mouseenter", () => highlightPlan(item.dataset.planId, true));
    item.addEventListener("mouseleave", () => highlightPlan(item.dataset.planId, false));
  }
}

async function loadOverview() {
  const data = await fetchJson("/api/plans/overview");
  data.plans.forEach(drawPlan);
  fitAllPlans();
}

function initOverviewMap() {
  const element = document.getElementById("plans-map");
  if (!element) {
    return;
  }
  overview.map = L.map(element).setView(OVERVIEW_DEFAULT_CENTER, OVERVIEW_DEFAULT_ZOOM);
  connectPlanList();
  // The map only after the view is set: it would first show the whole country.
  loadOverview().catch((error) => console.error(error)).finally(() => addOpenStreetMapTiles(overview.map));
}

document.addEventListener("DOMContentLoaded", initOverviewMap);
