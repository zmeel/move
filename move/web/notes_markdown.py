"""Notes in Markdown as safe HTML: headings, lists, tasks with a box, links, tables.

HTML typed in the notes is shown as text, never run (`html` off), the parser refuses
`javascript:` and similar links, and images are off (they would load from other sites).
A task (`- [ ] tent`) gets a checkbox that knows its line in the notes, so the page can tick
it without opening the editor (move/planning/note_tasks.py).
"""

import re

from markdown_it import MarkdownIt
from markdown_it.rules_core import StateCore
from markdown_it.token import Token
from markupsafe import Markup

from move.planning.note_tasks import is_task_line

TASK_START = re.compile(r"^\[([ xX])\]\s")
TASK_MARK_LENGTH = 4  # "[ ] "


def task_checkbox(line_index: int, done: bool) -> Token:
    """The checkbox of a task, as HTML the renderer writes out unchanged."""
    token = Token("html_inline", "", 0)
    checked = " checked" if done else ""
    token.content = f'<input type="checkbox" class="note-task" data-line="{line_index}"{checked}>'
    return token


def mark_task(item: Token, inline: Token, lines: list[str]) -> None:
    """Turn the list item into a task: a class on the item and a box before its text.

    Only when its first line is one that ticking can change, so a box never fails to tick.
    """
    match = TASK_START.match(inline.content)
    first = inline.children[0] if inline.children else None
    if match is None or first is None or first.type != "text" or inline.map is None:
        return
    if not is_task_line(lines[inline.map[0]]):
        return
    done = match.group(1) != " "
    item.attrSet("class", "task-item done" if done else "task-item")
    first.content = first.content[TASK_MARK_LENGTH:]
    inline.children.insert(0, task_checkbox(inline.map[0], done))


def add_task_checkboxes(state: StateCore) -> None:
    """Core rule: every list item whose text starts with [ ] or [x] becomes a task."""
    tokens, lines = state.tokens, state.src.split("\n")
    for index, token in enumerate(tokens):
        opens_item = index >= 2 and tokens[index - 2].type == "list_item_open"
        if token.type == "inline" and opens_item:
            mark_task(tokens[index - 2], token, lines)


def new_parser() -> MarkdownIt:
    """CommonMark with tables and strikethrough; a new line in a paragraph stays a new line."""
    parser = MarkdownIt("commonmark", {"html": False, "breaks": True})
    parser.enable(["table", "strikethrough"])
    parser.disable("image")  # no images from other sites: they would see who opens the plan
    parser.core.ruler.push("task_checkboxes", add_task_checkboxes)
    return parser


PARSER = new_parser()


def render_notes(text: str) -> Markup:
    """The notes as HTML that is safe to put on the page."""
    return Markup(PARSER.render(text))  # noqa: S704 - html is off, so the output is escaped
