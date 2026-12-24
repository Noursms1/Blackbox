"""The analyser, described well enough that two runs can be told apart.

A delta may attribute a difference in findings to the code only when the thing
that produced the findings is the same on both sides. Without that, a new rule
reads as a new defect and a removed rule reads as a fix.

What is in the description, and why each part can change what is found:

- the product version and the identity scheme, because both decide how findings
  are keyed;
- every adapter's id and maturity: a new adapter, or a maturity that moves a
  language from discovery-only to analysed, adds findings with no code change;
- a digest of the rule and adapter sources, because a changed pattern changes
  what fires even when no id and no version moved;
- the input budget, because it decides how much of a large file was read.

The cost, stated rather than hidden: a comment edited in a rule module changes
the digest, and a delta across that edit reports ``analysis_changed`` even
though the findings would be identical. That is the conservative direction. The
other direction - claiming the analyser is unchanged when a pattern moved -
would let a delta attribute its own change to the user's code, which is the one
thing this feature exists to prevent.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Sequence

from blackbox.identity import SHAPE_SCHEME
from blackbox.reader import MAX_TEXT_FILE_SIZE

ANALYSER_SCHEME = "blackbox-analyser-1"

# The sources that decide what a file yields. Everything a rule or an adapter
# reads is under one of these, and nothing else is.
SOURCE_DIRS: tuple[str, ...] = ("blackbox/rules", "blackbox/adapters", "data/languages")
SOURCE_SUFFIXES: tuple[str, ...] = (".py", ".json")


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()[:16]


def _package_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _source_files(root: Path, dirs: Sequence[str] = SOURCE_DIRS) -> list[tuple[str, str]]:
    """Every source that decides a finding, as (relative path, sha256).

    A directory that is absent is recorded as absent rather than skipped: a
    wheel without ``data/languages`` is a different analyser from a checkout
    with it, and the digest should say so.
    """

    rows: list[tuple[str, str]] = []
    for relative in dirs:
        base = root / relative
        if not base.is_dir():
            rows.append((relative + "/", "absent"))
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file() or path.suffix not in SOURCE_SUFFIXES:
                continue
            if "__pycache__" in path.parts:
                continue
            rows.append(
                (path.relative_to(root).as_posix(), hashlib.sha256(path.read_bytes()).hexdigest())
            )
    rows.sort()
    return rows


@dataclass(frozen=True)
class AnalyserIdentity:
    """What produced a set of findings, as one comparable value."""

    product: str
    identity_scheme: str
    adapters: tuple[tuple[str, str], ...]
    rule_files: int
    rule_sources: str
    input_budget: int
    digest: str

    def body(self) -> dict[str, Any]:
        return {
            "scheme": ANALYSER_SCHEME,
            "product": self.product,
            "identity_scheme": self.identity_scheme,
            "adapters": [list(pair) for pair in self.adapters],
            "rule_files": self.rule_files,
            "rule_sources": self.rule_sources,
            "input_budget": self.input_budget,
        }

    def as_dict(self) -> dict[str, Any]:
        body = self.body()
        body["digest"] = self.digest
        return body

    @classmethod
    def from_dict(cls, row: dict[str, Any]) -> "AnalyserIdentity":
        return cls(
            product=str(row.get("product") or ""),
            identity_scheme=str(row.get("identity_scheme") or ""),
            adapters=tuple((str(pair[0]), str(pair[1])) for pair in row.get("adapters") or ()),
            rule_files=int(row.get("rule_files") or 0),
            rule_sources=str(row.get("rule_sources") or ""),
            input_budget=int(row.get("input_budget") or 0),
            digest=str(row.get("digest") or ""),
        )


def describe(*, registry: Any | None = None, root: Path | str | None = None) -> AnalyserIdentity:
    """Describe the analyser this process would run.

    ``registry`` and ``root`` exist so a test can describe an analyser it built,
    rather than the one installed: the digest has to be checkable without
    editing a rule file.
    """

    if registry is None:
        from blackbox.adapters.registry import default_registry

        registry = default_registry()

    adapters = tuple(sorted((str(getattr(a, "id", "")), str(getattr(a, "maturity", ""))) for a in registry.adapters))
    sources = _source_files(Path(root) if root is not None else _package_root())
    rule_sources = _digest(sources)
    rule_files = sum(1 for _, value in sources if value != "absent")
    from blackbox import __version__

    body = {
        "scheme": ANALYSER_SCHEME,
        "product": __version__,
        "identity_scheme": SHAPE_SCHEME,
        "adapters": [list(pair) for pair in adapters],
        "rule_files": rule_files,
        "rule_sources": rule_sources,
        "input_budget": MAX_TEXT_FILE_SIZE,
    }
    return AnalyserIdentity(
        product=body["product"],
        identity_scheme=SHAPE_SCHEME,
        adapters=adapters,
        rule_files=rule_files,
        rule_sources=rule_sources,
        input_budget=MAX_TEXT_FILE_SIZE,
        digest=_digest(body),
    )
