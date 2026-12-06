// A Leaflet layer that draws heatmap cells as glowing dots on one canvas.
// Each point is [lat, lon, intensity 0..1]. The intensity picks the colour from the gradient
// directly, so a busy route is brighter than a quiet one however many cells overlap. A wide,
// faint halo is added with "lighter" blending, so busy crossings glow the most.
// Needs Leaflet.
"use strict";

const GLOW_PALETTE_STEPS = 256;
const GLOW_HALO_SCALE = 2.5; // halo radius relative to the dot radius
const GLOW_HALO_ALPHA = 0.18;

function glowPalette(gradient) {
  const canvas = document.createElement("canvas");
  canvas.width = GLOW_PALETTE_STEPS;
  canvas.height = 1;
  const context = canvas.getContext("2d");
  const fill = context.createLinearGradient(0, 0, GLOW_PALETTE_STEPS, 0);
  Object.entries(gradient).forEach(([stop, color]) => fill.addColorStop(Number(stop), color));
  context.fillStyle = fill;
  context.fillRect(0, 0, GLOW_PALETTE_STEPS, 1);
  const pixels = context.getImageData(0, 0, GLOW_PALETTE_STEPS, 1).data;
  return Array.from({ length: GLOW_PALETTE_STEPS }, (_, i) => `rgb(${pixels.slice(4 * i, 4 * i + 3).join(",")})`);
}

function drawGlowDots(context, dots, radius, alpha) {
  context.globalAlpha = alpha;
  for (const dot of dots) {
    context.fillStyle = dot.color;
    context.beginPath();
    context.arc(dot.x, dot.y, radius, 0, 2 * Math.PI);
    context.fill();
  }
}

L.GlowLayer = L.Layer.extend({
  initialize(points, options) {
    L.setOptions(this, options);
    const palette = glowPalette(options.gradient);
    const sorted = [...points].sort((a, b) => a[2] - b[2]); // the busiest routes on top
    this._points = sorted.map(([lat, lon, intensity]) => ({
      latLng: L.latLng(lat, lon),
      color: palette[Math.round(intensity * (GLOW_PALETTE_STEPS - 1))],
    }));
  },

  onAdd(map) {
    this._canvas = L.DomUtil.create("canvas", "glow-layer leaflet-zoom-hide");
    this.getPane().appendChild(this._canvas);
    map.on("moveend resize", this._reset, this);
    this._reset();
  },

  onRemove(map) {
    map.off("moveend resize", this._reset, this);
    this._canvas.remove();
  },

  _reset() {
    const size = this._map.getSize();
    L.DomUtil.setPosition(this._canvas, this._map.containerPointToLayerPoint([0, 0]));
    this._canvas.width = size.x;
    this._canvas.height = size.y;
    const dots = this._points.map((point) => ({ ...this._map.latLngToContainerPoint(point.latLng), color: point.color }));
    const context = this._canvas.getContext("2d");
    context.globalCompositeOperation = "lighter";
    drawGlowDots(context, dots, this.options.radius * GLOW_HALO_SCALE, GLOW_HALO_ALPHA);
    context.globalCompositeOperation = "lighten"; // where dots overlap, the brightest colour wins
    drawGlowDots(context, dots, this.options.radius, 1);
  },
});
