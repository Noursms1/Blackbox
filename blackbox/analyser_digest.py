"""The identity of a measurement: what read, with what, under what config.

A measurement's identity is not the engine's commit. The commit moves for a
change to the report, to the docs, or to a language the measurement never
touched, and none of those can change a number that was already measured. The
identity is the analyser that read the tree, the parser and dependency versions
that affect its result, and the measurement config in canonical form - per
measurement family and per language, because a Ruby number does not depend on
the PHP extractor.

What is inside a family's digest:

- the modules that read for that family. The dispatch module is outside it: it
  decides which reader runs, and it does not read. That boundary is a judgement
  and it is versioned with the algorithm, so it can only move on purpose;
- the versions of the dependencies that affect the result, read from the
  installed distribution and, for a past commit, from the pins in that commit's
  ``pyproject.toml``;
- the family's declared config, canonicalised.

What is outside it: the product version, the docs, the report, the export, and
every other family and language.

The cost, stated rather than hidden: the declared config is part of the identity,
so editing its wording invalidates every measurement of that family. It is
edited only when what is measured changes, and the edit is a deliberate act.

A digest is recorded with the algorithm's name and version (``SCHEME``), because
a digest whose algorithm is unknown cannot be compared with anything.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

SCHEME = "blackbox.analyser-digest-1"

CALL_GRAPH_CONFIG = {
    "resolution": (
        "one edge per call that resolves to a definition in the tree; a call that "
        "cannot be resolved statically is counted by its reason and is not an edge"
    ),
    "counting": "resolved edges, unresolved calls and call sites, per language",
}

COVERAGE_CONFIG = {
    "classification": "extension first, then content identification",
    "reading": "a file over the input budget is read up to the budget on a line boundary",
    "counted": "files analysed, discovery only, and not analysed, with the reason per extension",
}

# family -> language -> the modules that read, the dependencies that decide the
# result, and the config the measurement runs under.
FAMILIES: dict[str, dict[str, dict[str, Any]]] = {
    "call_graph": {
        "python": {
            "modules": ["blackbox/callgraph.py"],
            "dependencies": [],
            "config": CALL_GRAPH_CONFIG,
        },
        "ruby": {
            "modules": ["blackbox/callgraph.py", "blackbox/callgraph_ruby.py"],
            "dependencies": ["tree-sitter", "tree-sitter-ruby"],
            "config": CALL_GRAPH_CONFIG,
        },
        "go": {
            "modules": ["blackbox/callgraph.py", "blackbox/callgraph_go.py"],
            "dependencies": ["tree-sitter", "tree-sitter-go"],
            "config": CALL_GRAPH_CONFIG,
        },
        "java": {
            "modules": ["blackbox/callgraph.py", "blackbox/callgraph_java.py"],
            "dependencies": ["tree-sitter", "tree-sitter-java"],
            "config": CALL_GRAPH_CONFIG,
        },
        "php": {
            "modules": ["blackbox/callgraph.py", "blackbox/callgraph_php.py"],
            "dependencies": ["tree-sitter", "tree-sitter-php"],
            "config": CALL_GRAPH_CONFIG,
        },
    },
    "coverage": {
        "*": {
            "modules": [
                "blackbox/fileoutcome.py",
                "blackbox/reader.py",
                "blackbox/sniff.py",
                "blackbox/detector.py",
                "blackbox/adapters/registry.py",
                "blackbox/adapters/base.py",
            ],
            "dependencies": [],
            "config": COVERAGE_CONFIG,
        },
    },
}


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _package_root() -> Path:
    return Path(__file__).resolve().parent.parent


def families_for(names: Iterable[str]) -> dict[str, list[str]]:
    """The family and language pairs a record's numbers come from.

    A family named without a language covers every language it declares, because
    an aggregate number depends on every analyser that contributed to it.
    """

    pairs: dict[str, list[str]] = {}
    for name in names:
        if name not in FAMILIES:
            raise KeyError(f"{name!r} is not a measurement family: {sorted(FAMILIES)}")
        pairs[name] = sorted(FAMILIES[name])
    return pairs


def _dependencies_from_metadata(names: Iterable[str]) -> dict[str, str]:
    from importlib.metadata import PackageNotFoundError, version

    resolved: dict[str, str] = {}
    for name in names:
        try:
            resolved[name] = version(name)
        except PackageNotFoundError:
            resolved[name] = "not installed"
    return resolved


_PIN = re.compile(r'"([A-Za-z0-9_.\-]+)\s*==\s*([^"]+)"')


def dependencies_from_pyproject(text: str, names: Iterable[str]) -> dict[str, str]:
    """The pinned versions a tree declares, for a commit whose packages are not installed.

    Read with a pattern rather than a parser so the module keeps working on the
    interpreter the repository declares without adding a dependency for it.
    """

    pins = {name: version for name, version in _PIN.findall(text)}
    return {name: pins.get(name, "not pinned") for name in names}


def digest(
    family: str,
    language: str,
    *,
    sources: Mapping[str, str | None],
    dependencies: Mapping[str, str],
    config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """One measurement's identity, as a record that carries its own algorithm."""

    if family not in FAMILIES:
        raise KeyError(f"{family!r} is not a measurement family: {sorted(FAMILIES)}")
    if language not in FAMILIES[family]:
        raise KeyError(f"{language!r} is not a language of {family!r}: {sorted(FAMILIES[family])}")
    spec = FAMILIES[family][language]
    body = {
        "scheme": SCHEME,
        "family": family,
        "language": language,
        "sources": {path: (_sha256(text) if text is not None else "absent") for path, text in sorted(sources.items())},
        "dependencies": dict(sorted(dependencies.items())),
        "config": dict(config if config is not None else spec["config"]),
    }
    return {
        "scheme": SCHEME,
        "family": family,
        "language": language,
        "digest": "AD-" + hashlib.sha256(_canonical(body).encode("utf-8")).hexdigest()[:16],
        "sources": body["sources"],
        "dependencies": body["dependencies"],
        "config": body["config"],
    }


def from_tree(
    family: str,
    language: str,
    *,
    read: Callable[[str], str | None],
    dependencies: Mapping[str, str],
    config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """A digest built by reading the analyser's own sources through `read`."""

    spec = FAMILIES[family][language]
    sources = {path: read(path) for path in spec["modules"]}
    return digest(
        family,
        language,
        sources=sources,
        dependencies=dependencies,
        config=config,
    )


def current(family: str, language: str, *, root: Path | None = None) -> dict[str, Any]:
    """The digest of the engine that is printing, from the tree it is running from."""

    base = Path(root) if root is not None else _package_root()
    spec = FAMILIES[family][language]

    def read(path: str) -> str | None:
        target = base / path
        if not target.is_file():
            return None
        return target.read_text(encoding="utf-8", errors="replace")

    return from_tree(
        family,
        language,
        read=read,
        dependencies=_dependencies_from_metadata(spec["dependencies"]),
    )


def at_commit(family: str, language: str, commit: str, *, root: Path | None = None) -> dict[str, Any] | None:
    """The digest of an engine commit, derived from that commit's own tree.

    This is how a record measured before the digest existed is judged: the
    analyser sources and the dependency pins are read from the commit the record
    names, and the derivation is this function, not a number typed into the
    record. A commit this clone does not hold returns None, and the record it
    belongs to stays stale rather than being stamped by wording.
    """

    from blackbox.repo.gitrunner import GitError, run_git
    from blackbox.provenance import _home

    base = Path(root) if root is not None else _package_root()
    spec = FAMILIES[family][language]

    def show(path: str) -> str | None:
        try:
            result = run_git(["-C", str(base), "show", f"{commit}:{path}"], home=_home(), timeout=60)
        except Exception:  # noqa: BLE001 - a commit or path this clone does not hold
            return None
        return result.stdout

    sources = {path: show(path) for path in spec["modules"]}
    if all(text is None for text in sources.values()):
        return None
    pyproject = show("pyproject.toml") or ""
    return from_tree(
        family,
        language,
        read=lambda path: sources.get(path),
        dependencies=dependencies_from_pyproject(pyproject, spec["dependencies"]),
    )


def current_set(pairs: Mapping[str, Iterable[str]]) -> dict[str, dict[str, Any]]:
    return {
        f"{family}:{language}": current(family, language)
        for family, languages in pairs.items()
        for language in languages
    }


def at_commit_set(
    pairs: Mapping[str, Iterable[str]], commit: str
) -> dict[str, dict[str, Any]] | None:
    resolved: dict[str, dict[str, Any]] = {}
    for family, languages in pairs.items():
        for language in languages:
            found = at_commit(family, language, commit)
            if found is None:
                return None
            resolved[f"{family}:{language}"] = found
    return resolved


def compare(
    recorded: Mapping[str, Mapping[str, Any]], running: Mapping[str, Mapping[str, Any]]
) -> list[str]:
    """The family:language keys whose digest differs, in a stable order."""

    moved = []
    for key in sorted(set(recorded) | set(running)):
        left = (recorded.get(key) or {}).get("digest")
        right = (running.get(key) or {}).get("digest")
        if left != right:
            moved.append(key)
    return moved


def summarise(digests: Mapping[str, Mapping[str, Any]]) -> dict[str, dict[str, str]]:
    """What an entry carries: `family:language -> {scheme, digest}`.

    The algorithm travels with the digest, because a digest whose algorithm is
    unknown cannot be compared with anything.
    """

    return {
        key: {"scheme": str(value.get("scheme") or ""), "digest": str(value.get("digest") or "")}
        for key, value in sorted(digests.items())
    }
