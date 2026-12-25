"""The PL/SQL grammar is pinned by version and by hash, and reached through one adapter.

The product does not own `tree-sitter-plsql`. It is 0.1.0, one release, first
published 2026-12-16, and the licence its wheel carries names a 2022 copyright
held by the author of the grammar it was forked from: ownership would mean
maintenance, releases and licence responsibility for a chain of title that is not
clean. So it is pinned, and this file holds the pin.

Four checks, each about a different way the pin can stop meaning anything:

1. `pyproject.toml` and `requirements-plsql.txt` name the same version, so the
   two declarations cannot drift apart;
2. the requirements file carries a hash per published artifact, and every hash is
   a sha256, so an install can be made to check the bytes;
3. the installed distribution's files still match the `RECORD` the wheel wrote, so
   the package the layer imports is the package that was installed;
4. one module imports it, so a change in the package or in the grammar's node
   names is a change in one file rather than a hunt through the layer.

What these checks do not establish: that the artifact pip resolved came from the
index. The hashes are only as good as the moment they were read, and a
`--require-hashes` install is what turns them into a check on the bytes.
"""

from __future__ import annotations

import base64
import hashlib
import importlib.metadata
import sys

import pytest
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = ROOT / "pyproject.toml"
REQUIREMENTS = ROOT / "requirements-plsql.txt"
ADAPTER = ROOT / "blackbox" / "plsql_grammar.py"

DISTRIBUTION = "tree-sitter-plsql"


def _pinned_in_pyproject() -> str:
    data = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    for line in data["project"]["dependencies"]:
        if line.strip().lower().startswith(DISTRIBUTION):
            return line.strip()
    raise AssertionError(f"{DISTRIBUTION} is not declared in pyproject.toml")


def _pinned_in_requirements() -> tuple[str, list[str]]:
    text = REQUIREMENTS.read_text(encoding="utf-8")
    match = re.search(rf"^{re.escape(DISTRIBUTION)}==([0-9][^\s\\]*)", text, re.MULTILINE)
    assert match, "the requirements file does not pin the grammar to a version"
    hashes = re.findall(r"--hash=sha256:([0-9a-f]+)", text)
    return match.group(1), hashes


def test_the_two_declarations_name_one_version():
    declared = _pinned_in_pyproject()
    version, _ = _pinned_in_requirements()
    assert declared == f"{DISTRIBUTION}=={version}", (
        f"pyproject.toml pins {declared} and requirements-plsql.txt pins {version}"
    )


def test_the_requirements_file_carries_a_hash_per_artifact():
    _, hashes = _pinned_in_requirements()
    assert len(hashes) >= 9, f"only {len(hashes)} artifact hashes are pinned"
    for digest in hashes:
        assert re.fullmatch(r"[0-9a-f]{64}", digest), f"not a sha256: {digest}"
    assert len(set(hashes)) == len(hashes), "the same hash is pinned twice"


def test_the_installed_package_is_the_one_the_wheel_installed():
    """The distribution on disk is the one the pin names, checked against its RECORD.

    This needs the distribution installed, and `pyproject.toml` requires Python 3.11
    or later: an older interpreter cannot install it, so there is nothing to check
    rather than something wrong. Named the same way `test_version_consistency` names
    it, and listed in `docs/SKIP_INVENTORY.md` with the same reason, so the skip is a
    fact about the interpreter rather than a hole in the pin.
    """
    version, _ = _pinned_in_requirements()
    try:
        distribution = importlib.metadata.distribution(DISTRIBUTION)
    except importlib.metadata.PackageNotFoundError:
        if sys.version_info < (3, 11):
            pytest.skip("the distribution is not installed and this interpreter is below 3.11")
        raise
    assert distribution.version == version, (
        f"the pin says {version} and the installed distribution is {distribution.version}"
    )

    record = distribution.read_text("RECORD")
    assert record, "the distribution carries no RECORD, so nothing can be checked"
    checked = 0
    for line in record.splitlines():
        parts = line.split(",")
        if len(parts) < 3 or not parts[1].startswith("sha256="):
            continue
        relative, recorded = parts[0], parts[1].split("=", 1)[1]
        if not relative.startswith("tree_sitter_plsql/"):
            continue
        path = Path(distribution.locate_file(relative))
        actual = base64.urlsafe_b64encode(
            hashlib.sha256(path.read_bytes()).digest()
        ).rstrip(b"=").decode("ascii")
        assert actual == recorded, f"{relative} does not match the RECORD the wheel wrote"
        checked += 1
    assert checked, "no file of the package was checked against its RECORD"


def test_one_module_imports_the_grammar_and_the_layer_does_not():
    """A rename in the package or in the grammar lands in the adapter only."""

    # Every tracked Python file, not only blackbox/: a boundary that is checked
    # inside one directory is only as good as what lives outside it, and a script
    # is as able to import the grammar as a module is. The archived export is
    # excluded because it is a record of another tree, not code this one runs.
    importers = []
    for path in sorted(ROOT.rglob("*.py")):
        relative = path.relative_to(ROOT).as_posix()
        if relative.startswith(("archive/", ".git/")):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if re.search(r"^\s*(?:import|from)\s+tree_sitter_plsql", text, re.MULTILINE):
            importers.append(relative)
    assert importers == ["blackbox/plsql_grammar.py"], (
        "these files import the grammar directly: " + ", ".join(importers)
    )
    layer = (ROOT / "blackbox" / "callgraph_plsql.py").read_text(encoding="utf-8")
    assert "tree_sitter" not in layer, "the call layer reaches the parser itself"
    assert "from blackbox import plsql_grammar as grammar" in layer
    assert ADAPTER.exists()
