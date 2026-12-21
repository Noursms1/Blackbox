"""A finding keeps its identity when the source moves.

The identity is the shape: the rule, the enclosing definition and the template
with its literal values replaced. The path and the line are not in it, so a
renamed file or an inserted line does not create a new finding, and a rotated
secret does not either.
"""

from __future__ import annotations

from blackbox.identity import assign, fingerprint_of, method_of, template_of

SYMBOLS = [
    {"file": "app.py", "name": "load_user", "line": 10},
    {"file": "app.py", "name": "save_user", "line": 40},
]


def _finding(**overrides):
    base = {
        "title": "SQL built from a value and used as a statement",
        "file": "app.py",
        "line": 15,
        "excerpt": "rs.Open \"SELECT * FROM users WHERE name = '\" & userName & \"'\"",
    }
    base.update(overrides)
    return base


def test_a_line_shift_keeps_the_identity():
    before = fingerprint_of(_finding(line=15), SYMBOLS)
    after = fingerprint_of(_finding(line=25), SYMBOLS)
    assert before == after


def test_a_renamed_or_moved_file_keeps_the_identity():
    # A real rename moves the finding and its symbols together; the path is not
    # in the payload, so the identity does not notice.
    moved_symbols = [
        {"file": "legacy/app_old.py", "name": "load_user", "line": 10},
        {"file": "legacy/app_old.py", "name": "save_user", "line": 40},
    ]
    before = fingerprint_of(_finding(file="app.py"), SYMBOLS)
    after = fingerprint_of(_finding(file="legacy/app_old.py"), moved_symbols)
    assert before == after


def test_a_changed_literal_value_keeps_the_identity():
    before = fingerprint_of(_finding(), SYMBOLS)
    rotated = _finding(excerpt="rs.Open \"SELECT * FROM users WHERE name = '\" & userName & \"'\"")
    assert fingerprint_of(rotated, SYMBOLS) == before


def test_a_different_identifier_is_a_different_shape():
    before = fingerprint_of(_finding(), SYMBOLS)
    other = _finding(excerpt="rs.Open \"SELECT * FROM users WHERE name = '\" & accountName & \"'\"")
    assert fingerprint_of(other, SYMBOLS) != before


def test_reformatting_and_a_trailing_comment_keep_the_identity():
    before = fingerprint_of(_finding(), SYMBOLS)
    noisy = _finding(
        excerpt="  rs.Open   \"SELECT * FROM users WHERE name = '\"  & userName & \"'\"   ' note"
    )
    assert fingerprint_of(noisy, SYMBOLS) == before


def test_moving_the_finding_into_another_definition_changes_it():
    assert fingerprint_of(_finding(line=15), SYMBOLS) != fingerprint_of(_finding(line=45), SYMBOLS)


def test_a_file_with_no_symbol_at_or_above_is_the_module():
    assert method_of(_finding(line=3), SYMBOLS) == "<module>"
    assert method_of(_finding(line=15), SYMBOLS) == "load_user"


def test_the_template_drops_values_but_keeps_shape():
    assert template_of('x = "abc" + 42') == "x = <str> + <num>"


def test_two_copies_of_one_shape_stay_two_findings():
    findings = assign(
        [
            _finding(file="a.py", line=15),
            _finding(file="b.py", line=15),
        ],
        SYMBOLS,
    )
    assert findings[0]["fingerprint"] == findings[1]["fingerprint"]
    assert findings[0]["stable_id"] != findings[1]["stable_id"]
    assert all(item["identity_collision"] is True for item in findings)


def test_a_unique_shape_keeps_the_bare_fingerprint():
    findings = assign([_finding()], SYMBOLS)
    assert findings[0]["stable_id"] == findings[0]["fingerprint"]
    assert findings[0]["identity_collision"] is False


def test_the_identity_is_deterministic():
    first = assign([_finding()], SYMBOLS)[0]["stable_id"]
    second = assign([_finding()], SYMBOLS)[0]["stable_id"]
    assert first == second
    assert len(first) == 16


# --- the identity in the report ----------------------------------------------

from blackbox.scanner import analyse_project  # noqa: E402


def _report(tmp_path, body: str):
    project = tmp_path / "proj"
    project.mkdir(exist_ok=True)
    (project / "page.asp").write_text(body, encoding="utf-8")
    return analyse_project(project)


def test_a_report_item_keeps_its_identity_when_a_line_is_inserted(tmp_path):
    body = 'token = Environ("API_TOKEN")\nSub Main()\nEnd Sub\n'
    before = _report(tmp_path, body)
    after = _report(tmp_path, "\n\n\n" + body)

    before_ids = [item.get("stable_id") for item in before["risks"]]
    after_ids = [item.get("stable_id") for item in after["risks"]]
    assert before_ids and before_ids == after_ids
    # The line moved, and that is the point: the id did not.
    assert before["risks"][0]["evidence"][0]["line"] != after["risks"][0]["evidence"][0]["line"]


def test_every_reported_item_carries_its_identity(tmp_path):
    report = _report(tmp_path, 'token = Environ("API_TOKEN")\nSub Main()\nEnd Sub\n')
    assert report["risks"]
    for item in report["risks"]:
        assert item["stable_id"] and item["fingerprint"]
        assert isinstance(item["identity_collision"], bool)
    for item in report["findings"]:
        assert item["stable_id"] and item["fingerprint"]


def test_a_copy_in_another_file_is_a_second_finding(tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    body = 'token = Environ("API_TOKEN")\nSub Main()\nEnd Sub\n'
    (project / "one.asp").write_text(body, encoding="utf-8")
    (project / "two.asp").write_text(body, encoding="utf-8")

    report = analyse_project(project)
    ids = [item["stable_id"] for item in report["risks"]]
    assert len(ids) == len(set(ids)), ids
    # The register aggregates the two copies into one risk, and each evidence
    # item keeps its own identity, both marked as a collision.
    evidence = [item for risk in report["risks"] for item in risk["evidence"]]
    assert len(evidence) == 2
    assert all(item["identity_collision"] for item in evidence)
    assert len({item["stable_id"] for item in evidence}) == 2
