// The inspiration routes a plan shows, on its maps: the plan, a day, the route editor and
// drawing a new day. A tap on a band counts as a tap on the map. The plan and drawing pages get
// a switch of their own; a day and the editor have one in "Routes op de kaart"
// (plan_route_layers.js). A name in the list zooms to its band. Loaded before plan_map_view.js
// and plan_draw.js, which set the view after this. Showing or hiding a route changes only what
// is new or gone (updateInspirations, from plan_inspiration_live.js). Uses planView, PLAN_FIT_PADDING_PX from
// plan_map.js, inspirationBand from inspiration_band.js and mapSwitch from map_switch.js.
"use strict";

const inspirationView = { bands: new Map(), box: null, checkbox: null };

function drawInspirations(routes) {
  // The bands of these routes: those already there stay as they are.
  const shown = new Set(routes.map((route) => String(route.id)));
  for (const [id, band] of inspirationView.bands) {
    if (!shown.has(id)) {
      band.remove();
      inspirationView.bands.delete(id);
    }
  }
  for (const route of routes.filter((each) => !inspirationView.bands.has(String(each.id)))) {
    const band = inspirationBand(planView.map, route);
    band.bindTooltip(textElement(`Inspiratie: ${route.name} · van ${route.owner}`), { sticky: true });
    band.getElement()?.removeAttribute("tabindex"); // no stop for the keyboard, no frame after a tap
    inspirationView.bands.set(String(route.id), band);
  }
}

function fitInspirations(bands) {
  const options = { padding: PLAN_FIT_PADDING_PX, animate: false };
  planView.map.fitBounds(L.featureGroup(bands).getBounds(), options);
}

function fitWithoutDays() {
  // A plan without days or waypoints yet: the inspiration is all there is to look at.
  const isEmpty = planView.dayLines.size === 0 && planView.markers.size === 0;
  if (isEmpty && inspirationView.bands.size > 0) {
    fitInspirations([...inspirationView.bands.values()]);
  }
}

function connectInspirationNames() {
  for (const button of document.querySelectorAll(".inspiration-name")) {
    button.addEventListener("click", () => {
      const band = inspirationView.bands.get(button.dataset.inspirationId);
      document.getElementById("plan-map").scrollIntoView({ block: "nearest" });
      fitInspirations([band]);
    });
  }
}

function showInspirationPane(shown) {
  const pane = planView.map.getPane(INSPIRATION_PANE);
  if (pane) {
    pane.style.display = shown ? "" : "none";
  }
}

function inspirationSwitch() {
  const control = L.control({ position: "topright" });
  control.onAdd = () => {
    const { box, checkbox } = mapSwitch({ className: "inspiration-control", icon: "💡", name: "Inspiratie" });
    Object.assign(inspirationView, { box, checkbox });
    checkbox.checked = true;
    checkbox.addEventListener("change", () => showInspirationPane(checkbox.checked));
    return box;
  };
  return control;
}

function updateInspirationSwitch(count, added) {
  // Hidden while there is nothing to switch; a route just added is always shown.
  if (typeof updateInspirationRow !== "undefined") {
    updateInspirationRow(count, added); // a day and the editor (plan_route_layers.js)
    return;
  }
  inspirationView.box.hidden = count === 0;
  if (added) {
    inspirationView.checkbox.checked = true;
    showInspirationPane(true);
  }
}

function updateInspirations(routes) {
  // After showing or hiding a route: the map keeps its view, unless it was empty.
  const before = inspirationView.bands.size;
  planView.data.inspirations = routes;
  drawInspirations(routes);
  updateInspirationSwitch(routes.length, routes.length > before);
  connectInspirationNames();
  if (before === 0) {
    fitWithoutDays();
  }
}

function initInspirations() {
  const routes = planView.data.inspirations || []; // a plan kept offline before this existed
  drawInspirations(routes);
  connectInspirationNames();
  if (!planView.keptView) {
    fitWithoutDays();
  }
  if (typeof initRouteLayers === "undefined") {
    inspirationSwitch().addTo(planView.map);
    updateInspirationSwitch(routes.length, false);
  }
}

document.addEventListener("plan-map-loaded", initInspirations);
