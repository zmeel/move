// Planning pages: the elevation profile under the map, every day in its own colour along the
// distance of the whole plan (on the page of a day: only that day, from 0 km). Hovering the
// profile shows the place on the map, and hovering a route shows the place in the profile.
// Uses planView from plan_map.js; needs Chart.js and common.js (fetchJson).
"use strict";

const METRES_PER_KM = 1000;
const PROFILE_FILL_ALPHA_HEX = "33";
const PROFILE_LINE_WIDTH = 1.5;
const PROFILE_MARKER_RADIUS_PX = 6;
const PROFILE_HOVER_RADIUS_PX = 5;
const DEGREES_TO_RADIANS = Math.PI / 180;
const NO_TOOLTIP_POSITION = { x: 0, y: 0 }; // the tooltip places itself at the active point
const profileView = { chart: null, marker: null };

function kmText(km) {
  return `${km.toLocaleString("nl-NL", { maximumFractionDigits: 1 })} km`;
}

function profilePoint([distanceM, elevationM, lat, lon]) {
  return { x: distanceM / METRES_PER_KM, y: elevationM, lat, lon };
}

function profileDataset(day) {
  return {
    label: dayLabel(day),
    dayId: day.id,
    data: day.points.map(profilePoint),
    borderColor: day.color,
    backgroundColor: day.color + PROFILE_FILL_ALPHA_HEX,
    borderWidth: PROFILE_LINE_WIDTH,
    fill: "start",
    pointRadius: 0,
    pointHoverRadius: PROFILE_HOVER_RADIUS_PX,
    pointHoverBackgroundColor: day.color,
    pointHoverBorderColor: "#ffffff",
    pointHoverBorderWidth: 2,
  };
}

function showMapPlace(point) {
  if (!profileView.marker) {
    const style = { radius: PROFILE_MARKER_RADIUS_PX, color: "#ffffff", weight: 2, fillColor: "#222222" };
    // Not interactive: under the mouse it would otherwise take the hover from the route.
    profileView.marker = L.circleMarker([point.lat, point.lon], { ...style, fillOpacity: 1, interactive: false });
    profileView.marker.addTo(planView.map);
  }
  profileView.marker.setLatLng([point.lat, point.lon]);
}

function showProfilePlace(elements, chart) {
  if (elements.length > 0 && planView.map) {
    const { datasetIndex, index } = elements[0];
    showMapPlace(chart.data.datasets[datasetIndex].data[index]);
  }
}

function nearestPointIndex(points, latlng) {
  // Flat-earth distance: good enough to pick the nearest of points a few metres apart.
  const lonScale = Math.cos(latlng.lat * DEGREES_TO_RADIANS);
  let nearest = -1;
  let nearestDistance = Infinity;
  points.forEach((point, index) => {
    const distance = (point.lat - latlng.lat) ** 2 + ((point.lon - latlng.lng) * lonScale) ** 2;
    if (distance < nearestDistance) {
      nearest = index;
      nearestDistance = distance;
    }
  });
  return nearest;
}

function setActivePoints(chart, active) {
  chart.setActiveElements(active);
  chart.tooltip.setActiveElements(active, NO_TOOLTIP_POSITION);
  chart.update("none");
}

function showRoutePlaceOnProfile(dayId, latlng) {
  const chart = profileView.chart;
  const datasetIndex = chart ? chart.data.datasets.findIndex((dataset) => dataset.dayId === dayId) : -1;
  if (datasetIndex < 0) {
    return;
  }
  const points = chart.data.datasets[datasetIndex].data;
  const index = nearestPointIndex(points, latlng);
  setActivePoints(chart, [{ datasetIndex, index }]);
  showMapPlace(points[index]);
}

function clearRoutePlace() {
  if (profileView.chart) {
    setActivePoints(profileView.chart, []);
  }
  hideProfilePlace();
}

function hideProfilePlace() {
  if (profileView.marker) {
    profileView.marker.remove();
    profileView.marker = null;
  }
}

function profileOptions(totalKm) {
  const tooltip = {
    callbacks: {
      title: (items) => kmText(items[0].parsed.x),
      label: (item) => `${item.dataset.label} · ${Math.round(item.parsed.y)} m hoogte`,
    },
  };
  return {
    animation: false,
    maintainAspectRatio: false,
    locale: "nl-NL",
    interaction: { mode: "nearest", axis: "x", intersect: false },
    onHover: (event, elements, chart) => showProfilePlace(elements, chart),
    plugins: { legend: { display: false }, tooltip },
    scales: {
      x: { type: "linear", min: 0, max: totalKm, ticks: { callback: (km) => kmText(km) } },
      y: { title: { display: true, text: "Hoogte (m)" } },
    },
  };
}

function profileNote(days) {
  const missing = days.filter((day) => day.points.length === 0);
  if (missing.length === days.length) {
    return "Geen hoogtegegevens. Routes die vóór 10 december 2026 zijn ingelezen, "
      + "krijgen een profiel als je de GPX opnieuw inleest.";
  }
  if (missing.length > 0) {
    return `Geen hoogtegegevens voor dag ${missing.map((day) => day.number).join(", ")}.`;
  }
  return "";
}

function drawProfile(canvas, days) {
  const note = document.getElementById("plan-profile-note");
  note.textContent = profileNote(days);
  note.hidden = note.textContent === "";
  if (days.every((day) => day.points.length === 0)) {
    canvas.parentElement.hidden = true;
    return;
  }
  const totalKm = days[days.length - 1].end_m / METRES_PER_KM;
  const datasets = days.filter((day) => day.points.length > 0).map(profileDataset);
  profileView.chart = new Chart(canvas, { type: "line", data: { datasets }, options: profileOptions(totalKm) });
  canvas.addEventListener("mouseleave", hideProfilePlace);
}

function updateProfile(days) {
  // The route editor after a step (plan_editor_live.js): the same chart, other points.
  const canvas = document.getElementById("plan-profile");
  if (!profileView.chart) {
    canvas.parentElement.hidden = false;
    drawProfile(canvas, days);
    return;
  }
  const note = document.getElementById("plan-profile-note");
  note.textContent = profileNote(days);
  note.hidden = note.textContent === "";
  profileView.chart.data.datasets = days.filter((day) => day.points.length > 0).map(profileDataset);
  profileView.chart.options.scales.x.max = days[days.length - 1].end_m / METRES_PER_KM;
  profileView.chart.update("none");
}

function planProfileUrl(planId, dayId) {
  // dayId on the page of one day; also used to keep a plan offline (plan_offline.js).
  const oneDay = dayId ? `?day=${encodeURIComponent(dayId)}` : "";
  return `/api/plans/${planId}/profile${oneDay}`;
}

async function initProfile() {
  // The page Inspiratie has a profile without a plan map: inspiration_page.js fills it.
  const canvas = document.getElementById("plan-profile");
  const map = document.getElementById("plan-map");
  if (!canvas || !map) {
    return;
  }
  const { planId, dayId, profileUrl } = map.dataset;
  drawProfile(canvas, (await fetchJson(profileUrl || planProfileUrl(planId, dayId))).days);
}

document.addEventListener("DOMContentLoaded", () => {
  initProfile().catch((error) => {
    console.error(error);
    document.getElementById("plan-profile-note").hidden = false;
    document.getElementById("plan-profile-note").textContent = "Het hoogteprofiel kon niet laden.";
  });
});
