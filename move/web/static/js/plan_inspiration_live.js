// The section Inspiratie of a plan or a day (_plan_inspiration.html): Tonen and Uitzetten go to
// the server in the background. The answer has the section as it is now and the routes shown;
// the page, the map and its view stay. Uses updateInspirations from plan_inspiration.js.
"use strict";

const INSPIRATION_FAILED = "Dat lukte niet. Probeer het opnieuw.";
const inspirationLive = { busy: false };

function inspirationSection() {
  return document.getElementById("inspiration");
}

async function sendInspiration(form) {
  const response = await fetch(form.action, {
    method: "POST", body: new FormData(form), credentials: "same-origin", headers: { Accept: "application/json" },
  });
  if (!response.ok) {
    throw new Error(`${form.action}: ${response.status}`);
  }
  return response.json();
}

function showInspirationError() {
  const message = inspirationSection().querySelector(".inspiration-error");
  message.textContent = INSPIRATION_FAILED;
  message.hidden = false;
}

function replaceInspirationSection(html, routeId) {
  // The button of the same route keeps the focus, for who uses the keyboard.
  inspirationSection().outerHTML = html;
  const button = inspirationSection().querySelector(`[data-inspiration-button="${routeId}"]`);
  button?.focus({ preventScroll: true });
}

async function submitInspiration(form) {
  const routeId = form.dataset.inspirationId || form.elements.inspiration_id.value;
  const { section, inspirations } = await sendInspiration(form);
  replaceInspirationSection(section, routeId);
  updateInspirations(inspirations);
}

async function onInspirationSubmit(event) {
  const form = event.target;
  if (!form.closest("#inspiration") || !planView.data) {
    return; // another form, or the map did not load: the page loads again
  }
  event.preventDefault();
  if (inspirationLive.busy) {
    return;
  }
  inspirationLive.busy = true;
  await submitInspiration(form).catch((error) => {
    console.error(error);
    showInspirationError();
  });
  inspirationLive.busy = false;
}

document.addEventListener("submit", onInspirationSubmit);
