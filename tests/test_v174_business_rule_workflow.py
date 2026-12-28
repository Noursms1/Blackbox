"""Business-rule candidates reach the report, in order, with their citations.

They were extracted by every adapter and never carried into a report, so the
limitation line promising "candidates, not verified facts" described something a
reader could not see. The workflow draws them per file in source order, and the
only thing it claims about two neighbours is that one was written after the
other.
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


def test_candidates_are_grouped_by_file_and_ordered_by_line():
    budgets = limits.Limits()
    section = _business_rule_section(
        [_rule("B.pas", 40), _rule("A.pas", 30), _rule("A.pas", 10, "conditional-rule")],
        budgets,
    )
    assert [entry["file"] for entry in section["files"]] == ["A.pas", "B.pas"]
    assert [row["line"] for row in section["files"][0]["candidates"]] == [10, 30]
    assert section["files"][0]["candidates"][0]["cited"] == "A.pas:10"
    assert section["by_type"] == {"calculation": 2, "conditional-rule": 1}


def test_the_section_says_what_the_order_is_and_is_not():
    section = _business_rule_section([_rule("A.pas", 10)], limits.Limits())
    assert "source order" in section["note"]
    assert "not a transition anything observed" in section["note"]
    assert "no rule here is a verified business fact" in section["note"]


def test_the_bound_is_named_and_a_cut_is_reported():
    budgets = limits.Limits()
    many = [_rule("A.pas", line) for line in range(1, limits.value_of("business_rule_candidates") + 5)]
    section = _business_rule_section(many, budgets)
    assert section["truncated"] is True
    assert section["shown"] == limits.value_of("business_rule_candidates")
    assert "business_rule_candidates" in budgets.section()["reached"]


def test_the_page_draws_one_node_per_candidate_and_links_only_inside_a_file():
    section = _business_rule_section(
        [_rule("A.pas", 10), _rule("A.pas", 20), _rule("B.pas", 5)], limits.Limits()
    )
    html = reports._business_rules_html({"business_rules": section})
    assert html.count('class="flow-node"') == 3
    # Two candidates in A.pas are one link; the single candidate in B.pas has none.
    assert html.count("next in source order, not a proven transition") == 1


def test_an_empty_tree_says_no_pattern_matched_rather_than_no_rules():
    html = reports._business_rules_html({"business_rules": {"files": []}})
    assert "no pattern matched" in html
    assert "not that the tree holds no rules" in html
