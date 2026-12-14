// Archived routes on a map (plan_archive.py): grey dashed lines on a thin white edge; the one
// chosen is a hollow line above everything. On the map of a day they lie below the days, with a
// wide edge that sticks out below the day's own line; on the archive page the days lie below
// them, as context. Used by the archive page and the route switches.
const ARCHIVE_PANE = "archive";
const ARCHIVE_PANE_Z_INDEX = 330; // below the other days (340)
const ARCHIVE_SELECTED_PANE = "archiveSelected";
const ARCHIVE_SELECTED_PANE_Z_INDEX = 450; // above the days (overlay pane, 400)
const ARCHIVE_DAYS_PANE = "archiveDays"; // the days on the archive page, below the archive
const ARCHIVE_DAYS_PANE_Z_INDEX = 320;
const ARCHIVE_EDGE_STYLE = { color: "#ffffff", weight: 5, opacity: 0.7, lineCap: "butt" };
const ARCHIVE_BAND_EDGE_STYLE = { weight: 11, opacity: 0.85 };
const ARCHIVE_LINE_STYLE = { color: "#616e7c", weight: 3, opacity: 0.9, dashArray: "8 6", lineCap: "butt" };
const ARCHIVE_HOLLOW_OUTER = { color: "#1f2933", weight: 11, opacity: 0.9 };
const ARCHIVE_HOLLOW_INNER = { color: "#ffffff", weight: 6, opacity: 1 };

function makeArchivePanes(map) {
  if (!map.getPane(ARCHIVE_PANE)) {
    map.createPane(ARCHIVE_PANE).style.zIndex = ARCHIVE_PANE_Z_INDEX;
    map.createPane(ARCHIVE_SELECTED_PANE).style.zIndex = ARCHIVE_SELECTED_PANE_Z_INDEX;
  }
}

function archiveLine(route, { lineOptions = {}, edgeOptions = {} } = {}) {
  // A dashed grey line on a white edge; the edge makes it readable over the map and other lines.
  const pane = { pane: ARCHIVE_PANE };
  const edge = L.polyline(route.coordinates, { ...ARCHIVE_EDGE_STYLE, ...edgeOptions, ...pane, interactive: false });
  const line = L.polyline(route.coordinates, { ...ARCHIVE_LINE_STYLE, ...pane, ...lineOptions });
  line.bindTooltip(textElement(`${route.name} · ${route.reason_label}`), { sticky: true });
  return { group: L.layerGroup([edge, line]), line };
}

function hollowLine(coordinates) {
  // The archived route chosen: dark with a white core, above everything else.
  const pane = { pane: ARCHIVE_SELECTED_PANE, interactive: false };
  return L.layerGroup([
    L.polyline(coordinates, { ...ARCHIVE_HOLLOW_OUTER, ...pane }),
    L.polyline(coordinates, { ...ARCHIVE_HOLLOW_INNER, ...pane }),
  ]);
}
