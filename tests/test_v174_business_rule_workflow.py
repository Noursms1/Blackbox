"""Business-rule candidates as a list, with their place, their pattern and a bound.

The owner's ruling of 28 December 2026: a list grouped by file, no columns, no
links between neighbours, each candidate stating its rank in its file and in the
tree, its hit pattern, its citation, and the number of files and lines examined;
the bound is `rule_candidates = 200`, ordered by file and source, with the total
and the omitted count declared, and the page saying these are the first 200 and
not a representative sample.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from blackbox import limits, reports  # noqa: E402
from blackbox.models import BusinessRule, Evidence  # noqa: E402
from blackbox.scanner import _business_rule_section  # noqa: E402


def _rule(file: str, line: int, rule_type: str = "calculation") -> BusinessRule:
    return BusinessRule(
        rule_type=rule_type,
        description="Financial or calculation rule candidate",
        language="Pascal",
        confidence=0.55,
        status="inferred",
        evidence=Evidence(
            file=file,
            line=line,
            excerpt="Total := Amount * Rate;",
            method="business-rule heuristic",
        ),
    )


def test_candidates_are_a_list_ordered_by_file_and_line():
    section = _business_rule_section(
        [_rule("B.pas", 40), _rule("A.pas", 30), _rule("A.pas", 10, "conditional-rule")],
        limits.Limits(),
    )
    assert [row["file"] for row in section["rows"]] == ["A.pas", "A.pas", "B.pas"]
    assert [row["line"] for row in section["rows"]] == [10, 30, 40]
    assert section["rows"][0]["pattern"] == "conditional-rule"
    assert section["rows"][0]["cited"] == "A.pas:10"


def test_each_row_states_its_place_in_the_file_and_in_the_tree():
    section = _business_rule_section(
        [_rule("A.pas", 10), _rule("A.pas", 30), _rule("B.pas", 5)], limits.Limits()
    )
    first, second, third = section["rows"]
    assert (first["rank_in_file"], first["count_in_file"], first["total_in_tree"]) == (1, 2, 3)
    assert (second["rank_in_file"], second["count_in_file"]) == (2, 2)
    assert (third["rank_in_file"], third["count_in_file"], third["total_in_tree"]) == (1, 1, 3)


def test_the_section_carries_what_was_examined():
    section = _business_rule_section(
        [_rule("A.pas", 10)], limits.Limits(), {"files": 12, "lines": 340}
    )
    assert section["examined"] == {"files": 12, "lines": 340}


def test_the_bound_is_the_register_value_and_a_cut_is_declared():
    budgets = limits.Limits()
    many = [_rule("A.pas", line) for line in range(1, limits.value_of("rule_candidates") + 6)]
    section = _business_rule_section(many, budgets)
    assert section["bound"] == limits.value_of("rule_candidates") == 200
    assert section["shown"] == 200
    assert section["omitted"] == 5
    assert section["truncated"] is True
    assert "rule_candidates" in budgets.section()["reached"]


def test_the_page_is_a_list_with_no_links_and_no_columns():
    section = _business_rule_section(
        [_rule("A.pas", 10), _rule("A.pas", 20), _rule("B.pas", 5)],
        limits.Limits(),
        {"files": 3, "lines": 90},
    )
    html = reports._business_rules_html({"business_rules": section})
    assert 'class="candidates"' in html
    assert "1 of 2 in the file, out of 3 in the tree" in html
    # No diagram, no links between neighbours.
    assert "flow-node" not in html
    assert "proven transition" not in html
    assert "<table" not in html


def test_the_page_says_these_are_the_first_200_not_a_sample():
    many = [_rule("A.pas", line) for line in range(1, 206)]
    section = _business_rule_section(many, limits.Limits())
    html = reports._business_rules_html({"business_rules": section})
    assert "not a representative sample" in html
    assert "5 further candidates are omitted" in html


def test_an_empty_tree_says_no_pattern_matched_rather_than_no_rules():
    html = reports._business_rules_html({"business_rules": {"rows": []}})
    assert "no pattern matched" in html
    assert "not that the tree holds no rules" in html
