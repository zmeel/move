"""The numbers of the route editor's sidebar: a change that rounds to nothing reads 'gelijk'."""

from move.web.route_editor_page import RouteNumbers, km_difference, m_difference, stat_lines


def test_a_change_that_rounds_to_nothing_reads_gelijk() -> None:
    assert km_difference(40) == "gelijk"  # 0,04 km rounds to 0,0
    assert km_difference(-400) == "−0,4 km"
    assert m_difference(0.4) == "gelijk"
    assert m_difference(-12.2) == "−12 m"


def test_the_lines_show_a_change_only_with_changes_not_saved() -> None:
    now = RouteNumbers(10_000, 200, 150)
    saved = RouteNumbers(10_020, 200, 160)
    changed = [(line.label, line.change) for line in stat_lines(now, saved, True)]
    assert changed == [("Afstand", "gelijk"), ("Klimmen", "gelijk"), ("Dalen", "−10 m")]
    assert all(line.change == "" for line in stat_lines(now, now, False))
