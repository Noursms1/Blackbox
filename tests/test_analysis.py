from pathlib import Path

from blackbox.scanner import analyse_project

FIXTURE = Path(__file__).parent / "fixtures" / "legacy_sample"

def test_fixture_is_discovered():
    report = analyse_project(FIXTURE)

    assert report["summary"]["total_files"] == 7
    assert report["summary"]["legacy_files"] >= 6
    assert report["analysis"]["source_execution_performed"] is False

def test_legacy_languages_are_detected():
    report = analyse_project(FIXTURE)
    languages = report["summary"]["languages"]

    assert "Visual Basic 6 Project" in languages
    assert "Visual Basic 6 Form" in languages
    assert "Delphi / Object Pascal" in languages
    assert "Classic ASP" in languages
    assert "COBOL" in languages
    assert "Oracle PL/SQL Package Body" in languages

def test_dependencies_are_extracted_with_evidence():
    report = analyse_project(FIXTURE)
    dependencies = report["dependencies"]

    assert dependencies
    assert all(item["evidence"]["file"] for item in dependencies)
    assert all(item["evidence"]["line"] is not None for item in dependencies)

def test_business_rule_candidates_are_not_marked_confirmed():
    report = analyse_project(FIXTURE)
    rules = report["business_rules"]

    assert rules
    assert all(item["status"] == "inferred" for item in rules)

def test_modernization_plans_are_generated():
    report = analyse_project(FIXTURE)
    plans = report["modernization"]["plans"]
    families = {item["technology_family"] for item in plans}

    assert "Visual Basic 6" in families
    assert "Delphi" in families
    assert "COBOL" in families
    assert "Classic ASP" in families

def test_missing_directory_fails():
    missing = FIXTURE / "does-not-exist"

    try:
        analyse_project(missing)
    except FileNotFoundError:
        return

    raise AssertionError("Missing directory should raise FileNotFoundError")
