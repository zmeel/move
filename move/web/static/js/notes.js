// Notes of a plan or of a day (_notes.html). The read view shows the Markdown formatted; a click
// on it or on Bewerken opens the editor in a dialog, with a toolbar that adds Markdown, a preview
// made by the server, Ctrl+S to save and Esc to close (asking first when text would be lost).
// Text not yet saved stays in localStorage until the page shows it saved, or it is thrown away.
// Ticking a task in the read view saves at once, one tick after the other, without the editor.
// The toolbar's Markdown comes from notes_format.js.
"use strict";

const NOTES_DRAFT_PREFIX = "move.notes.";
function notesParts(section) {
  const part = (selector) => section.querySelector(selector);
  return {
    section,
    url: section.dataset.notesUrl,
    view: part(".notes-view"),
    status: part(".notes-status"),
    dialog: part(".notes-editor"),
    form: part(".notes-form"),
    text: part(".notes-text"),
    preview: part(".notes-preview"),
    version: part("input[name=notes_version]"),
    csrfToken: part("input[name=csrf_token]").value,
    queue: Promise.resolve(), // ticks are sent one after the other, each with the latest version
  };
}

function isDirty(notes) {
  return notes.mustKeep || notes.text.value !== notes.saved;
}

function draftKey(notes) {
  return NOTES_DRAFT_PREFIX + notes.url;
}

function storeDraft(notes) {
  try {
    if (isDirty(notes)) {
      const draft = { text: notes.text.value, version: notes.version.value };
      localStorage.setItem(draftKey(notes), JSON.stringify(draft));
    } else {
      localStorage.removeItem(draftKey(notes));
    }
  } catch (error) {
    console.error(error); // without storage only the safety net is missing
  }
}

function forgetDraft(notes) {
  try {
    localStorage.removeItem(draftKey(notes));
  } catch (error) {
    console.error(error);
  }
}

function forgetSavedDraft(notes) {
  // The draft is kept until the page shows it saved: a save without connection loses nothing.
  try {
    const draft = JSON.parse(localStorage.getItem(draftKey(notes)));
    if (draft && draft.text === notes.text.value) {
      forgetDraft(notes);
    }
  } catch (error) {
    console.error(error);
  }
}

function restoreDraft(notes) {
  // With the version it was typed on: if someone saved since, saving shows both texts.
  let draft = null;
  try {
    draft = JSON.parse(localStorage.getItem(draftKey(notes)));
  } catch (error) {
    console.error(error);
  }
  const usable = Boolean(draft && draft.text !== notes.text.value);
  notes.form.querySelector(".notes-draft-note").hidden = !usable;
  if (usable) {
    notes.text.value = draft.text;
    notes.version.value = draft.version;
  }
}

async function loadPreview(notes) {
  notes.preview.textContent = "Voorbeeld laden…";
  const body = new FormData();
  body.append("csrf_token", notes.csrfToken);
  body.append("notes", notes.text.value);
  try {
    const response = await fetch("/notes/preview", { method: "POST", body });
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }
    notes.preview.innerHTML = await response.text(); // made safe by the server (notes_markdown.py)
    notes.preview.querySelectorAll("input").forEach((box) => { box.disabled = true; });
  } catch (error) {
    console.error(error);
    notes.preview.textContent = "Het voorbeeld kon niet laden.";
  }
}

function showTab(notes, tab) {
  const previewing = tab === "preview";
  for (const button of notes.form.querySelectorAll("[data-tab]")) {
    button.setAttribute("aria-pressed", String(button.dataset.tab === tab));
  }
  notes.form.querySelectorAll("[data-format]").forEach((button) => { button.disabled = previewing; });
  notes.text.hidden = previewing;
  notes.preview.hidden = !previewing;
  if (previewing) {
    loadPreview(notes);
  }
}

function openEditor(notes) {
  if (!notes.restored) {
    restoreDraft(notes);
    notes.restored = true;
  }
  showTab(notes, "write");
  if (!notes.dialog.open) {
    notes.dialog.showModal();
  }
  notes.text.focus();
}

function closeEditor(notes) {
  if (isDirty(notes) && !confirm("Niet-opgeslagen wijzigingen weggooien?")) {
    return;
  }
  notes.mustKeep = false;
  notes.text.value = notes.saved;
  notes.version.value = notes.savedVersion;
  notes.form.querySelector(".notes-draft-note").hidden = true;
  forgetDraft(notes);
  notes.dialog.close();
}

function showStatus(notes, message) {
  notes.status.textContent = message;
  notes.status.hidden = !message;
}

async function postTick(url, body) {
  const response = await fetch(url, { method: "POST", body });
  const answer = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(answer.error || "Opslaan mislukt. Probeer het opnieuw.");
  }
  return answer;
}

function afterTick(notes, box, answer) {
  notes.section.dataset.notesVersion = answer.version;
  box.closest("li").classList.toggle("done", box.checked);
  showStatus(notes, "");
  if (!isDirty(notes)) { // an editor with changes keeps them; saving it shows both texts
    notes.text.value = notes.saved = answer.notes;
    notes.version.value = notes.savedVersion = String(answer.version);
  }
}

async function tickTask(notes, box) {
  const body = new FormData();
  body.append("csrf_token", notes.csrfToken);
  body.append("line", box.dataset.line);
  body.append("done", box.checked ? "1" : "0");
  body.append("notes_version", notes.section.dataset.notesVersion);
  box.disabled = true;
  try {
    afterTick(notes, box, await postTick(`${notes.url}/task`, body));
  } catch (error) {
    box.checked = !box.checked;
    const offline = error.name === "TypeError";
    showStatus(notes, offline ? "Opslaan mislukt. Controleer de verbinding." : error.message);
  } finally {
    box.disabled = false;
  }
}

function onEditorKey(notes, event) {
  if (!(event.ctrlKey || event.metaKey)) {
    return;
  }
  const actions = {
    s: () => notes.form.requestSubmit(),
    b: () => NOTES_FORMATS.bold(notes.text),
    i: () => NOTES_FORMATS.italic(notes.text),
  };
  const action = actions[event.key.toLowerCase()];
  if (action) {
    event.preventDefault();
    action();
  }
}

function connectView(notes) {
  notes.view.addEventListener("click", (event) => {
    if (!event.target.closest("a, input")) {
      openEditor(notes);
    }
  });
  notes.view.addEventListener("change", (event) => {
    if (event.target.matches("input.note-task")) {
      notes.queue = notes.queue.then(() => tickTask(notes, event.target));
    }
  });
  notes.section.querySelector(".notes-open").addEventListener("click", () => openEditor(notes));
}

function connectEditor(notes) {
  const all = (selector, listener) => {
    notes.form.querySelectorAll(selector).forEach((element) => element.addEventListener("click", () => listener(element)));
  };
  all(".notes-cancel", () => closeEditor(notes));
  all("[data-format]", (button) => NOTES_FORMATS[button.dataset.format](notes.text));
  all("[data-tab]", (button) => showTab(notes, button.dataset.tab));
  notes.dialog.addEventListener("cancel", (event) => {
    event.preventDefault(); // Esc: ask first when text would be lost
    closeEditor(notes);
  });
  notes.text.addEventListener("input", () => storeDraft(notes));
  notes.form.addEventListener("keydown", (event) => onEditorKey(notes, event));
}

function initNotes() {
  for (const section of document.querySelectorAll("section.notes")) {
    const notes = notesParts(section);
    notes.saved = notes.text.value;
    notes.savedVersion = notes.version.value;
    forgetSavedDraft(notes);
    connectView(notes);
    connectEditor(notes);
    if (notes.dialog.hasAttribute("data-open-on-load")) {
      // A refused save: the text typed is in the editor and must not be lost by accident.
      notes.restored = notes.mustKeep = true;
      openEditor(notes);
    }
  }
}

document.addEventListener("DOMContentLoaded", initNotes);
