// How an inspiration route looks on every map: a wide, see-through yellow band, like a marker
// pen. It lies in a pane below every other route, so a thin route on top stays sharp and shows
// a yellow edge where it follows the band. A route has one or more lines (route.coordinates): the
// gaps between the stages of a long route stay open. Used by plan_inspiration.js and
// inspiration_page.js.
"use strict";

const INSPIRATION_PANE = "inspiration";
const INSPIRATION_PANE_Z_INDEX = 325; // below the archive (330) and everything after it
const INSPIRATION_COLOR = "#f5c400"; // no day has this colour (DAY_COLORS in plan_page.py)
const INSPIRATION_STYLE = {
  color: INSPIRATION_COLOR, weight: 14, opacity: 0.6, lineCap: "butt", lineJoin: "round", pane: INSPIRATION_PANE,
};

function inspirationBand(map, route, options = {}) {
  if (!map.getPane(INSPIRATION_PANE)) {
    map.createPane(INSPIRATION_PANE).style.zIndex = INSPIRATION_PANE_Z_INDEX;
  }
  // Round ends join the stages of a long route: zoomed out, a stage is shorter than the band is
  // wide, and flat ends would show as a row of loose bars.
  const ends = route.coordinates.length > 1 && Array.isArray(route.coordinates[0][0]) ? { lineCap: "round" } : {};
  return L.polyline(route.coordinates, { ...INSPIRATION_STYLE, ...ends, ...options }).addTo(map);
}
