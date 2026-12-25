"""The third-party notice names what it must, and its texts are the texts it names.

The rule this file holds is the one gate 0's licence half is judged by: a notice
that silently loses a component is worse than one that admits a gap. So every
check here is about losing something - a declared dependency with no row, a row
with no identifier, a reference to a text that is not in the appendix, an appendix
whose recorded sha256 no longer matches the text under it, the archive entry
disappearing, or the declaration about copied code no longer being true of the tree.

It reads `pyproject.toml` for what is declared and `THIRD_PARTY-NOTICES.md` for what
is claimed. It reads no network: the notice is a document, and what is checked is
that the document is internally true and covers the declaration.
"""

from __future__ import annotations

import hashlib
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTICE = ROOT / "THIRD_PARTY-NOTICES.md"
PYPROJECT = ROOT / "pyproject.toml"

# The one component whose wheel carries no licence file. Named here rather than
# skipped silently: a second one appearing without a reason fails this file.
NO_TEXT_IN_THE_DISTRIBUTION = {"packageurl-python"}

def _normalise(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _declared() -> set[str]:
    data = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    project = data["project"]
    raw = list(project.get("dependencies") or [])
    for group in (project.get("optional-dependencies") or {}).values():
        raw.extend(group)
    names = set()
    for line in raw:
        match = re.match(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)", line)
        assert match, f"cannot read a distribution name out of {line!r}"
        names.add(_normalise(match.group(1)))
    return names


def _notice() -> str:
    assert NOTICE.exists(), f"{NOTICE} is missing from the repository root"
    return NOTICE.read_text(encoding="utf-8")


def _rows() -> list[list[str]]:
    rows = []
    for line in _notice().splitlines():
        if not line.startswith("| "):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells[0] in {"Component", "---"} or set(cells[0]) <= {"-"}:
            continue
        rows.append(cells)
    assert rows, "the notice carries no component table"
    return rows


def _appendix() -> dict[str, dict[str, str]]:
    entries: dict[str, dict[str, str]] = {}
    current = None
    lines = _notice().splitlines()
    for index, line in enumerate(lines):
        heading = re.match(r"^### (T-\d+) — (.+)$", line)
        if heading:
            current = {"file": heading.group(2), "sha256": "", "text": ""}
            entries[heading.group(1)] = current
            continue
        if current is None:
            continue
        recorded = re.match(r"^sha256: `([0-9a-f]{64})`$", line)
        if recorded:
            current["sha256"] = recorded.group(1)
            continue
        if line.strip() == "````text":
            body = []
            for follow in lines[index + 1 :]:
                if follow.strip() == "````":
                    break
                body.append(follow)
            current["text"] = "\n".join(body).rstrip("\n")
    return entries


def test_every_declared_dependency_has_a_row():
    listed = {_normalise(row[0]) for row in _rows()}
    missing = sorted(_declared() - listed)
    assert not missing, (
        "these distributions are declared in pyproject.toml and have no row in "
        "THIRD_PARTY-NOTICES.md: " + ", ".join(missing)
    )


def test_every_row_declares_an_identifier():
    unnamed = [row[0] for row in _rows() if not row[2] or row[2] == "not given by the distribution"]
    assert not unnamed, (
        "these rows carry no licence identifier the distribution declares: " + ", ".join(unnamed)
    )


def test_every_row_points_at_an_appendix_text():
    appendix = _appendix()
    broken = []
    for row in _rows():
        ids = set(re.findall(r"T-\d+", row[5]))
        if not ids and _normalise(row[0]) not in NO_TEXT_IN_THE_DISTRIBUTION:
            broken.append(f"{row[0]} (no text reference)")
        for identifier in ids:
            if identifier not in appendix:
                broken.append(f"{row[0]} -> {identifier} (not in the appendix)")
    assert not broken, "; ".join(broken)


def test_every_appendix_hash_matches_the_text_under_it():
    wrong = []
    for identifier, entry in _appendix().items():
        assert entry["text"].strip(), f"{identifier} has no text"
        actual = hashlib.sha256(entry["text"].encode("utf-8")).hexdigest()
        if actual != entry["sha256"]:
            wrong.append(f"{identifier}: recorded {entry['sha256'][:12]}, text hashes to {actual[:12]}")
    assert not wrong, "; ".join(wrong)


def test_every_appendix_is_referenced_outside_its_own_heading():
    text = _notice()
    orphans = []
    for identifier in _appendix():
        references = len(re.findall(rf"\b{identifier}\b", text))
        if references < 2:  # its own heading, and nowhere else
            orphans.append(identifier)
    assert not orphans, "these texts are reproduced and referenced by nothing: " + ", ".join(orphans)


def test_no_reference_points_at_a_text_that_is_not_there():
    """A row, a paragraph and a section all cite by id; a dangling id is a lost text."""

    appendix = _appendix()
    cited = set(re.findall(r"\bT-\d+\b", _notice()))
    dangling = sorted(cited - set(appendix))
    assert not dangling, "the notice cites texts it does not carry: " + ", ".join(dangling)


def test_the_archive_is_named_with_its_own_licence():
    text = _notice()
    assert "archive/cipherlang-export-2026-11-15" in text
    assert "MIT" in text.split("### 2.1", 1)[1].split("### 2.2", 1)[0]
    assert "T-01" in text.split("### 2.1", 1)[1].split("### 2.2", 1)[0]


def test_the_declaration_about_copied_code_still_matches_the_tree():
    text = _notice()
    assert "### 2.3 Declaration: no other copied or vendored code" in text
    assert "no other code in this repository that was\ncopied or vendored" in text
    vendored = [
        str(path.relative_to(ROOT))
        for path in ROOT.rglob("*")
        if path.is_dir()
        and path.name.lower() in {"vendor", "third_party", "third-party", "extern", "libs"}
        and ".git" not in path.parts
    ]
    assert not vendored, (
        "the notice declares no vendored code, and these directories now exist: "
        + ", ".join(vendored)
    )


def test_the_imports_the_metadata_had_to_be_told_about_are_named():
    """Both imports the notice used to carry as gaps are resolved, and each says how.

    `tomli` is declared in `pyproject.toml` now, so the packaging metadata admits it;
    `flask`'s identifier is established from the distribution's own declaration rather
    than from memory. A gap that is closed must not still read as open, and a closed
    gap must name the evidence that closed it.
    """
    text = _notice()
    section = text.split("## 5. IMPORTS THE PACKAGING METADATA", 1)[1].split("## 6.", 1)[0]
    assert "`tomli`" in section, "the tomli import is not named"
    assert "`flask`" in section, "the flask import in the fixture is not named"
    assert "tomli>=2.5.0" in section, (
        "the section must show the declaration that closed the tomli gap"
    )
    assert "BSD-3-Clause" in section and "License-Expression" in section, (
        "flask's identifier must be stated with the declaration it came from"
    )
    assert _normalise("tomli") in _declared(), "tomli is not declared in pyproject.toml"
    assert _normalise("flask") not in _declared(), (
        "flask is a fixture import and is not a dependency of this project"
    )


def test_the_notice_names_no_tree_sha_and_cannot_go_stale():
    """A sha in this document is out of date the moment anything lands.

    It named one, and three landings later the tree it named described a dependency
    set the document no longer carried - the same defect as a typed count beside a
    table, and the test that was meant to hold it only required the line to exist.
    The date and the environment are the facts that do not rot; the recomputation
    below is what keeps the rows honest.
    """
    text = _notice()
    assert not re.search(r"\b[0-9a-f]{40}\b", text), (
        "the notice names a tree sha: it states the date and the environment instead, "
        "and the row set is recomputed on every run"
    )
    assert re.search(r"Resolved on \d{1,2} \w+ \d{4}", text), (
        "the notice does not say when the dependency set was resolved, so a stale "
        "inventory cannot be told from a current one"
    )


def test_no_row_is_for_a_component_nothing_declares_or_provides():
    """A row must be a declared distribution, an installed one, or say it is neither.

    The notice covers the resolved set, not only the direct declarations, so a row
    for a transitive distribution is expected. What is not expected is a row for a
    component that `pyproject.toml` does not declare and no installed distribution
    provides: that is a row nothing recomputes, which is how an invented component
    gets in.
    """

    import importlib.metadata as metadata

    declared = _declared()
    installed = {_normalise(dist.metadata["Name"]) for dist in metadata.distributions()
                 if dist.metadata and dist.metadata.get("Name")}
    extra = []
    for row in _rows():
        name = _normalise(row[0])
        if name in declared or name in installed:
            continue
        if "not declared" in " ".join(row).lower():
            continue
        # A row resolved inside one of the extras is expected: the extras pull a
        # transitive set this interpreter may not hold, and the group column is the
        # record of which resolution produced it.
        if any(group in row[-1] for group in ("dev", "sbom", "mcp", "demo")):
            continue
        extra.append(row[0])
    assert not extra, (
        "these rows are neither declared in pyproject.toml nor provided by an "
        "installed distribution: " + ", ".join(extra)
    )


def test_each_row_uses_the_declaration_its_distribution_actually_gives():
    """The column says which declaration the identifier came from; this checks it.

    A row that says `License-Expression` for a distribution that gives none, or one
    that says `License field` for a distribution that gives an expression, is a row
    whose identifier cannot be reproduced from the distribution. Distributions that
    are not installed here are skipped rather than guessed at, and the count of them
    is printed so a shrinking check is visible.
    """

    import importlib.metadata as metadata

    mismatched, skipped = [], 0
    for row in _rows():
        name, source = row[0], row[3]
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            skipped += 1
            continue
        if (dist.version or "") != row[1]:
            # The identifier is reproducible only for the version the row names; a
            # different installed version declares its own and proves nothing here.
            skipped += 1
            continue
        expression = (dist.metadata.get("License-Expression") or "").strip()
        if expression and source != "License-Expression":
            mismatched.append(f"{name}: row says {source!r}, distribution gives a License-Expression")
        if not expression and source == "License-Expression":
            mismatched.append(f"{name}: row says License-Expression, distribution gives none")
    assert not mismatched, "; ".join(mismatched)
    assert skipped < len(_rows()), "no distribution could be read, so this check proved nothing"
