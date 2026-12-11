// Notes editor, toolbar: put Markdown around the selection (bold, italic, link) or in front of
// the selected lines (heading, list, task). Used by notes.js.
"use strict";

const NOTES_FORMATS = {
  bold: (editor) => wrapSelection(editor, "**", "**", "vet"),
  italic: (editor) => wrapSelection(editor, "_", "_", "cursief"),
  heading: (editor) => prefixLines(editor, "## "),
  list: (editor) => prefixLines(editor, "- "),
  task: (editor) => prefixLines(editor, "- [ ] "),
  link: (editor) => wrapSelection(editor, "[", "](https://)", "tekst"),
};

function insertText(editor, text, start, end) {
  // execCommand keeps the browser's undo (Ctrl+Z); setRangeText is the fallback.
  editor.focus();
  editor.setSelectionRange(start, end);
  if (!document.execCommand("insertText", false, text)) {
    editor.setRangeText(text, start, end, "end");
    editor.dispatchEvent(new Event("input"));
  }
}

function wrapSelection(editor, before, after, placeholder) {
  const { selectionStart: start, selectionEnd: end, value } = editor;
  const chosen = value.slice(start, end) || placeholder;
  insertText(editor, before + chosen + after, start, end);
  editor.setSelectionRange(start + before.length, start + before.length + chosen.length);
}

function prefixLines(editor, prefix) {
  // Every selected line (or the line of the cursor) gets the prefix; a second click removes it.
  const { value, selectionStart, selectionEnd } = editor;
  const start = value.lastIndexOf("\n", selectionStart - 1) + 1;
  const lineEnd = value.indexOf("\n", selectionEnd);
  const end = lineEnd === -1 ? value.length : lineEnd;
  const lines = value.slice(start, end).split("\n");
  const remove = lines.every((line) => line.startsWith(prefix));
  const changed = lines.map((line) => (remove ? line.slice(prefix.length) : prefix + line));
  insertText(editor, changed.join("\n"), start, end);
}
