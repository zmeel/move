// Draws every <canvas data-chart="..."> on the page with Chart.js.
// The server sends a small spec: kind (bar, line, scatter), title, labels, datasets
// (label, data, color, optional type, dashed, stack) and options y_title, x_title, stacked.
"use strict";

const FILL_OPACITY_HEX = "cc";
const LINE_WIDTH = 2;
const SCATTER_POINT_RADIUS = 3;
const MAX_X_TICKS = 12;

function fillColor(color) {
  return Array.isArray(color) ? color : color + FILL_OPACITY_HEX;
}

function chartDataset(spec, series) {
  const kind = series.type || spec.kind;
  const dataset = {
    label: series.label,
    data: series.data,
    borderColor: series.color,
    backgroundColor: kind === "line" ? series.color : fillColor(series.color),
    borderWidth: kind === "bar" ? 0 : LINE_WIDTH,
    pointRadius: kind === "scatter" ? SCATTER_POINT_RADIUS : 0,
    spanGaps: true,
  };
  if (series.type) dataset.type = series.type;
  if (series.dashed) Object.assign(dataset, { borderDash: [6, 4], borderWidth: 1 });
  if (series.stack) dataset.stack = series.stack;
  return dataset;
}

function axis(title, stacked, type) {
  const scale = { stacked: Boolean(stacked), title: { display: Boolean(title), text: title || "" } };
  if (type) scale.type = type;
  return scale;
}

function categoryAxis(spec) {
  const scale = axis(spec.x_title, spec.stacked);
  scale.ticks = { autoSkip: true, maxTicksLimit: MAX_X_TICKS, maxRotation: 0 };
  return scale;
}

function chartOptions(spec) {
  const single = spec.datasets.length === 1 && spec.kind !== "scatter";
  return {
    animation: false,
    locale: "nl-NL",
    maintainAspectRatio: false,
    plugins: {
      legend: { display: !single },
      title: { display: true, text: spec.title },
    },
    scales: {
      x: spec.kind === "scatter" ? axis(spec.x_title, false, "linear") : categoryAxis(spec),
      y: axis(spec.y_title, spec.stacked),
    },
    interaction: spec.kind === "scatter" ? { mode: "nearest" } : { mode: "index", intersect: false },
  };
}

function drawChart(canvas) {
  const spec = JSON.parse(canvas.dataset.chart);
  const datasets = spec.datasets.map((series) => chartDataset(spec, series));
  const data = spec.labels ? { labels: spec.labels, datasets } : { datasets };
  new Chart(canvas, { type: spec.kind, data, options: chartOptions(spec) });
}

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("canvas[data-chart]").forEach(drawChart);
});
