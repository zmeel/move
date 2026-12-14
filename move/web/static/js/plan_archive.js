// The archive page of a plan (plan_archive.html): the plan's days thin, every archived route
// dashed grey. Choosing a route in the list or on the map shows it hollow and opens its actions;
// the buttons above the list show only the routes archived for one reason.
const ARCHIVE_DAY_STYLE = { weight: 3, opacity: 0.55, interactive: false };
const ARCHIVE_FIT_PADDING_PX = [30, 30];
const ARCHIVE_DEFAULT_CENTER = [52.2, 5.3];
const ARCHIVE_DEFAULT_ZOOM = 7;

const archiveView = { map: null, routes: new Map(), selected: null, hollow: null };

function drawArchiveDays(days) {
  for (const day of days) {
    L.polyline(day.coordinates, { ...ARCHIVE_DAY_STYLE, color: day.color }).addTo(archiveView.map);
  }
}

function drawArchivedRoutes(archived) {
  makeArchivePanes(archiveView.map);
  for (const route of archived) {
    const drawn = archiveLine(route);
    drawn.line.on("click", () => selectArchived(String(route.id), true));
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

function selectArchived(id, fromMap) {
  const drawn = archiveView.routes.get(id);
  archiveView.hollow?.remove();
  archiveView.selected = id;
  markSelected(id);
  if (!drawn) {
    return;
  }
  archiveView.hollow = hollowLine(drawn.route.coordinates).addTo(archiveView.map);
  if (fromMap) {
    archiveItem(id)?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  } else {
    archiveView.map.fitBounds(drawn.line.getBounds(), { padding: ARCHIVE_FIT_PADDING_PX });
  }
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
    item.querySelector(".archive-name").addEventListener("click", () => selectArchived(item.dataset.archivedId, false));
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
  const first = document.querySelector(".archive-item");
  if (first) {
    selectArchived(first.dataset.archivedId, true);
  }
}

document.addEventListener("DOMContentLoaded", initArchive);
