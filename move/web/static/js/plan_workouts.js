// Planning page, workouts by hand: "Workout toevoegen" under a day lists the workouts near
// its route that were not found as riding it. Their lines appear on the map while the list
// is open; hovering or focusing a row highlights its line. Ticked rows are added on submit.
// Uses planView from plan_map.js and fetchJsonOnce from common.js.
"use strict";

const CANDIDATE_STYLE = { color: "#6b7280", weight: 2, opacity: 0.6, interactive: false };
const CANDIDATE_HIGHLIGHT = { color: "#ff9f00", weight: 6, opacity: 1 }; // stands out from the dark ridden lines

function candidateRow(workout, line) {
  const row = document.createElement("li");
  const label = document.createElement("label");
  const box = document.createElement("input");
  box.type = "checkbox";
  box.name = `workout_${workout.id}`;
  const text = document.createElement("span");
  text.textContent = `${workout.label} · ${workout.on_route}`;
  label.append(box, text);
  row.appendChild(label);
  highlightLineWithRow(row, box, line);
  return row;
}

function highlightLineWithRow(row, box, line) {
  const highlight = (on) => {
    row.classList.toggle("highlighted", on);
    line.setStyle(on ? CANDIDATE_HIGHLIGHT : CANDIDATE_STYLE);
    if (on) line.bringToFront();
  };
  row.addEventListener("mouseenter", () => highlight(true));
  row.addEventListener("mouseleave", () => highlight(false));
  box.addEventListener("focus", () => highlight(true));
  box.addEventListener("blur", () => highlight(false));
}

function showCandidates(details, workouts) {
  const list = details.querySelector(".candidate-list");
  const status = details.querySelector(".candidate-status");
  list.replaceChildren();
  details.candidateLines = workouts.map((workout) => L.polyline(workout.coordinates, CANDIDATE_STYLE));
  workouts.forEach((workout, index) => list.appendChild(candidateRow(workout, details.candidateLines[index])));
  details.querySelector("button[type=submit]").hidden = workouts.length === 0;
  status.textContent = workouts.length === 0
    ? "Geen andere workouts binnen 2 km van de route."
    : "Vink aan wat bij deze dag hoort. De lijnen staan grijs op de kaart.";
}

async function loadCandidates(details) {
  const status = details.querySelector(".candidate-status");
  status.textContent = "Workouts in de buurt zoeken…";
  const url = `/api/plans/${planView.planId}/days/${details.dataset.dayId}/candidates`;
  try {
    const data = await fetchJsonOnce(url); // the same request as the map's nearby routes
    showCandidates(details, data.workouts);
  } catch (error) {
    console.error(error);
    status.textContent = "De workouts in de buurt konden niet laden.";
  }
}

async function toggleCandidates(details) {
  if (details.open && !details.candidateLines) {
    await loadCandidates(details);
  }
  for (const line of details.candidateLines || []) {
    if (details.open && planView.map) line.addTo(planView.map);
    else line.remove();
  }
}

function initPlanWorkouts() {
  for (const details of document.querySelectorAll(".day-candidates")) {
    details.addEventListener("toggle", () => toggleCandidates(details));
  }
}

document.addEventListener("DOMContentLoaded", initPlanWorkouts);
