"""What a case is, and what makes one readable.

A case is a directory holding `claims.json` and `evidence.json`. It is a third
input kind beside a working tree and a directory of source, and it is never parsed
for code. This reader finds the files, checks the shape, and refuses by name when
the shape is wrong. It takes no measurement and makes no judgement.

Two refusals matter most. `malformed_case`: the directory is not a readable case,
so the command exits 2 and does not fall back to source analysis - what cannot do
the work says so, it does not do something else. `ambiguous_input`: the directory
holds a case and source files, and guessing which one was meant is how the original
defect happened.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

CLAIMS = "claims.json"
EVIDENCE = "evidence.json"

CASE_ONLY_SUFFIXES = {".json", ".md", ".txt"}
HIDDEN_PREFIX = "."

EVIDENCE_CLASSES = ("measured", "synthetic")


class CaseRefused(Exception):
    """A case that cannot be read, named rather than guessed at."""

    def __init__(self, refusal: str, reason: str):
        super().__init__(reason)
        self.refusal = refusal
        self.reason = reason


@dataclass(frozen=True)
class CaseDocument:
    path: Path
    case_id: str
    evidence_class: str
    assessed_at: str
    subject: dict[str, Any]
    claims: list[dict[str, Any]]
    evidence: list[dict[str, Any]]
    files: list[dict[str, str]]


def looks_like_case(path: Path) -> bool:
    """Whether a directory holds a case, judged by the one file that names it."""

    return path.is_dir() and (path / CLAIMS).is_file()


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CaseRefused("malformed_case", f"{path.name} could not be read: {error}") from None


def _source_files(path: Path) -> list[str]:
    return sorted(
        child.name
        for child in path.iterdir()
        if child.is_file()
        and not child.name.startswith(HIDDEN_PREFIX)
        and child.name not in (CLAIMS, EVIDENCE)
        and child.suffix.lower() not in CASE_ONLY_SUFFIXES
    )


def load_case(path: Path) -> CaseDocument:
    """Read a case directory, or refuse it by name."""

    from blackbox.input_manifest import case_inputs

    path = Path(path)
    if not path.is_dir():
        raise CaseRefused("malformed_case", f"{path} is not a directory")
    if not (path / CLAIMS).is_file():
        raise CaseRefused(
            "malformed_case",
            f"{path} holds no {CLAIMS}, so it is not a case and will not be read as source",
        )
    source = _source_files(path)
    if source:
        raise CaseRefused(
            "ambiguous_input",
            f"{path} holds {CLAIMS} and source files ({', '.join(source[:3])}); "
            "a directory is a case or a source tree, not both",
        )

    claims_doc = _read_json(path / CLAIMS)
    evidence_path = path / EVIDENCE
    evidence_doc = _read_json(evidence_path) if evidence_path.is_file() else {"evidence": []}

    if not isinstance(claims_doc, dict) or not isinstance(claims_doc.get("claims"), list):
        raise CaseRefused("malformed_case", f"{CLAIMS} must hold an object with a claims list")
    if not isinstance(evidence_doc, dict) or not isinstance(evidence_doc.get("evidence"), list):
        raise CaseRefused("malformed_case", f"{EVIDENCE} must hold an object with an evidence list")

    claims = claims_doc["claims"]
    for position, claim in enumerate(claims):
        if not isinstance(claim, dict) or not claim.get("id"):
            raise CaseRefused("malformed_case", f"claim {position} has no id")
    evidence = evidence_doc["evidence"]
    ids = [str(item.get("id")) for item in evidence if isinstance(item, dict)]
    for position, item in enumerate(evidence):
        if not isinstance(item, dict) or not item.get("id"):
            raise CaseRefused("malformed_case", f"evidence item {position} has no id")
    repeats = sorted({value for value in ids if ids.count(value) > 1})
    if repeats:
        raise CaseRefused("malformed_case", f"evidence ids repeat: {', '.join(repeats)}")

    assessed_at = str(claims_doc.get("assessed_at") or "")
    if not assessed_at:
        raise CaseRefused("malformed_case", f"{CLAIMS} carries no assessed_at")
    evidence_class = str(claims_doc.get("evidence_class") or "measured")
    if evidence_class not in EVIDENCE_CLASSES:
        raise CaseRefused(
            "malformed_case",
            f"evidence_class must be one of {', '.join(EVIDENCE_CLASSES)}, not {evidence_class!r}",
        )

    return CaseDocument(
        path=path,
        case_id=str(claims_doc.get("case_id") or path.name),
        evidence_class=evidence_class,
        assessed_at=assessed_at,
        subject=dict(claims_doc.get("subject") or {}),
        claims=list(claims),
        evidence=list(evidence),
        files=case_inputs(path),
    )
