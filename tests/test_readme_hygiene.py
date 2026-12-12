from pathlib import Path


def test_readme_documents_apply_safety_and_test_requirements() -> None:
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(
        encoding="utf-8"
    )

    assert "does not modify source files" not in readme
    assert "`--yes`" in readme
    assert "interactive confirmation" in readme
    assert "dedicated apply branch" in readme
    assert "does not automatically merge that branch" in readme
    assert "push changes to a remote" in readme
    assert "## Testing" in readme
    assert "non-root" in readme
    assert "`BLACKBOX_ALLOW_ROOT=1`" in readme
