// Route editor, Verlengen: the start (A) and the end (B) of the route can be dragged to a new
// place, to make the route longer there. Move's server asks BRouter for the roads from that
// place to the start, or from the end to that place; the new part shows dashed, with how much
// longer the route gets. "Toepassen" makes it a step of the concept, "Annuleren" puts the point
// back. Uses planView and symbolIcon from plan_map.js, clearReroute, choicePopup,
// showMessageAt, fetchPreview and placeText from plan_reroute.js, previewLine, decimalText,
// surfaceBar, surfaceKey and showPreviewPopup from plan_preview.js, METRES_PER_KM from
// plan_profile.js, and editorPost and editorPreviewUrl from plan_editor.js.
"use strict";

const EXTEND_EDGES = [
  { side: "start", letter: "A", index: 0, title: "Begin: sleep het om de route daar langer te maken" },
  { side: "end", letter: "B", index: -1, title: "Eind: sleep het om de route daar langer te maken" },
];
const EXTEND_HANDLE_Z_OFFSET = 1000; // above waypoints at the start or end of the day
const extendView = { handles: [], preview: null, asked: 0 };

function routeEdge(index) {
  return planView.days[0].coordinates.at(index);
}

function cancelExtension(keep = null) {
  // No new part: the points go back to the start and end (except keep, being dragged now).
  extendView.asked += 1; // an answer still on its way is no longer wanted
  planView.map.closePopup(); // the preview's popup stands on its own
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

function extensionParts(data) {
  // How much longer, how much more climbing, and the surface of the new stretch as a bar.
  const lines = [`De route wordt ${decimalText(data.added_m / METRES_PER_KM, 1)} km langer`];
  if (data.added_ascent_m !== null) {
    lines.push(`Klimmen erbij: ${Math.round(data.added_ascent_m)} m`);
  }
  if (data.surface.length > 0) {
    lines.push(surfaceBar("ondergrond", data.surface), surfaceKey([data.surface]));
  }
  return lines;
}

function saveExtension(handle) {
  editorPost("extend", extensionFields(handle));
}

function showExtension(handle, data) {
  if (extendView.preview) {
    extendView.preview.remove();
  }
  extendView.preview = previewLine(data.coordinates).addTo(planView.map);
  const save = () => saveExtension(handle);
  const content = choicePopup("Route verlengen", extensionParts(data), save, () => cancelExtension());
  showPreviewPopup([...data.coordinates, handle.getLatLng()], content);
}

async function askExtension(handle) {
  const asked = ++extendView.asked;
  showMessageAt(handle, "Route zoeken…");
  try {
    const data = await fetchPreview(editorPreviewUrl("extend", extensionFields(handle)));
    if (asked === extendView.asked) {
      showExtension(handle, data);
    }
  } catch (error) {
    if (asked === extendView.asked) {
      showMessageAt(handle, error.message);
    }
  }
}

function extendHandle(edge) {
  const handle = L.marker(routeEdge(edge.index), {
    icon: symbolIcon(edge.letter, "reroute-edge"), draggable: true, title: edge.title,
    zIndexOffset: EXTEND_HANDLE_Z_OFFSET, side: edge.side, edgeIndex: edge.index,
  });
  handle.on("dragstart", () => cancelExtension(handle));
  handle.on("dragend", () => askExtension(handle));
  return handle;
}

function showExtendHandles(on) {
  // With Verlengen chosen, A and B stand at the start and end of the route.
  cancelExtension();
  extendView.handles.forEach((handle) => handle.remove());
  extendView.handles = on ? EXTEND_EDGES.map(extendHandle) : [];
  extendView.handles.forEach((handle) => handle.addTo(planView.map));
}
