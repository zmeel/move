"""Ticking a task in Markdown notes changes only the box on that line."""

from move.planning.note_tasks import is_task_line, toggle_task

NOTES = (
    "## Paklijst\n- [ ] tent\n* [x] kachel\n1. [ ] fiets\n> - [ ] in een citaat\ngewoon [ ] tekst"
)


def test_task_lines_are_list_items_with_a_box() -> None:
    lines = NOTES.split("\n")
    assert [is_task_line(line) for line in lines] == [False, True, True, True, True, False]


def test_ticking_changes_only_that_line() -> None:
    ticked = toggle_task(NOTES, 1, done=True)
    assert ticked == NOTES.replace("- [ ] tent", "- [x] tent")
    assert toggle_task(NOTES, 2, done=False) == NOTES.replace("* [x] kachel", "* [ ] kachel")
    assert toggle_task(NOTES, 3, done=True).split("\n")[3] == "1. [x] fiets"
    assert toggle_task(NOTES, 4, done=True).split("\n")[4] == "> - [x] in een citaat"


def test_ticking_a_done_task_again_keeps_it_done() -> None:
    assert toggle_task(NOTES, 2, done=True) == NOTES


def test_a_line_without_a_task_is_refused() -> None:
    assert toggle_task(NOTES, 0, done=True) is None
    assert toggle_task(NOTES, 5, done=True) is None
    assert toggle_task(NOTES, 6, done=True) is None
    assert toggle_task(NOTES, -1, done=True) is None


def test_a_task_in_a_list_that_starts_on_the_same_line_can_be_ticked() -> None:
    assert toggle_task("1. - [ ] brood", 0, True) == "1. - [x] brood"
    assert toggle_task("- - [x] kaas", 0, False) == "- - [ ] kaas"
