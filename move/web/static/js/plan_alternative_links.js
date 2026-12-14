// The alternatives on the page of a day (_plan_day_alternatives.html) and their lines on the map
// (plan_route_layers.js): pointing at an alternative in the list (or reaching it with the
// keyboard) brings its line to the front, full and wide; a tap on its line marks it in the list
// and scrolls there. In a mode of the map (Street View, splitting, a waypoint) a tap is the mode's.
"use strict";

const ALTERNATIVE_SHOWN_STYLE = { weight: 6, opacity: 1, dashArray: null };

function showAlternative(id, shown) {
  const line = routeLayers.alternatives.get(id);
  if (!line) {
    return;
  }
  line.setStyle(shown ? ALTERNATIVE_SHOWN_STYLE : ALTERNATIVE_STYLE);
  if (shown) {
    line.bringToFront();
  }
}

function mapInMode() {
  return [...planView.map.getContainer().classList].some((name) => name.endsWith("-mode"));
}

function markAlternative(id) {
  for (const item of document.querySelectorAll(".alternative-list li[data-alternative-id]")) {
    item.classList.toggle("selected", item.dataset.alternativeId === id);
  }
  const item = document.querySelector(`.alternative-list li[data-alternative-id="${id}"]`);
  item?.scrollIntoView({ block: "nearest", behavior: "smooth" });
}

function connectAlternative(item) {
  const id = item.dataset.alternativeId;
  for (const [on, shown] of [["mouseenter", true], ["mouseleave", false], ["focusin", true], ["focusout", false]]) {
    item.addEventListener(on, () => showAlternative(id, shown));
  }
  routeLayers.alternatives.get(id)?.on("click", () => {
    if (!mapInMode()) {
      markAlternative(id);
    }
  });
}

function initAlternativeLinks() {
  document.querySelectorAll(".alternative-list li[data-alternative-id]").forEach(connectAlternative);
}

document.addEventListener("plan-map-loaded", initAlternativeLinks);
