// Plays the growing bars of the competition. The server draws the standings on the last
// day; this script redraws them for any day from the race data (hours per person, in page
// order, per sport, per day) and animates them from 1 January to the last day.
"use strict";

const PLAY_DURATION_MS = 6000;
const FRAME_MS = 40;
const PERCENT = 100;
const race = { data: null, rows: [], timer: null, day: 0 };

function hoursText(hours) {
  const number = hours.toLocaleString("nl-NL", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  return `${number} u`;
}

function totalsOn(day) {
  return race.data.hours.map((bySport, index) => {
    const hours = bySport.map((series) => series[day]);
    return { index, hours, total: hours.reduce((sum, value) => sum + value, 0) };
  });
}

function drawRow(item, place, leaderHours) {
  const row = race.rows[item.index];
  row.bar.style.width = `${Math.min(PERCENT, (item.total / race.data.scale_hours) * PERCENT)}%`;
  row.segments.forEach((segment, sport) => {
    segment.style.width = item.total ? `${(item.hours[sport] / item.total) * PERCENT}%` : "0";
  });
  row.place.textContent = place + 1;
  row.total.textContent = hoursText(item.total);
  row.gap.textContent = place === 0 ? "koploper" : `${hoursText(leaderHours - item.total)} achter`;
  row.element.parentElement.append(row.element);
}

function draw(day) {
  race.day = day;
  const items = totalsOn(day).sort((a, b) => b.total - a.total || a.index - b.index);
  items.forEach((item, place) => drawRow(item, place, items[0].total));
  document.getElementById("race-day").textContent = race.data.labels[day];
  document.getElementById("race-slider").value = day;
}

function lastDay() {
  return race.data.labels.length - 1;
}

function stop() {
  clearInterval(race.timer);
  race.timer = null;
  document.getElementById("race-play").textContent = "Afspelen";
}

function play() {
  const step = Math.max(1, Math.ceil((lastDay() * FRAME_MS) / PLAY_DURATION_MS));
  draw(race.day >= lastDay() ? 0 : race.day);
  document.getElementById("race-play").textContent = "Pauze";
  race.timer = setInterval(() => {
    draw(Math.min(lastDay(), race.day + step));
    if (race.day >= lastDay()) stop();
  }, FRAME_MS);
}

function rowParts(element) {
  return {
    element,
    bar: element.querySelector(".race-bar"),
    segments: [...element.querySelectorAll(".race-segment")],
    place: element.querySelector(".race-place"),
    total: element.querySelector(".race-hours"),
    gap: element.querySelector(".race-gap"),
  };
}

function startRace() {
  const source = document.getElementById("race-data");
  if (!source) return;
  race.data = JSON.parse(source.textContent);
  if (race.data.labels.length < 2) return;
  race.rows = [...document.querySelectorAll(".race-row")].map(rowParts);
  race.day = lastDay();
  document.querySelector(".race-controls").hidden = false;
  document.getElementById("race-play").addEventListener("click", () => (race.timer ? stop() : play()));
  document.getElementById("race-slider").addEventListener("input", (event) => {
    stop();
    draw(Number(event.target.value));
  });
}

document.addEventListener("DOMContentLoaded", startRace);
