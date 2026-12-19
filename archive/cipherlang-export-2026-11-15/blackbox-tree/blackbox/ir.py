"""BLACKBOX Intermediate Representation (IR) — frozen contract, Phase 3 (C4).

A single source of truth for every extracted fact. Adapters emit IR;
consumers (graph, score, report) depend only on IR.

Axes (MUST stay separate — mixing them over-claims):
- extraction_method: HOW a fact was produced (TREE_SITTER / REGEX / COMPILER_AST / LSP).
- provenance_tier:   trust CATEGORY (TIER_A tree-derived / TIER_B regex-derived /
                     TIER_C heuristic-derived, e.g. range inference). Both are
                     **unmeasured provenance labels** — NOT accuracy/precision/recall.
                     No Ground Truth corpus exists (see docs/architecture/provenance-policy.md).
- confidence:        legacy field kept for schema compatibility. It is a TARGET
                     bound (e.g. advisory 0.95 for TIER_A), **never** a measured
                     probability. `None` means "no numeric claim". New code MUST
                     NOT treat it as an observed error rate. Full policy in
                     docs/architecture/provenance-policy.md.
- parser_status:     OK / FALLBACK / STRICT_BLOCKED / PARSE_ERROR / UNPARSED.
                     A failed file is still present in reports with its status;
                     it is never silently dropped (C6).

Old dataclasses (adapters.Symbol / FileFacts) are SERIALIZERS to IR during the
migration window (see to_ir_* helpers). IR_VERSION is bumped on breaking changes.
"""
from __future__ import annotations

import enum
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional

IR_VERSION = "1.0.0-phase3"


class ExtractionMethod(enum.Enum):
    """How (not how much to trust) a fact was extracted. Exactly four values."""
    TREE_SITTER = "TREE_SITTER"
    REGEX = "REGEX"
    COMPILER_AST = "COMPILER_AST"
    LSP = "LSP"

    @classmethod
    def _missing_(cls, value):  # tolerate legacy strings
        if isinstance(value, str):
            v = value.strip().upper()
            if v == "AST":
                return cls.TREE_SITTER
            if v in ("HEURISTIC", "HEUR", "REGEX_HEURISTIC"):
                return cls.REGEX
        return None


class ProvenanceTier(enum.Enum):
    """Trust category. Unmeasured label — NOT a calibrated probability."""
    TIER_A = "TIER_A"  # tree-derived (tree-sitter CST)
    TIER_B = "TIER_B"  # regex-derived (pattern hit)
    TIER_C = "TIER_C"  # heuristic-derived (inferred scope / first-hit / default)


class ParserStatus(enum.Enum):
    OK = "OK"
    FALLBACK = "FALLBACK"            # intended engine failed, labelled fallback used
    STRICT_BLOCKED = "STRICT_BLOCKED"  # strict mode blocked fallback; file retained unparsed
    PARSE_ERROR = "PARSE_ERROR"      # parse raised; file retained with error, no facts
    UNPARSED = "UNPARSED"            # no engine available / empty / unknown language


# TIER <-> METHOD default map (explicit: a fact's tier is set, never defaulted silently)
METHOD_TO_TIER = {
    ExtractionMethod.TREE_SITTER: ProvenanceTier.TIER_A,
    ExtractionMethod.COMPILER_AST: ProvenanceTier.TIER_A,
    ExtractionMethod.LSP: ProvenanceTier.TIER_A,
    ExtractionMethod.REGEX: ProvenanceTier.TIER_B,
}
# TIER_C is used when a Regex result's scope/line range was inferred (range heuristic)
# rather than directly matched — adapters set it per-fact, never globally.


@dataclass(frozen=True)
class SourceSpan:
    file: str
    start_line: int
    end_line: int
    start_col: int = 1
    end_col: int = 1


@dataclass
class Symbol:
    """One IR symbol. Required fields are validated by validate_symbol()."""
    stable_id: str
    name: str
    kind: str
    source_file: str
    start_line: int
    end_line: int
    extraction_method: ExtractionMethod
    provenance_tier: ProvenanceTier
    confidence: Optional[float] = None      # target bound or None; NEVER a measurement
    parser_status: ParserStatus = ParserStatus.OK
    # optional (do NOT invent values):
    qualified_name: Optional[str] = None
    end_col: int = 1
    start_col: int = 1
    complexity: Optional[int] = None
    calls: List[str] = field(default_factory=list)
    parser_errors: List[Dict] = field(default_factory=list)
    adapter_id: Optional[str] = None
    # --- A-minimal evidence (Phase 4.3; all optional; None = not computed, never faked)
    source_id: Optional[str] = None
    content_hash: Optional[str] = None
    source_path: Optional[str] = None
    start_byte: Optional[int] = None
    end_byte: Optional[int] = None
    evidence_type: Optional[str] = None
    parser_name: Optional[str] = None
    parser_version: Optional[str] = None

    def span(self):
        return SourceSpan(self.source_file, self.start_line, self.end_line,
                          self.start_col, self.end_col)


@dataclass
class Dependency:
    """One dependency edge. Required fields validated by validate_dependency()."""
    stable_id: str
    name: str                       # human-readable edge label, e.g. "a.py -> b.py"
    kind: str                       # file | symbol | module | import | external
    source_file: str                # origin file
    target_file: Optional[str] = None
    start_line: int = 1
    end_line: int = 1
    extraction_method: ExtractionMethod = ExtractionMethod.REGEX
    provenance_tier: ProvenanceTier = ProvenanceTier.TIER_B
    confidence: Optional[float] = None      # target bound or None; same rule as Symbol
    parser_status: ParserStatus = ParserStatus.OK
    from_symbol: Optional[str] = None
    to_symbol: Optional[str] = None
    parser_errors: List[Dict] = field(default_factory=list)
    adapter_id: Optional[str] = None
    # --- A-minimal evidence (Phase 4.3; all optional)
    source_id: Optional[str] = None
    content_hash: Optional[str] = None
    source_path: Optional[str] = None
    start_byte: Optional[int] = None
    end_byte: Optional[int] = None
    evidence_type: Optional[str] = None
    parser_name: Optional[str] = None
    parser_version: Optional[str] = None


# ------------------------------------------------------------------ validation
_REQUIRED_SYMBOL_FIELDS = ("stable_id", "name", "kind", "source_file",
                           "start_line", "end_line", "extraction_method",
                           "provenance_tier", "parser_status")
_REQUIRED_DEPENDENCY_FIELDS = ("stable_id", "name", "kind", "source_file",
                               "extraction_method", "provenance_tier", "parser_status")


def _check_enum(obj, field_name, enum_cls):
    v = getattr(obj, field_name, None)
    if v is None:
        raise ValueError(f"{field_name} is required (got None)")
    if not isinstance(v, enum_cls):
        try:
            object.__setattr__(v, "_x", None)  # probe
        except Exception:
            pass
        raise ValueError(f"{field_name} must be {enum_cls.__name__}, got {type(v).__name__}: {v!r}")


def validate_symbol(s: Symbol) -> None:
    """Raise ValueError on any schema violation. Returns None when valid."""
    for f in _REQUIRED_SYMBOL_FIELDS:
        if not hasattr(s, f) or getattr(s, f) is None:
            raise ValueError(f"Symbol.{f} is required")
    if not isinstance(s.stable_id, str) or not s.stable_id:
        raise ValueError("Symbol.stable_id must be non-empty str")
    if not isinstance(s.name, str) or not s.name:
        raise ValueError("Symbol.name must be non-empty str")
    if int(s.start_line) < 1 or int(s.end_line) < int(s.start_line):
        raise ValueError("Symbol line range invalid (start>=1, end>=start)")
    _check_enum(s, "extraction_method", ExtractionMethod)
    _check_enum(s, "provenance_tier", ProvenanceTier)
    _check_enum(s, "parser_status", ParserStatus)
    if s.confidence is not None and not (0.0 <= float(s.confidence) <= 1.0):
        raise ValueError("Symbol.confidence, when set, must be a target bound in [0,1] (unmeasured)")


def validate_dependency(d: Dependency) -> None:
    for f in _REQUIRED_DEPENDENCY_FIELDS:
        if not hasattr(d, f) or getattr(d, f) is None:
            raise ValueError(f"Dependency.{f} is required")
    if not isinstance(d.stable_id, str) or not d.stable_id:
        raise ValueError("Dependency.stable_id must be non-empty str")
    if not isinstance(d.name, str) or not d.name:
        raise ValueError("Dependency.name must be non-empty str")
    if d.kind not in ("file", "symbol", "module", "import", "external"):
        raise ValueError(f"Dependency.kind invalid: {d.kind!r}")
    _check_enum(d, "extraction_method", ExtractionMethod)
    _check_enum(d, "provenance_tier", ProvenanceTier)
    _check_enum(d, "parser_status", ParserStatus)
    if d.confidence is not None and not (0.0 <= float(d.confidence) <= 1.0):
        raise ValueError("Dependency.confidence, when set, must be a target bound in [0,1] (unmeasured)")


def validate_ir(symbols, dependencies) -> None:
    for s in symbols:
        validate_symbol(s)
    for d in dependencies:
        validate_dependency(d)


# --------------------------------------------------- byte-offset helpers (Phase 4.3)
def line_byte_starts(text: str):
    """UTF-8 byte offset of each line start (0-based list, index line-1).

    CRLF-safe: lines are split on '\\n'; a trailing '\\r' belongs to the previous
    line's bytes. Offsets count UTF-8 bytes, not characters.
    """
    starts = [0]
    data = text.encode("utf-8")
    for i, b in enumerate(data):
        if b == 0x0A:  # \n
            starts.append(i + 1)
    return starts


def byte_offset_for_line(text: str, line: int, col: int = 1) -> int:
    """Byte offset of (line, col) in `text` (1-based line, 1-based col)."""
    if line < 1:
        line = 1
    lines = text.splitlines(keepends=True)
    if line > len(lines):
        return len(text.encode("utf-8"))
    off = sum(len((l).encode("utf-8")) for l in lines[: line - 1])
    return off + len(lines[line - 1][: col - 1].encode("utf-8"))


def make_evidence(source_path, source_file, content_hash, name,
                  start_byte, end_byte, evidence_type, adapter_id):
    """Build the 10-field evidence dict (never faked — caller supplies real values)."""
    return {
        "source_id": f"{source_path}::{name}::{start_byte}::{end_byte}::{content_hash}",
        "content_hash": content_hash,
        "source_path": source_path,
        "start_byte": start_byte,
        "end_byte": end_byte,
        "evidence_type": evidence_type,
        "parser_name": _split_adapter(adapter_id)[0],
        "parser_version": _split_adapter(adapter_id)[1],
    }


def _split_adapter(adapter_id):
    """'ts-python@0.25.0/TSTree@0.26.0' -> ('tree-sitter-python', '0.25.0/TSTree@0.26.0')."""
    if not adapter_id:
        return ("unknown", "unknown")
    if adapter_id.startswith("ts-") and "@" in adapter_id:
        lang, rest = adapter_id[3:].split("@", 1)
        return (f"tree-sitter-{lang}", rest)
    if adapter_id.startswith("regex-"):
        return ("regex", adapter_id.split("@")[-1])
    return (adapter_id, "unknown")


# --------------------------------------------------------- legacy serializers
def _legacy_method_to_ir(source: str) -> ExtractionMethod:
    return (ExtractionMethod.TREE_SITTER if source == "ast"
            else ExtractionMethod.REGEX)


def _legacy_tier_to_ir(source: str) -> ProvenanceTier:
    return (ProvenanceTier.TIER_A if source == "ast"
            else ProvenanceTier.TIER_B)


def to_ir_symbol(old, source_file: str, index: int = 0) -> Symbol:
    """Serialize an old adapters.Symbol to IR (migration helper)."""
    method = _legacy_method_to_ir(old.source)
    s = Symbol(
        stable_id=f"{source_file}::{old.name}::{old.line}#{index}",
        name=old.name,
        kind=old.kind,
        source_file=source_file,
        start_line=int(old.line),
        end_line=int(old.end_line),
        extraction_method=method,
        provenance_tier=_legacy_tier_to_ir(old.source),
        # confidence preserved as TARGET BOUND (unmeasured), never promoted to a score:
        confidence=float(old.confidence) if old.confidence is not None else None,
        parser_status=ParserStatus.OK,
        complexity=old.complexity,
        calls=list(old.calls or []),
    )
    validate_symbol(s)
    return s


def to_ir_dict(s: Symbol, d: Optional[Dependency] = None) -> Dict:
    out = asdict(s)
    out["extraction_method"] = s.extraction_method.value
    out["provenance_tier"] = s.provenance_tier.value
    out["parser_status"] = s.parser_status.value
    out["ir_version"] = IR_VERSION
    if d is not None:
        validate_dependency(d)
        out["dependency"] = asdict(d)
        out["dependency"]["extraction_method"] = d.extraction_method.value
        out["dependency"]["provenance_tier"] = d.provenance_tier.value
        out["dependency"]["parser_status"] = d.parser_status.value
    return out
