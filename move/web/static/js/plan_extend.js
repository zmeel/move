// Page of a day, with "✏ Route wijzigen" on: the start (A) and the end (B) of the day can be
// dragged to a new place, to make the day longer there. Move's server asks BRouter for the roads
// from that place to the start, or from the end to that place; the new part shows dashed, with
// how much longer the day gets. "Opslaan" stores it (undo is in the sidebar), "Annuleren" puts
// the point back. Uses planView and symbolIcon from plan_map.js, rerouteView, clearReroute,
// choicePopup, showPopupAt, fetchPreview, placeText, sharesText and REROUTE_PREVIEW_STYLE from
// plan_reroute.js, rememberMapView from plan_map_view.js, postForm from plan_actions.js, kmText
// and METRES_PER_KM from plan_profile.js and textElement from common.js.
"use strict";

const EXTEND_EDGES = [
  { side: "start", letter: "A", index: 0, title: "Begin: sleep het om de dag daar langer te maken" },
  { side: "end", letter: "B", index: -1, title: "Eind: sleep het om de dag daar langer te maken" },
];
const EXTEND_HANDLE_Z_OFFSET = 1000; // above waypoints at the start or end of the day
const extendView = { handles: [], preview: null, asked: 0 };

function routeEdge(index) {
  return planView.days[0].coordinates.at(index);
}

function cancelExtension(keep = null) {
  // No new part: the points go back to the start and end (except keep, being dragged now).
  extendView.asked += 1; // an answer still on its way is no longer wanted
  if (extendView.preview) {
    extendView.preview.remove();
    extendView.preview = null;
  }
  for (const handle of extendView.handles.filter((handle) => handle !== keep)) {
    handle.closePopup().unbindPopup();
    handle.setLatLng(routeEdge(handle.options.edgeIndex));
  }
}

function extensionFields(handle) {
  // As the server reads them (plan_reroute_forms.py).
  return { side: handle.options.side, place: placeText(handle.getLatLng()) };
}

function extensionLines(data) {
  const lines = [`De dag wordt ${kmText(data.added_m / METRES_PER_KM)} langer`];
  if (data.added_ascent_m !== null) {
    lines.push(`Klimmen erbij: ${Math.round(data.added_ascent_m)} m`);
  }
  if (data.surface.length > 0) {
    lines.push(`Ondergrond: ${sharesText(data.surface)}`);
  }
  return lines;
}

function saveExtension(handle) {
  rememberMapView(); // the page comes back where the change was made
  postForm(`/plans/${planView.planId}/days/${planView.dayId}/route/extend`, extensionFields(handle));
}

function showExtension(handle, data) {
  if (extendView.preview) {
    extendView.preview.remove();
  }
  extendView.preview = L.polyline(data.coordinates, REROUTE_PREVIEW_STYLE).addTo(planView.map);
  const save = () => saveExtension(handle);
  showPopupAt(handle, choicePopup("Route verlengen", extensionLines(data), save, () => cancelExtension()));
}

async function askExtension(handle) {
  const asked = ++extendView.asked;
  const query = new URLSearchParams(extensionFields(handle));
  showPopupAt(handle, textElement("Route zoeken…"));
  try {
    const data = await fetchPreview(`/api/plans/${planView.planId}/days/${planView.dayId}/extend?${query}`);
    if (asked === extendView.asked) {
      showExtension(handle, data);
    }
  } catch (error) {
    if (asked === extendView.asked) {
      showPopupAt(handle, textElement(error.message));
    }
  }
}

function extendHandle(edge) {
  const handle = L.marker(routeEdge(edge.index), {
    icon: symbolIcon(edge.letter, "reroute-edge"), draggable: true, title: edge.title,
    zIndexOffset: EXTEND_HANDLE_Z_OFFSET, side: edge.side, edgeIndex: edge.index,
  });
  handle.on("dragstart", () => {
    clearReroute(); // one change at a time: a stretch being chosen is let go
    cancelExtension(handle);
  });
  handle.on("dragend", () => askExtension(handle));
  return handle;
}

function showExtendHandles(on) {
  // With Route wijzigen on, A and B stand at the start and end of the day.
  cancelExtension();
  extendView.handles.forEach((handle) => handle.remove());
  extendView.handles = on ? EXTEND_EDGES.map(extendHandle) : [];
  extendView.handles.forEach((handle) => handle.addTo(planView.map));
}
