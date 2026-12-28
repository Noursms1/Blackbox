"""The trace, in order, on the page, and never read as a duration.

A trace is the one input that turns a static statement into an observation. The
format records events, not timings, so what the page draws is the order they ran
in - and it says so where it is read, because a waterfall is normally a picture
of time.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from blackbox import reports, trace as trace_module  # noqa: E402

TRACE_TEXT = """blackbox-trace v1
# a comment
Main.frm:13
customer.asp:3
customer.asp:6 2
"""


def _trace(tmp_path: Path):
    path = tmp_path / "run.trace"
    path.write_text(TRACE_TEXT, encoding="utf-8")
    return trace_module.load_trace(path)


def test_the_trace_keeps_the_order_it_recorded(tmp_path):
    loaded = _trace(tmp_path)
    assert list(loaded.sequence) == [
        ("Main.frm", 13),
        ("customer.asp", 3),
        ("customer.asp", 6),
    ]


def test_the_section_says_what_it_is_and_what_it_is_not(tmp_path):
    from blackbox.scanner import _trace_waterfall

    section = _trace_waterfall(_trace(tmp_path))
    assert section["available"] is True
    assert [row["file"] for row in section["rows"]] == [
        "Main.frm",
        "customer.asp",
        "customer.asp",
    ]
    assert all(row["state"] == "OBSERVED_EXECUTION" for row in section["rows"])
    assert "no timestamp and no duration" in section["note"]
    assert section["truncated"] is False


def test_without_a_trace_the_section_says_nothing_is_an_observation():
    from blackbox.scanner import _trace_waterfall

    section = _trace_waterfall(None)
    assert section["available"] is False
    assert section["rows"] == []
    assert "every statement is static" in section["why_not"]
    assert "no execution trace was supplied" in reports._trace_html({"trace_waterfall": section})


def test_the_page_draws_a_position_and_not_a_length(tmp_path):
    from blackbox.scanner import _trace_waterfall

    html = reports._trace_html({"trace_waterfall": _trace_waterfall(_trace(tmp_path))})
    assert html.count('class="trace-bar"') == 3
    assert "margin-left:0.0%" in html
    assert "margin-left:66.7%" in html
    assert "OBSERVED_EXECUTION" in html


def test_a_bounded_sequence_says_it_is_a_page_not_the_trace(tmp_path):
    from blackbox.scanner import _trace_waterfall

    loaded = _trace(tmp_path)
    object.__setattr__(loaded, "records", 500)
    section = _trace_waterfall(loaded)
    assert section["truncated"] is True
    html = reports._trace_html({"trace_waterfall": section})
    assert "Showing the first 3 of 500 recorded events" in html


def test_the_table_scrolls_at_a_narrow_width_instead_of_breaking_the_state(tmp_path):
    """A 420-wide render broke OBSERVED_EXECUTION into two-letter pieces.

    The table was width:100% of a narrow wrapper, so the last column was crushed
    rather than the wrapper scrolling. The class carries a min-width and the state
    column no longer wraps anywhere.
    """

    from blackbox.scanner import _trace_waterfall

    html = reports._trace_html({"trace_waterfall": _trace_waterfall(_trace(tmp_path))})
    assert 'class="trace-table"' in html

    page = Path(reports.__file__).read_text(encoding="utf-8")
    assert ".trace-table {{ min-width: 560px; }}" in page
    assert ".trace-table td:last-child, .trace-table th:last-child" in page


def test_an_undeclared_watch_set_is_named_as_undeclared(tmp_path):
    """Five observed rows under "Watched: nothing named" reads as a contradiction."""

    from blackbox.scanner import _trace_waterfall

    html = reports._trace_html({"trace_waterfall": _trace_waterfall(_trace(tmp_path))})
    assert "nothing named" not in html
    assert "does not declare which files it watched" in html
    assert "not evidence that a line did not run" in html
