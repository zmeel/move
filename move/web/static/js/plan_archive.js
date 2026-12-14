// The archive page of a plan (plan_archive.html): the plan's days thin, every archived route
// dashed grey. Choosing a route in the list or on the map shows it hollow and opens its actions;
// the buttons above the list show only the routes archived for one reason. A tap on a day opens
// its page. With Street View on (plan_street_view.js, which uses planView of plan_map.js and
// mapSwitch of map_switch.js), a tap opens Google Maps there; on a route it snaps to the line.
const ARCHIVE_DAY_STYLE = { weight: 3, opacity: 0.55, bubblingMouseEvents: false };
const ARCHIVE_FIT_PADDING_PX = [30, 30];
const ARCHIVE_DEFAULT_CENTER = [52.2, 5.3];
const ARCHIVE_DEFAULT_ZOOM = 7;

const archiveView = { map: null, routes: new Map(), selected: null, hollow: null };

function onArchiveDayClick(day, event) {
  if (streetView.on) {
    openStreetView(day, event.latlng);
  } else {
    window.location.href = `/plans/${planView.planId}/days/${day.id}`;
  }
}

function drawArchiveDays(days) {
  archiveView.map.createPane(ARCHIVE_DAYS_PANE).style.zIndex = ARCHIVE_DAYS_PANE_Z_INDEX;
  for (const day of days) {
    const style = { ...ARCHIVE_DAY_STYLE, color: day.color, pane: ARCHIVE_DAYS_PANE };
    const line = L.polyline(day.coordinates, style).addTo(archiveView.map);
    line.bindTooltip(textElement(dayLabel(day)), { sticky: true });
    line.on("click", (event) => onArchiveDayClick(day, event));
  }
}

function onArchivedClick(route, event) {
  if (streetView.on) {
    openStreetView(route, event.latlng);
  } else {
    selectFromMap(String(route.id));
  }
}

function drawArchivedRoutes(archived) {
  makeArchivePanes(archiveView.map);
  for (const route of archived) {
    const drawn = archiveLine(route, { lineOptions: { bubblingMouseEvents: false } });
    drawn.line.on("click", (event) => onArchivedClick(route, event));
    drawn.group.addTo(archiveView.map);
    archiveView.routes.set(String(route.id), { route, ...drawn });
  }
}

function archiveItem(id) {
  return document.querySelector(`.archive-item[data-archived-id="${id}"]`);
}

function markSelected(id) {
  for (const item of document.querySelectorAll(".archive-item")) {
    const chosen = item.dataset.archivedId === id;
    item.classList.toggle("selected", chosen);
    item.querySelector(".archive-name").setAttribute("aria-expanded", String(chosen));
  }
}

function selectArchived(id) {
  const drawn = archiveView.routes.get(id);
  archiveView.hollow?.remove();
  archiveView.selected = id;
  markSelected(id);
  if (drawn) {
    archiveView.hollow = hollowLine(drawn.route.coordinates).addTo(archiveView.map);
  }
  return drawn;
}

function selectFromList(id) {
  const drawn = selectArchived(id);
  if (drawn) {
    archiveView.map.fitBounds(drawn.line.getBounds(), { padding: ARCHIVE_FIT_PADDING_PX });
  }
}

function selectFromMap(id) {
  selectArchived(id);
  archiveItem(id)?.scrollIntoView({ block: "nearest", behavior: "smooth" });
}

function showReason(reason) {
  for (const button of document.querySelectorAll(".archive-filter")) {
    button.setAttribute("aria-pressed", String(button.dataset.reason === reason));
  }
  for (const item of document.querySelectorAll(".archive-item")) {
    const shown = !reason || item.dataset.reason === reason;
    item.hidden = !shown;
    const drawn = archiveView.routes.get(item.dataset.archivedId);
    drawn?.group[shown ? "addTo" : "remove"](archiveView.map);
  }
}

function fitArchive() {
  const lines = [...archiveView.routes.values()].map((drawn) => drawn.line);
  if (lines.length === 0) {
    archiveView.map.setView(ARCHIVE_DEFAULT_CENTER, ARCHIVE_DEFAULT_ZOOM);
    return;
  }
  archiveView.map.fitBounds(L.featureGroup(lines).getBounds(), { padding: ARCHIVE_FIT_PADDING_PX });
}

function connectArchiveList() {
  for (const item of document.querySelectorAll(".archive-item")) {
    item.querySelector(".archive-name").addEventListener("click", () => selectFromList(item.dataset.archivedId));
  }
  for (const button of document.querySelectorAll(".archive-filter")) {
    button.addEventListener("click", () => showReason(button.dataset.reason));
  }
}

async function initArchive() {
  const element = document.getElementById("archive-map");
  if (!element) {
    return;
  }
  document.querySelector(".archive-sidebar")?.classList.add("archive-ready");
  archiveView.map = L.map(element);
  addOpenStreetMapTiles(archiveView.map);
  connectArchiveList();
  const data = await fetchJson(element.dataset.mapUrl);
  drawArchiveDays(data.days);
  drawArchivedRoutes(data.archived);
  fitArchive();
  Object.assign(planView, { map: archiveView.map, planId: element.dataset.planId, days: [...data.days, ...data.archived] });
  initStreetView();
  selectFirst();
}

function selectFirst() {
  // The route a link pointed at (#archived-12, after taking it away), shown on the map; else the
  // first, without scrolling the way back out of sight.
  const hash = window.location.hash;
  const linked = hash.startsWith("#archived-") ? document.getElementById(hash.slice(1)) : null;
  if (linked) {
    selectFromList(linked.dataset.archivedId);
    return;
  }
  const first = document.querySelector(".archive-item");
  if (first) {
    selectArchived(first.dataset.archivedId);
  }
}

document.addEventListener("DOMContentLoaded", initArchive);
