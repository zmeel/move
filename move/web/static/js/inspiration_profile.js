// The page Inspiratie: the elevation profile of the route chosen, below the map. Pointing at the
// profile shows the place on the map and the other way round, as on the page of a day. Uses
// profileView, updateProfile and clearRoutePlace from plan_profile.js, planView from plan_map.js
// and fetchJsonOnce from common.js.
"use strict";

const NO_ELEVATION = "Deze route heeft geen hoogtegegevens.";
const PROFILE_FAILED = "Het hoogteprofiel kon niet laden.";
const inspirationProfile = { chosenId: null };

function showProfileNote(text) {
  // Instead of the chart.
  const note = document.getElementById("plan-profile-note");
  note.textContent = text;
  note.hidden = false;
  document.querySelector(".plan-profile-chart").hidden = true;
}

function makeRoomForProfile() {
  // Before the map zooms to the route: the chart takes room from the map. The profile of the
  // route chosen before is faint until the new one is there: a long route takes a few seconds.
  document.getElementById("plan-profile-note").hidden = true;
  const chart = document.querySelector(".plan-profile-chart");
  chart.hidden = false;
  chart.classList.add("loading");
  planView.map.invalidateSize({ pan: false });
}

function drawInspirationProfile(days) {
  if (days[0].points.length === 0) {
    showProfileNote(NO_ELEVATION);
  } else {
    updateProfile(days);
  }
}

function inspirationProfileUrl(id) {
  return `/api/plans/inspiration/${id}/profile`;
}

async function inspirationProfileDays(id) {
  try {
    return (await fetchJsonOnce(inspirationProfileUrl(id))).days;
  } catch (error) {
    console.error(error);
    return null;
  }
}

async function showInspirationProfile(id) {
  inspirationProfile.chosenId = id;
  clearRoutePlace(); // the dot was on the route chosen before
  makeRoomForProfile();
  const days = await inspirationProfileDays(id);
  if (inspirationProfile.chosenId !== id) {
    return; // another was chosen meanwhile
  }
  document.querySelector(".plan-profile-chart").classList.remove("loading");
  if (days) {
    drawInspirationProfile(days);
  } else {
    showProfileNote(PROFILE_FAILED);
  }
  planView.map.invalidateSize({ pan: false }); // back to its full height without a chart
}
