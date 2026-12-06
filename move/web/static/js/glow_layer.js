// A Leaflet layer that draws heatmap segments as glowing lines on one canvas.
// Each segment is [start lat, start lon, end lat, end lon, intensity 0..1]. The intensity picks
// the colour from the gradient directly, so a busy route is brighter than a quiet one. Segments
// of the same colour are stroked as one path, so where they join no seams or dots show. A wide,
// faint halo is added with "lighter" blending, so busy crossings glow the most. The canvas has
// the pixel density of the screen, so lines stay sharp on high-resolution (retina) screens.
// Needs Leaflet.
"use strict";

const GLOW_PALETTE_STEPS = 64; // colours; fewer colours means fewer, longer paths
const GLOW_HALO_WIDTH_SCALE = 4; // halo width relative to the line width
const GLOW_HALO_ALPHA = 0.22;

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

function segmentsByColor(segments) {
  const groups = Array.from({ length: GLOW_PALETTE_STEPS }, () => []);
  for (const [startLat, startLon, endLat, endLon, intensity] of segments) {
    const index = Math.round(intensity * (GLOW_PALETTE_STEPS - 1));
    groups[index].push([L.latLng(startLat, startLon), L.latLng(endLat, endLon)]);
  }
  return groups;
}

function strokeGroups(context, groups, palette, width, alpha) {
  Object.assign(context, { globalAlpha: alpha, lineWidth: width, lineCap: "round", lineJoin: "round" });
  groups.forEach((group, index) => {
    if (group.length === 0) {
      return;
    }
    context.strokeStyle = palette[index]; // in order of the palette: the busiest routes on top
    context.beginPath();
    for (const [start, end] of group) {
      context.moveTo(start.x, start.y);
      context.lineTo(end.x, end.y);
    }
    context.stroke();
  });
}

L.GlowLayer = L.Layer.extend({
  initialize(segments, options) {
    L.setOptions(this, options); // width (px) and gradient
    this._palette = glowPalette(options.gradient);
    this._groups = segmentsByColor(segments);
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

  _prepareCanvas() {
    const size = this._map.getSize();
    const ratio = window.devicePixelRatio || 1;
    L.DomUtil.setPosition(this._canvas, this._map.containerPointToLayerPoint([0, 0]));
    Object.assign(this._canvas, { width: Math.round(size.x * ratio), height: Math.round(size.y * ratio) });
    Object.assign(this._canvas.style, { width: `${size.x}px`, height: `${size.y}px` });
    const context = this._canvas.getContext("2d");
    context.setTransform(ratio, 0, 0, ratio, 0, 0); // draw in CSS pixels
    return context;
  },

  _reset() {
    const context = this._prepareCanvas();
    const toPoint = (latLng) => this._map.latLngToContainerPoint(latLng);
    const groups = this._groups.map((group) => group.map(([start, end]) => [toPoint(start), toPoint(end)]));
    context.globalCompositeOperation = "lighter";
    strokeGroups(context, groups, this._palette, this.options.width * GLOW_HALO_WIDTH_SCALE, GLOW_HALO_ALPHA);
    context.globalCompositeOperation = "source-over";
    strokeGroups(context, groups, this._palette, this.options.width, 1);
  },
});
