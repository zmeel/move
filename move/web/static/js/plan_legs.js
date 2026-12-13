// Route editor, Steunpunten: the legs of the route between its support points. A routed leg
// is a solid line, a straight one dashed, a fixed one (as imported) dotted. Drag a support
// point and BRouter lays the legs next to it again; tap one to take it out. Tap a leg to lay
// it again with another profile or straight, or to add a support point there. Each change is
// a step of the concept (plan_editor.js). Uses planView and symbolIcon from plan_map.js,
// showPopupAt, placeText and REROUTE_POPUP_OPTIONS from plan_reroute.js, actionButton from plan_actions.js,
// popupContent from plan_map.js, and editorPost from plan_editor.js.
"use strict";

// A thin line on a white edge over the route and its surface (a pane of its own above the
// surface, 450 in plan_surfaces.js), with a wide invisible one to tap.
const LEGS_PANE = "legs";
const LEGS_PANE_Z_INDEX = 460;
const LEG_EDGE_STYLE = { color: "#ffffff", weight: 7, opacity: 0.9 };
const LEG_STYLES = {
  routed: { color: "#1f2933", weight: 3, opacity: 0.9 },
  straight: { color: "#1f2933", weight: 3, opacity: 0.9, dashArray: "10 8" },
  fixed: { color: "#52606d", weight: 3, opacity: 0.9, dashArray: "2 7" },
};
const LEG_HIT_STYLE = { weight: 20, opacity: 0, bubblingMouseEvents: false };
const LEG_KIND_NAMES = { routed: "via BRouter", straight: "recht stuk", fixed: "vast stuk (zoals geïmporteerd)" };
const ANCHOR_Z_OFFSET = 1000; // above waypoints
const legsView = { layers: [] };

function clearLegs() {
  legsView.layers.forEach((layer) => layer.remove());
  legsView.layers = [];
}

function profileSelect(current) {
  // The profiles of the editor bar, the leg's own chosen.
  const select = document.getElementById("editor-profile").cloneNode(true);
  select.removeAttribute("id");
  select.value = current || select.options[0].value;
  return select;
}

function legPopup(leg, latlng) {
  const how = leg.kind === "routed" ? `${LEG_KIND_NAMES.routed} · ${leg.profile_name}` : LEG_KIND_NAMES[leg.kind];
  const box = popupContent([["strong", `Stuk ${leg.index + 1} · ${leg.distance}`], ["div", how]]);
  const select = profileSelect(leg.profile);
  const actions = document.createElement("div");
  actions.className = "popup-actions popup-actions-column";
  actions.append(
    select,
    actionButton("Via BRouter leggen", () => editorPost("leg", { leg: leg.index, profile: select.value, straight: "" })),
    actionButton("Recht maken", () => editorPost("leg", { leg: leg.index, straight: "1" })),
  );
  if (leg.kind !== "fixed") {
    actions.append(actionButton("Steunpunt hier", () => editorPost("anchor/add", { place: placeText(latlng) })));
  }
  box.appendChild(actions);
  return box;
}

function legsPane() {
  if (!planView.map.getPane(LEGS_PANE)) {
    const pane = planView.map.createPane(LEGS_PANE);
    pane.style.zIndex = LEGS_PANE_Z_INDEX;
    pane.style.pointerEvents = "none"; // taps go to the wide line under it
  }
  return LEGS_PANE;
}

function drawLeg(leg) {
  const shown = { interactive: false, pane: legsPane() };
  for (const style of [LEG_EDGE_STYLE, LEG_STYLES[leg.kind]]) {
    legsView.layers.push(L.polyline(leg.coordinates, { ...style, ...shown }).addTo(planView.map));
  }
  const line = L.polyline(leg.coordinates, LEG_HIT_STYLE);
  line.on("click", (event) => {
    L.DomEvent.stopPropagation(event);
    L.popup(REROUTE_POPUP_OPTIONS).setLatLng(event.latlng).setContent(legPopup(leg, event.latlng)).openOn(planView.map);
  });
  legsView.layers.push(line.addTo(planView.map));
}

function anchorPopup(anchor) {
  const inner = anchor.index > 0 && anchor.index < planView.anchors.length - 1;
  const lines = [["strong", `Steunpunt ${anchor.index + 1}`]];
  if (!anchor.movable) {
    lines.push(["div", "Ligt aan een vast stuk: verleg dat stuk eerst."]);
  }
  const box = popupContent(lines);
  if (inner && anchor.movable) {
    box.appendChild(actionButton("Weghalen", () => editorPost("anchor/remove", { anchor: anchor.index })));
  }
  return box;
}

function drawAnchor(anchor) {
  const marker = L.marker([anchor.lat, anchor.lon], {
    icon: symbolIcon(String(anchor.index + 1), anchor.movable ? "reroute-via" : "leg-anchor-fixed"),
    draggable: anchor.movable, zIndexOffset: ANCHOR_Z_OFFSET, title: `Steunpunt ${anchor.index + 1}`,
  });
  marker.on("dragend", () => editorPost("anchor", { anchor: anchor.index, place: placeText(marker.getLatLng()) }));
  marker.on("click", () => showPopupAt(marker, anchorPopup(anchor)));
  legsView.layers.push(marker.addTo(planView.map));
}

function showLegs(on) {
  // With Steunpunten chosen, the legs and support points lie over the route.
  clearLegs();
  if (on) {
    (planView.legs || []).forEach(drawLeg);
    (planView.anchors || []).forEach(drawAnchor);
  }
}
