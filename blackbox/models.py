from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

@dataclass
class Evidence:
    file: str
    line: int | None
    excerpt: str
    method: str

@dataclass
class FileRecord:
    path: str
    extension: str
    language: str
    category: str
    size_bytes: int
    legacy: bool
    binary: bool
    maturity: str
    sha256: str

@dataclass
class Dependency:
    source: str
    target: str
    dependency_type: str
    language: str
    confidence: float
    evidence: Evidence

@dataclass
class Symbol:
    file: str
    name: str
    symbol_type: str
    line: int
    language: str
    confidence: float

@dataclass
class BusinessRule:
    rule_type: str
    description: str
    language: str
    confidence: float
    status: str
    evidence: Evidence

@dataclass
class CompatibilityFinding:
    title: str
    technology: str
    severity: str
    confidence: float
    consequence: str
    recommendation: str
    evidence: Evidence
    # Collapsed signatures keep one finding per file; this says how many
    # occurrences that one row stands for.
    occurrences: int = 1

@dataclass
class Risk:
    title: str
    severity: str
    likelihood: str
    confidence: float
    consequence: str
    recommendation: str
    affected_components: list[str] = field(default_factory=list)
    evidence: list[dict[str, Any]] = field(default_factory=list)
    # A risk register separates how bad it is (impact) from how often it can
    # happen (likelihood), and groups entries by the kind of harm (category).
    impact: str = "medium"
    category: str = "compatibility"
    # What the system owner must do about it, kept apart from the evidence.
    owner_action: str = ""

def serialise(value: Any) -> Any:
    if hasattr(value, "__dataclass_fields__"):
        return {key: serialise(item) for key, item in asdict(value).items()}
    if isinstance(value, dict):
        return {key: serialise(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [serialise(item) for item in value]
    return value
