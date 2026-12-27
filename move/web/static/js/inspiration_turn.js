// The page Inspiratie, Omdraaien: the server turns the route around in the background, and the
// answer has its lines and numbers. The page, the map and its view stay. Uses collection,
// routeParts and chooseInspiration from inspiration_page.js, inspirationProfileUrl from
// inspiration_profile.js, planView from plan_map.js, and fetchJson and forgetJson from common.js.
"use strict";

const TURNED = "De route loopt nu andersom.";
const TURN_FAILED = "Omdraaien lukte niet. Probeer het opnieuw.";
const inspirationTurn = { busy: false };

function showTurned(id, { coordinates, numbers }) {
  const route = planView.days.find((day) => String(day.id) === id);
  Object.assign(route, { coordinates, parts: routeParts(coordinates) });
  collection.bands.get(id).setLatLngs(coordinates);
  document.querySelector(`#inspiration-${id} .inspiration-numbers`).textContent = numbers;
  forgetJson(inspirationProfileUrl(id));
  if (document.getElementById(`inspiration-${id}`).classList.contains("selected")) {
    chooseInspiration(id); // unless another was chosen meanwhile
  }
}

async function turnInspiration(form) {
  const item = form.closest(".archive-item");
  const status = item.querySelector(".inspiration-status");
  status.textContent = "";
  const options = { method: "POST", body: new FormData(form), headers: { Accept: "application/json" } };
  try {
    showTurned(item.dataset.inspirationId, await fetchJson(form.action, options));
    status.textContent = TURNED;
  } catch (error) {
    console.error(error);
    status.textContent = TURN_FAILED;
  }
}

async function onTurnSubmit(event) {
  const form = event.target;
  if (!form.matches(".inspiration-turn") || collection.bands.size === 0) {
    return; // another form, or the map did not load: the page loads again
  }
  event.preventDefault();
  if (inspirationTurn.busy) {
    return;
  }
  inspirationTurn.busy = true;
  await turnInspiration(form);
  inspirationTurn.busy = false;
}

document.addEventListener("submit", onTurnSubmit);
