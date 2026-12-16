// Workout page: DFA alpha1 and heart rate per two-minute window, with the alpha1 levels of the
// thresholds the summary used (0.75 and 0.5, or the profile's own; data attributes on the canvas).
// Needs common.js (fetchJson), workout_detail.js (formatElapsed) and Chart.js.
"use strict";

const ALPHA1_COLOR = "#0b6e4f";
const DFA_HR_COLOR = "#c0392b";
const THRESHOLD_COLOR = "#455a64";
const ALPHA1_AXIS_MIN_MAX = 1.6;  // the axis reaches at least this high, more when α1 does
const ALPHA1_AXIS_STEP = 0.2;

function windowPoints(data, key) {
  return data.middle_s.map((middle, index) => ({ x: middle, y: data[key][index] }));
}

function thresholdDataset(threshold, data) {
  const first = data.middle_s[0];
  const last = data.middle_s[data.middle_s.length - 1];
  return {
    label: threshold.label,
    data: [{ x: first, y: threshold.value }, { x: last, y: threshold.value }],
    borderColor: THRESHOLD_COLOR,
    borderDash: [6, 4],
    borderWidth: 1,
    pointRadius: 0,
    yAxisID: "alpha",
  };
}

function levelText(value) {
  return value.toLocaleString("nl-NL", { maximumFractionDigits: 3 });
}

function dfaThresholds(canvas) {
  const aerobic = Number(canvas.dataset.alpha1Aerobic);
  const anaerobic = Number(canvas.dataset.alpha1Anaerobic);
  return [
    { value: aerobic, label: `Aerobe drempel (${levelText(aerobic)})` },
    { value: anaerobic, label: `Anaerobe drempel (${levelText(anaerobic)})` },
  ];
}

function dfaDatasets(data, thresholds) {
  const alpha1 = {
    label: "α1", data: windowPoints(data, "alpha1"), borderColor: ALPHA1_COLOR,
    backgroundColor: ALPHA1_COLOR, borderWidth: 2, pointRadius: 2, spanGaps: false, yAxisID: "alpha",
  };
  const heartRate = {
    label: "Hartslag (bpm)", data: windowPoints(data, "hr_bpm"), borderColor: DFA_HR_COLOR,
    backgroundColor: DFA_HR_COLOR, borderWidth: 1, pointRadius: 0, spanGaps: false, yAxisID: "hr",
  };
  return [alpha1, heartRate, ...thresholds.map((threshold) => thresholdDataset(threshold, data))];
}

// The top of the α1 axis: at least 1.6, else the highest α1 rounded up to a step of 0.2.
function alpha1AxisMax(data) {
  const values = data.alpha1.filter((value) => value !== null);
  const highest = Math.max(ALPHA1_AXIS_MIN_MAX, ...values);
  return Math.ceil(highest / ALPHA1_AXIS_STEP - 1e-9) * ALPHA1_AXIS_STEP;
}

function dfaOptions(data) {
  return {
    animation: false,
    locale: "nl-NL",
    maintainAspectRatio: false,
    plugins: { title: { display: true, text: "DFA-α1 en hartslag per venster van 2 minuten" } },
    scales: {
      x: { type: "linear", ticks: { callback: formatElapsed, maxTicksLimit: 10 } },
      alpha: { position: "left", min: 0, max: alpha1AxisMax(data), title: { display: true, text: "α1" } },
      hr: { position: "right", grid: { drawOnChartArea: false }, title: { display: true, text: "bpm" } },
    },
    interaction: { mode: "x", intersect: false },
  };
}

async function showDfaChart() {
  const canvas = document.getElementById("dfa-chart");
  if (!canvas) return;
  const data = await fetchJson(canvas.dataset.dfaUrl);
  const datasets = dfaDatasets(data, dfaThresholds(canvas));
  new Chart(canvas, { type: "line", data: { datasets }, options: dfaOptions(data) });
}

document.addEventListener("DOMContentLoaded", () => {
  showDfaChart().catch((error) => console.error(error));
});
