// Drafts of notes (notes.js): text typed in the editor but not yet saved stays in localStorage,
// with the version it was typed on, until the page shows it saved or it is thrown away. pwa.js
// removes every draft when someone else logs in on this browser.
"use strict";

const NOTES_DRAFT_PREFIX = "move.notes.";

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
