// The inspiration routes a plan shows, on its maps: the plan, a day, the route editor and
// drawing a new day. A tap on a band counts as a tap on the map. The plan and drawing pages get
// a switch of their own; a day and the editor have one in "Routes op de kaart"
// (plan_route_layers.js). A name in the list zooms to its band. Loaded before plan_map_view.js
// and plan_draw.js, which set the view after this. Uses planView, PLAN_FIT_PADDING_PX from
// plan_map.js, inspirationBand from inspiration_band.js and mapSwitch from map_switch.js.
"use strict";

const inspirationView = { bands: new Map() };

function drawInspirations(routes) {
  for (const route of routes) {
    const band = inspirationBand(planView.map, route);
    band.bindTooltip(textElement(`Inspiratie: ${route.name} · van ${route.owner}`), { sticky: true });
    inspirationView.bands.set(String(route.id), band);
  }
}

function fitInspirations(bands) {
  const options = { padding: PLAN_FIT_PADDING_PX, animate: false };
  planView.map.fitBounds(L.featureGroup(bands).getBounds(), options);
}

function fitWithoutDays() {
  // A plan without days or waypoints yet: the inspiration is all there is to look at.
  if (planView.dayLines.size === 0 && planView.markers.size === 0) {
    fitInspirations([...inspirationView.bands.values()]);
  }
}

function connectInspirationNames() {
  for (const button of document.querySelectorAll(".inspiration-name")) {
    const band = inspirationView.bands.get(button.dataset.inspirationId);
    button.addEventListener("click", () => {
      document.getElementById("plan-map").scrollIntoView({ block: "nearest" });
      fitInspirations([band]);
    });
  }
}

function inspirationSwitch() {
  const control = L.control({ position: "topright" });
  control.onAdd = () => {
    const { box, checkbox } = mapSwitch({ className: "inspiration-control", icon: "💡", name: "Inspiratie" });
    checkbox.checked = true;
    checkbox.addEventListener("change", () => {
      planView.map.getPane(INSPIRATION_PANE).style.display = checkbox.checked ? "" : "none";
    });
    return box;
  };
  return control;
}

function initInspirations() {
  const routes = planView.data.inspirations || []; // a plan kept offline before this existed
  if (routes.length === 0) {
    return;
  }
  drawInspirations(routes);
  connectInspirationNames();
  fitWithoutDays();
  if (typeof initRouteLayers === "undefined") {
    inspirationSwitch().addTo(planView.map);
  }
}

document.addEventListener("plan-map-loaded", initInspirations);
