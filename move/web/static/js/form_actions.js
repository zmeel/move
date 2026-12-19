// Behaviour of forms without inline handlers, which the content security policy forbids:
// - data-confirm on a form: ask before it is sent, also before htmx sends it;
// - data-auto-submit on a select: send its form as soon as the choice changes, to the address
//   in data-submit-action when there is one (for example to come back at the same chart).
"use strict";

function confirmBeforeSending(event) {
  const message = event.target.dataset.confirm;
  if (message && !window.confirm(message)) {
    event.preventDefault();
    event.stopPropagation(); // in the capture phase: htmx on the form never hears of it
  }
}

function submitOnChange(event) {
  const field = event.target;
  if (!field.matches("[data-auto-submit]") || !field.form) {
    return;
  }
  if (field.dataset.submitAction) {
    field.form.action = field.dataset.submitAction;
  }
  field.form.submit();
}

document.addEventListener("submit", confirmBeforeSending, true);
document.addEventListener("change", submitOnChange);
