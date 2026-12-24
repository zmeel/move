// Route editor, the preview of a new stretch (Verleggen, Stuk eruit, Verlengen): the new line
// in a colour nothing else on the map has, the map fitted to it, and the popup above it rather
// than over it, with the numbers now, after and the change in a small table and the surface as
// two bars. Uses planView from plan_map.js, METRES_PER_KM from plan_profile.js, surfaceView and
// SURFACE_COLORS from plan_surfaces.js, and editorPopupOptions from plan_reroute.js.
"use strict";

const PREVIEW_EDGE_STYLE = { color: "#ffffff", weight: 8, opacity: 0.9, interactive: false };
const PREVIEW_LINE_STYLE = { color: "#2563eb", weight: 5, opacity: 1, dashArray: "8 6", interactive: false };
// Room around the stretch when the map is fitted to it: above it for the popup.
const PREVIEW_PADDING_TOP_LEFT = [56, 230];
const PREVIEW_PADDING_BOTTOM_RIGHT = [56, 30];
const UNKNOWN_SURFACE_COLOR = "#9aa5b1";
// Over the surface (450) and the legs (460), so a preview on the route itself still shows.
const PREVIEW_PANE = "preview";
const PREVIEW_PANE_Z_INDEX = 470;
const PREVIEW_FAILED = "De nieuwe route kon niet laden.";

async function fetchPreview(url) {
  // Like fetchJson, but a refusal brings its reason (in Dutch) from the server.
  const response = await fetch(url, { credentials: "same-origin" });
  const data = await response.json().catch(() => ({ error: PREVIEW_FAILED }));
  if (!response.ok) {
    throw new Error(data.error || PREVIEW_FAILED);
  }
  return data;
}

function previewPane() {
  if (!planView.map.getPane(PREVIEW_PANE)) {
    planView.map.createPane(PREVIEW_PANE).style.zIndex = PREVIEW_PANE_Z_INDEX;
  }
  return PREVIEW_PANE;
}

function previewLine(coordinates) {
  const pane = previewPane();
  return L.layerGroup([
    L.polyline(coordinates, { ...PREVIEW_EDGE_STYLE, pane }),
    L.polyline(coordinates, { ...PREVIEW_LINE_STYLE, pane }),
  ]);
}

function decimalText(value, decimals) {
  // Always as many decimals, so 16 km and 17,7 km line up as "16,0" and "17,7".
  return value.toLocaleString("nl-NL", { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
}

function signedText(value, decimals) {
  // "+1,2" or "−0,4"; rounded first, so a tiny change reads "+0,0" and not "−0,0".
  const rounded = Number(value.toFixed(decimals));
  return `${rounded < 0 ? "−" : "+"}${decimalText(Math.abs(rounded), decimals)}`;
}

function tableRow(cellTag, texts) {
  const row = document.createElement("tr");
  texts.forEach((text, index) => {
    const cell = document.createElement(index === 0 && cellTag === "td" ? "th" : cellTag);
    cell.textContent = text;
    row.appendChild(cell);
  });
  return row;
}

function previewTable(data) {
  // Afstand in km and Klimmen in m: now, after, and the change.
  const table = document.createElement("table");
  table.className = "preview-numbers";
  const [oldKm, newKm] = [data.old_m / METRES_PER_KM, data.new_m / METRES_PER_KM];
  table.append(tableRow("th", ["", "nu", "straks", "verschil"]));
  table.append(tableRow("td", ["Afstand (km)", decimalText(oldKm, 1), decimalText(newKm, 1), signedText(newKm - oldKm, 1)]));
  if (data.old_ascent_m !== null && data.new_ascent_m !== null) {
    const [oldUp, newUp] = [Math.round(data.old_ascent_m), Math.round(data.new_ascent_m)];
    table.append(tableRow("td", ["Klimmen (m)", String(oldUp), String(newUp), signedText(newUp - oldUp, 0)]));
  }
  return table;
}

function surfaceColor(label) {
  // The surface comes by its label; the legend's data (plan_surfaces.js) knows their colours.
  const labels = (surfaceView.data && surfaceView.data.labels) || {};
  const key = Object.keys(labels).find((surface) => labels[surface] === label);
  return SURFACE_COLORS[key] || UNKNOWN_SURFACE_COLOR;
}

function surfaceBar(name, shares) {
  const row = document.createElement("div");
  row.className = "preview-surface-row";
  const bar = document.createElement("span");
  bar.className = "preview-surface-bar";
  for (const [label, percent] of shares) {
    const part = document.createElement("span");
    Object.assign(part.style, { width: `${percent}%`, background: surfaceColor(label) });
    part.title = `${label} ${percent} %`;
    bar.appendChild(part);
  }
  bar.setAttribute("aria-label", shares.map(([label, percent]) => `${label} ${percent} %`).join(", "));
  row.append(textElement(name), bar);
  return row;
}

function surfaceKey(shareLists) {
  // One key for both bars: each surface in them once.
  const labels = [...new Set(shareLists.flat().map(([label]) => label))];
  const key = document.createElement("div");
  key.className = "preview-surface-key";
  for (const label of labels) {
    const item = document.createElement("span"); // the swatch never apart from its name
    const swatch = document.createElement("span");
    swatch.className = "surface-swatch";
    swatch.style.background = surfaceColor(label);
    item.append(swatch, textElement(label));
    key.append(item);
  }
  return key;
}

function previewSurface(data) {
  // The old stretch has a surface if it was looked up; the new one if BRouter sent its roads.
  const box = document.createElement("div");
  box.className = "preview-surface";
  const bars = [["nu", data.old_surface], ["straks", data.new_surface]].filter(([, shares]) => shares.length > 0);
  if (bars.length > 0) {
    box.append(...bars.map(([name, shares]) => surfaceBar(name, shares)), surfaceKey(bars.map(([, shares]) => shares)));
  }
  return box;
}

function showPreviewPopup(latlngs, content) {
  // Fit the map to the stretch when it does not show yet, and open the popup at its top, so
  // the popup stands above the stretch and not over it.
  const bounds = L.latLngBounds(latlngs);
  if (!planView.map.getBounds().contains(bounds)) {
    planView.map.fitBounds(bounds, {
      paddingTopLeft: PREVIEW_PADDING_TOP_LEFT, paddingBottomRight: PREVIEW_PADDING_BOTTOM_RIGHT,
    });
  }
  const top = L.latLng(bounds.getNorth(), bounds.getCenter().lng);
  L.popup(editorPopupOptions()).setLatLng(top).setContent(content).openOn(planView.map);
}
