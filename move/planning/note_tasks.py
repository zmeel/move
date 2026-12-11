"""Tick or untick a task in Markdown notes: a list item that starts with `[ ]` or `[x]`.

The page knows a task by the number of its line in the notes (counted from 0, as the Markdown
parser counts), so ticking it changes only that one character and keeps the rest as typed.
"""

import re

# "- [ ] tent", "* [x] kachel", "1. [ ] fiets", also inside a quote ("> - [ ] ...") and in a
# list that starts on the same line ("1. - [ ] brood").
TASK_LINE = re.compile(r"^(\s*(?:>\s*)*(?:(?:[-*+]|\d{1,9}[.)])\s+)+\[)([ xX])(\])")
DONE_MARK = "x"
OPEN_MARK = " "


def is_task_line(line: str) -> bool:
    """Whether the line is a list item with a task box."""
    return TASK_LINE.match(line) is not None


def toggle_task(text: str, line_index: int, done: bool) -> str | None:
    """The notes with the task on line_index set to done or open; None if it is no task."""
    lines = text.split("\n")
    if not 0 <= line_index < len(lines) or not is_task_line(lines[line_index]):
        return None
    mark = DONE_MARK if done else OPEN_MARK
    lines[line_index] = TASK_LINE.sub(rf"\g<1>{mark}\g<3>", lines[line_index], count=1)
    return "\n".join(lines)
