"""A configuration example is read, and the files deliberately left alone are named.

`.env.example` is the one file in a repository where a live credential most often
hides, and it used to fall through to Unknown: no rule read it, so the secret
detector never saw it. These tests pin both sides - the examples are analysed,
and LICENSE, .gitignore, .python-version and .gitkeep are still not analysed,
with that decision stated rather than silent.
"""

from __future__ import annotations

from pathlib import Path

from blackbox.detector import detect_file
from blackbox.scanner import analyse_project


def _project(root: Path, files: dict[str, str]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return root


def _file(report: dict, name: str) -> dict:
    return next(item for item in report["files"] if item["path"] == name)


def test_env_example_is_an_environment_file_not_unknown():
    record = detect_file(Path(".env.example"))
    assert record["language"] == "Environment File"
    assert record["maturity"] == "heuristic"


def test_json_example_is_read_as_json():
    record = detect_file(Path("data/example-program.json.example"))
    assert record["language"] == "JSON"
    assert record["maturity"] == "heuristic"


def test_an_env_file_itself_is_read():
    assert detect_file(Path(".env"))["language"] == "Environment File"


def test_a_credential_in_env_example_reaches_the_report(tmp_path: Path):
    # Assembled rather than written as a literal, so this file carries no
    # credential shape of its own.
    value = "AKIA" + "Z7Q4LMNB3XPRTVWY"
    report = analyse_project(
        _project(
            tmp_path / "p",
            {
                ".env.example": "AWS_ACCESS_KEY_ID=%s\nDEBUG=false\n" % value,
                "app.py": "print('hello')\n",
            },
        )
    )
    record = _file(report, ".env.example")
    assert record["language"] == "Environment File"
    findings = [f for f in report["findings"] if f.get("file") == ".env.example"]
    assert findings, "a credential in .env.example must reach the report"
    assert any(str(f.get("category")) == "secret" for f in findings)
    assert value not in str(report)


def test_the_files_left_alone_are_still_left_alone():
    for name in ("LICENSE", ".gitignore", ".python-version", ".gitkeep"):
        record = detect_file(Path(name))
        assert record["language"] == "Unknown"
        assert record["maturity"] == "unsupported"
