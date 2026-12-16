// Draws every <canvas data-chart="..."> on the page with Chart.js.
// The server sends a small spec: kind (bar, line, scatter), title, labels, datasets
// (label, data, color, optional type, dashed, stack, point_colors, point_sizes, hollow, gaps: a
// missing value breaks the line instead of being bridged) and options
// y_title, x_title, stacked, x_dates with time_zone (x in ms since 1970, shown as a date) and
// links (one URL per data index: a click on a point or bar opens it), per chart or per series.
"use strict";

const FILL_OPACITY_HEX = "cc";
const LINE_WIDTH = 2;
const SCATTER_POINT_RADIUS = 3;
const HOLLOW_POINT_BORDER_WIDTH = 1.5;
const MAX_X_TICKS = 12;

function fillColor(color) {
  return Array.isArray(color) ? color : color + FILL_OPACITY_HEX;
}

// Open circles: a point behind another one stays visible (the legend box too).
function hollowPoints(dataset) {
  dataset.backgroundColor = "transparent";
  dataset.pointBackgroundColor = "transparent";
  dataset.pointBorderWidth = HOLLOW_POINT_BORDER_WIDTH;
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
  if (series.gaps) dataset.spanGaps = false;
  pointStyle(dataset, series);
  return dataset;
}

// Colours and sizes per point, and open circles.
function pointStyle(dataset, series) {
  if (series.point_colors) {
    dataset.pointBackgroundColor = series.point_colors;
    dataset.pointBorderColor = series.point_colors;
  }
  if (series.point_sizes) dataset.pointRadius = series.point_sizes;
  if (series.hollow) hollowPoints(dataset);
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

function dateAxis(spec, options) {
  const format = new Intl.DateTimeFormat("nl-NL", {
    day: "numeric", month: "short", year: "numeric", timeZone: spec.time_zone,
  });
  options.scales.x.ticks = { callback: (value) => format.format(new Date(value)) };
  options.plugins.tooltip = {
    callbacks: {
      title: (items) => format.format(new Date(items[0].parsed.x)),
      label: (item) => `${item.dataset.label}: ${item.formattedValue}`,
    },
  };
}

// The URL of the clicked point: from the series' own links, else from the chart's links.
function openLink(spec) {
  return (event, elements) => {
    if (!elements.length) return;
    const { datasetIndex, index } = elements[0];
    const links = spec.datasets[datasetIndex].links || spec.links;
    if (links) window.location.href = links[index];
  };
}

function hasLinks(spec) {
  return Boolean(spec.links) || spec.datasets.some((series) => series.links);
}

function drawChart(canvas) {
  const spec = JSON.parse(canvas.dataset.chart);
  const datasets = spec.datasets.map((series) => chartDataset(spec, series));
  const data = spec.labels ? { labels: spec.labels, datasets } : { datasets };
  const options = chartOptions(spec);
  if (spec.x_dates) dateAxis(spec, options);
  if (hasLinks(spec)) options.onClick = openLink(spec);
  new Chart(canvas, { type: spec.kind, data, options });
}

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("canvas[data-chart]").forEach(drawChart);
});
