// Workout page: DFA alpha1 and heart rate per two-minute window, with the thresholds 0.75 and 0.5.
// Needs common.js (fetchJson), workout_detail.js (formatElapsed) and Chart.js.
"use strict";

const ALPHA1_COLOR = "#0b6e4f";
const DFA_HR_COLOR = "#c0392b";
const THRESHOLD_COLOR = "#455a64";
const DFA_THRESHOLDS = [
  { value: 0.75, label: "Aerobe drempel (0,75)" },
  { value: 0.5, label: "Anaerobe drempel (0,5)" },
];
const ALPHA1_AXIS_MAX = 1.6;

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

function dfaDatasets(data) {
  const alpha1 = {
    label: "α1", data: windowPoints(data, "alpha1"), borderColor: ALPHA1_COLOR,
    backgroundColor: ALPHA1_COLOR, borderWidth: 2, pointRadius: 2, spanGaps: false, yAxisID: "alpha",
  };
  const heartRate = {
    label: "Hartslag (bpm)", data: windowPoints(data, "hr_bpm"), borderColor: DFA_HR_COLOR,
    backgroundColor: DFA_HR_COLOR, borderWidth: 1, pointRadius: 0, spanGaps: false, yAxisID: "hr",
  };
  return [alpha1, heartRate, ...DFA_THRESHOLDS.map((threshold) => thresholdDataset(threshold, data))];
}

function dfaOptions() {
  return {
    animation: false,
    locale: "nl-NL",
    maintainAspectRatio: false,
    plugins: { title: { display: true, text: "DFA-α1 en hartslag per venster van 2 minuten" } },
    scales: {
      x: { type: "linear", ticks: { callback: formatElapsed, maxTicksLimit: 10 } },
      alpha: { position: "left", min: 0, max: ALPHA1_AXIS_MAX, title: { display: true, text: "α1" } },
      hr: { position: "right", grid: { drawOnChartArea: false }, title: { display: true, text: "bpm" } },
    },
    interaction: { mode: "x", intersect: false },
  };
}

async function showDfaChart() {
  const canvas = document.getElementById("dfa-chart");
  if (!canvas) return;
  const data = await fetchJson(canvas.dataset.dfaUrl);
  new Chart(canvas, { type: "line", data: { datasets: dfaDatasets(data) }, options: dfaOptions() });
}

document.addEventListener("DOMContentLoaded", () => {
  showDfaChart().catch((error) => console.error(error));
});
