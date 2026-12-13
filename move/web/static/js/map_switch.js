// Planning pages: the switches on the map (routes nearby, surface, adding a waypoint, splitting).
// Each is a checkbox with an icon and a name; on a phone only the icon shows, as a square button
// like the zoom buttons, lit while it is on. The hint of a mode (adding a waypoint, splitting)
// shows in a bar at the top of the map while that mode is on, so the switches stay small. On a
// wide screen the switches stand in two groups of equal width: what the map shows, and modes.
// Uses planView from plan_map.js and textElement from common.js.
"use strict";

function modeHintBar() {
  // One bar for all modes; CSS shows the hint of the mode the map is in (class on the map).
  const map = planView.map.getContainer();
  let bar = map.querySelector(".map-mode-hints");
  if (!bar) {
    bar = document.createElement("div");
    bar.className = "map-mode-hints";
    bar.setAttribute("aria-live", "polite");
    map.appendChild(bar);
  }
  return bar;
}

function switchHint(className, text) {
  const hint = textElement(text);
  hint.className = `${className}-hint`;
  modeHintBar().appendChild(hint);
}

function switchLabel(icon, name, checkbox) {
  const label = document.createElement("label");
  label.title = name;
  const iconElement = textElement(icon);
  iconElement.className = "map-switch-icon";
  iconElement.setAttribute("aria-hidden", "true");
  const nameElement = textElement(name);
  nameElement.className = "map-switch-name";
  label.append(checkbox, iconElement, nameElement);
  return label;
}

function mapSwitch({ className, icon, name, hint }) {
  // Returns the control's box, its checkbox and its label (for a status after the name).
  // Two groups (style.css): a mode makes a tap on the map do something and has a hint; only
  // one mode is on at a time. The others show something on the map.
  const group = hint ? "map-switch-mode" : "map-switch-view";
  const box = L.DomUtil.create("div", `leaflet-bar map-switch ${group} ${className}`);
  const checkbox = document.createElement("input");
  checkbox.type = "checkbox";
  const label = switchLabel(icon, name, checkbox);
  box.appendChild(label);
  L.DomEvent.disableClickPropagation(box);
  if (hint) {
    switchHint(className, hint);
  }
  return { box, checkbox, label };
}
