"""What the tool could not read, what it read instead, and what it says about itself."""

from __future__ import annotations

from pathlib import Path

from blackbox.gaps import adapter_limits, capability_gaps, gap_markdown
from blackbox.reports import write_bundle
from blackbox.scanner import analyse_project
from blackbox.sniff import identify

MANIFEST = '{"manifest_version": 3, "name": "Helper", "version": "1.0", "background": {"service_worker": "bg.js"}}'


def _project(root: Path) -> Path:
    (root / "src").mkdir(parents=True)
    (root / "manifest.json").write_text(MANIFEST, encoding="utf-8")
    (root / "bg.js").write_text("const apiKey = 'sk_live_abcd1234';\n", encoding="utf-8")
    (root / "popup.html").write_text(
        '<!doctype html><html><head><title>Popup</title>'
        '<link rel="stylesheet" href="popup.css"></head>'
        '<body><form><input name="q" id="q"></form>'
        '<script src="bg.js"></script></body></html>\n',
        encoding="utf-8",
    )
    (root / "popup.css").write_text("body{margin:0}\n", encoding="utf-8")
    (root / "src" / "panel.vue").write_text(
        "<template><div>{{x}}</div></template><script>export default {}</script>\n",
        encoding="utf-8",
    )
    (root / "icon.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)
    (root / "LICENSE").write_text("MIT License\n", encoding="utf-8")
    return root


def test_the_gap_record_names_what_could_not_be_read(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    gaps = report["capability_gaps"]
    assert gaps["files_total"] > gaps["files_analysed"]
    extensions = {gap["extension"]: gap for gap in gaps["gaps"]}
    assert ".png" in extensions
    assert extensions[".png"]["kinds"] == {"PNG image": 1}
    assert extensions[".png"]["worth_an_adapter"] is False


def test_the_next_adapter_is_chosen_from_the_evidence(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    next_adapter = report["capability_gaps"]["next_adapter"]
    assert next_adapter is not None
    assert next_adapter["target"] == ".vue"
    assert next_adapter["kinds"] == {"single-file component (template plus script)": 1}
    assert next_adapter["why"]


def test_html_is_understood_and_css_is_not_a_gap(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    languages = {item["language"] for item in report["adapter_limits"]}
    assert "HTML" in languages
    assert "CSS" in languages
    css = next(item for item in report["adapter_limits"] if item["language"] == "CSS")
    assert "nothing to analyse" in css["maturity"]
    assert "expected answer" in css["what_a_zero_means"]
    # The page became a screen with its form and its script.
    screen = next(
        item for item in report["system"]["screens"] if item["file"] == "popup.html"
    )
    assert screen["caption"] == "Popup"
    assert "q" in screen["controls"]
    assert "bg.js" in screen["event_handlers"]


def test_every_unknown_file_is_identified_by_content(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    sniffed = {item["path"]: item for item in report["sniffed_unknowns"]}
    assert sniffed["icon.png"]["kind"] == "PNG image"
    assert sniffed["LICENSE"]["kind"] == "licence text"
    assert sniffed["src/panel.vue"]["kind"].startswith("single-file component")
    for item in sniffed.values():
        assert item["evidence"]


def test_the_pipeline_says_which_stages_are_built(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    stages = {item["stage"]: item for item in report["pipeline"]}
    assert list(stages) == [
        "scan",
        "identify",
        "analyse",
        "understand",
        "detect",
        "verify",
        "modernize",
        "generate",
        "validate",
    ]
    assert stages["scan"]["status"] == "built"
    assert stages["verify"]["status"] == "not built"
    assert stages["generate"]["status"] == "not built"
    assert stages["validate"]["status"] == "not built"
    for item in stages.values():
        assert item["what_it_produces"]


def test_the_gap_record_is_written_as_a_file(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    written = write_bundle(report, tmp_path / "out", unlabeled=True)
    names = {path.name for path in written}
    assert "capability_gaps.json" in names
    assert "capability_gaps.md" in names
    body = (tmp_path / "out" / "capability_gaps.md").read_text(encoding="utf-8")
    assert "Next adapter, from the evidence" in body
    assert ".vue" in body


def test_the_record_survives_a_project_with_no_gaps(tmp_path: Path):
    root = tmp_path / "clean"
    root.mkdir()
    (root / "app.js").write_text("var a = 1;\n", encoding="utf-8")
    report = analyse_project(root)
    gaps = report["capability_gaps"]
    assert gaps["gaps"] == []
    assert gaps["next_adapter"] is None
    assert "Next adapter: none" in gap_markdown(gaps)


def test_a_file_it_cannot_place_is_not_given_a_type(tmp_path: Path):
    path = tmp_path / "blob.bin"
    path.write_bytes(bytes(range(256)) * 4)
    identity = identify(path)
    assert identity["kind"] in {"binary data", "unidentified"}
    assert identity["evidence"]
