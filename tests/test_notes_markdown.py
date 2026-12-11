"""Notes in Markdown become safe HTML, with a checkbox per task that knows its line."""

from move.web.notes_markdown import render_notes


def test_markdown_is_formatted_and_a_new_line_stays() -> None:
    html = render_notes("# Reis\n**Tent** mee\nen _kachel_")
    assert "<h1>Reis</h1>" in html
    assert "<strong>Tent</strong> mee<br />\nen <em>kachel</em>" in html


def test_typed_html_and_script_links_are_not_run() -> None:
    html = render_notes(
        "<script>alert(1)</script> [klik](javascript:alert(1)) <img src=x onerror=y>"
    )
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert "href" not in html and "<img" not in html
    assert "<img" not in render_notes("![foto](https://example.org/pixel.png)")


def test_tasks_get_a_box_with_their_line() -> None:
    html = render_notes("Paklijst\n\n- [ ] tent\n- [x] **kachel**\n- gewoon")
    assert (
        '<li class="task-item"><input type="checkbox" class="note-task" data-line="2">tent' in html
    )
    assert (
        'class="task-item done"><input type="checkbox" class="note-task" data-line="3" checked>'
        in html
    )
    assert "<li>gewoon</li>" in html


def test_brackets_outside_a_list_stay_text() -> None:
    assert "<p>[ ] geen taak</p>" in render_notes("[ ] geen taak")
    assert "checkbox" not in render_notes("- [ ]")


def test_every_box_shown_is_one_that_ticking_can_change() -> None:
    nested = str(render_notes("1. - [ ] brood"))
    assert 'data-line="0"' in nested
    # The box on the line after the list marker: ticking could not find it, so no box.
    lazy = str(render_notes("-\n  [ ] kaas"))
    assert "note-task" not in lazy
    assert "[ ] kaas" in lazy
