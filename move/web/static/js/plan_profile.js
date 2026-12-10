// Plan page: the elevation profile under the map, every day in its own colour along the
// distance of the whole plan. Hovering the profile shows the place on the map.
// Uses planView from plan_map.js; needs Chart.js and common.js (fetchJson).
"use strict";

const METRES_PER_KM = 1000;
const PROFILE_FILL_ALPHA_HEX = "33";
const PROFILE_LINE_WIDTH = 1.5;
const PROFILE_MARKER_RADIUS_PX = 6;
const profileView = { marker: null };

function kmText(km) {
  return `${km.toLocaleString("nl-NL", { maximumFractionDigits: 1 })} km`;
}

function profilePoint([distanceM, elevationM, lat, lon]) {
  return { x: distanceM / METRES_PER_KM, y: elevationM, lat, lon };
}

function profileDataset(day) {
  return {
    label: `${day.number}. ${day.name}`,
    data: day.points.map(profilePoint),
    borderColor: day.color,
    backgroundColor: day.color + PROFILE_FILL_ALPHA_HEX,
    borderWidth: PROFILE_LINE_WIDTH,
    fill: "start",
    pointRadius: 0,
  };
}

function showProfilePlace(elements, chart) {
  if (elements.length === 0 || !planView.map) {
    return;
  }
  const { datasetIndex, index } = elements[0];
  const point = chart.data.datasets[datasetIndex].data[index];
  if (!profileView.marker) {
    const style = { radius: PROFILE_MARKER_RADIUS_PX, color: "#ffffff", weight: 2, fillColor: "#222222" };
    profileView.marker = L.circleMarker([point.lat, point.lon], { ...style, fillOpacity: 1 });
    profileView.marker.addTo(planView.map);
  }
  profileView.marker.setLatLng([point.lat, point.lon]);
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
      label: (item) => `${item.dataset.label}: ${Math.round(item.parsed.y)} m`,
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
  new Chart(canvas, { type: "line", data: { datasets }, options: profileOptions(totalKm) });
  canvas.addEventListener("mouseleave", hideProfilePlace);
}

async function initProfile() {
  const canvas = document.getElementById("plan-profile");
  if (!canvas) {
    return;
  }
  const planId = document.getElementById("plan-map").dataset.planId;
  drawProfile(canvas, (await fetchJson(`/api/plans/${planId}/profile`)).days);
}

document.addEventListener("DOMContentLoaded", () => {
  initProfile().catch((error) => {
    console.error(error);
    document.getElementById("plan-profile-note").hidden = false;
    document.getElementById("plan-profile-note").textContent = "Het hoogteprofiel kon niet laden.";
  });
});
