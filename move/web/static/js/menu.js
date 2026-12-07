// The menu button on narrow screens: shows and hides the main menu.
// Loaded in <head> without defer, so the "js" class is set before the page is drawn;
// without JavaScript the menu simply wraps under the logo.
"use strict";

document.documentElement.classList.add("js");

function setMenuOpen(button, open) {
  button.setAttribute("aria-expanded", String(open));
  document.getElementById(button.getAttribute("aria-controls")).classList.toggle("open", open);
}

document.addEventListener("DOMContentLoaded", () => {
  const button = document.querySelector(".menu-toggle");
  if (!button) return;
  button.addEventListener("click", () => {
    setMenuOpen(button, button.getAttribute("aria-expanded") !== "true");
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") setMenuOpen(button, false);
  });
});
