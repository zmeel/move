// A sample of each kind of line before its name in "Routes op de kaart" (plan_route_layers.js):
// a short stretch drawn as the map draws it, so you see which line is which. The route itself
// has the colour of the day.
"use strict";

const SAMPLE_WIDTH_PX = 28;
const SAMPLE_HEIGHT_PX = 10;
const SVG_NAMESPACE = "http://www.w3.org/2000/svg";
const LAYER_SAMPLES = {
  saved: [{ color: "#52606d", width: 10, opacity: 0.25 }],
  dayRoute: [{ color: "#1f2933", width: 8 }, { color: "#ffffff", width: 4 }],
  alternatives: [{ color: "#334e68", width: 3, dash: "1 5", cap: "round" }],
  otherDays: [{ color: "#9aa5b1", width: 3, opacity: 0.6 }],
  inspiration: [{ color: INSPIRATION_COLOR, width: 10, opacity: 0.6 }],
  archive: [{ color: "#616e7c", width: 3, dash: "6 4" }],
};

function sampleStroke({ color, width, opacity = 1, dash = "", cap = "butt" }) {
  const line = document.createElementNS(SVG_NAMESPACE, "line");
  const middle = SAMPLE_HEIGHT_PX / 2;
  const attributes = {
    x1: 2, y1: middle, x2: SAMPLE_WIDTH_PX - 2, y2: middle, stroke: color, "stroke-width": width,
    "stroke-opacity": opacity, "stroke-dasharray": dash, "stroke-linecap": cap,
  };
  for (const [name, value] of Object.entries(attributes)) {
    line.setAttribute(name, value);
  }
  return line;
}

function routeLayerSample(key) {
  const ownColor = planView.data.days[0]?.color || "#1f2933";
  const strokes = LAYER_SAMPLES[key] || [{ color: ownColor, width: 4 }];
  const svg = document.createElementNS(SVG_NAMESPACE, "svg");
  svg.setAttribute("class", "route-layer-sample");
  svg.setAttribute("viewBox", `0 0 ${SAMPLE_WIDTH_PX} ${SAMPLE_HEIGHT_PX}`);
  svg.setAttribute("aria-hidden", "true");
  svg.append(...strokes.map(sampleStroke));
  return svg;
}
