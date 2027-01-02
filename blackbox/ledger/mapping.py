from __future__ import annotations

import re
from typing import Any

from blackbox.ledger.reasons import ReasonCode
from blackbox.redact import _ASSIGNMENT_RE, find_secret_spans, mark_for, redact_text

# Kept for callers that only want the key pattern; the value rules that decide
# whether a value is a secret live in blackbox.redact, next to the span.
SECRET_PATTERN = _ASSIGNMENT_RE

CLASSIC_ASP_LANGUAGES = {"Classic ASP", "Classic ASP Application"}
CONFIG_CATEGORIES = {"configuration"}

# Compatibility finding title -> ReasonCode
COMPATIBILITY_TITLE_MAP: dict[str, ReasonCode] = {
    "Classic ADO database access": ReasonCode.COM_ACTIVEX,
    "COM or ActiveX dependency": ReasonCode.COM_ACTIVEX,
    "Visual Basic 6 runtime dependency": ReasonCode.RT_EOL,
    "Borland Database Engine dependency": ReasonCode.DEP_OBSOLETE,
    "Explicit 32-bit assumption": ReasonCode.BIT_32,
    "Legacy character encoding": ReasonCode.ENC_LEGACY,
    "Older .NET Framework target": ReasonCode.RT_EOL,
    "Legacy OLEDB provider in a connection string": ReasonCode.COM_ACTIVEX,
    "App.Path / App.ExeName relative file IO": ReasonCode.ARCH_COUPLING,
    "Environment variable read (Environ$)": ReasonCode.ARCH_COUPLING,
    "Error suppression (On Error Resume Next)": ReasonCode.ARCH_COUPLING,
    "Win32 API declaration (Declare Function)": ReasonCode.API_REMOVED,
    "Classic ADO recordset usage": ReasonCode.COM_ACTIVEX,
    "ADO cursor and locking constants": ReasonCode.COM_ACTIVEX,
    "COM object instantiation (Set ... = New ...)": ReasonCode.COM_ACTIVEX,
    "VB6 form definition (.frm)": ReasonCode.ARCH_COUPLING,
    "VB6 project file (.vbp)": ReasonCode.ARCH_COUPLING,
}

def redact_secret(
    text: str, language: str = "", protect: tuple[str, ...] | set[str] = ()
) -> str:
    """Redact secret values; never return the original value.

    Only the span of a value that was identified as a secret is replaced, so a
    comparison, a variable name and an operator pass through untouched.
    """

    return redact_text(text or "", language, protect)


def map_compatibility_finding(finding: dict[str, Any]) -> ReasonCode | None:
    return COMPATIBILITY_TITLE_MAP.get(str(finding.get("title", "")))


def is_sec_inject_rule(rule: dict[str, Any]) -> bool:
    if str(rule.get("rule_type")) != "conditional-rule":
        return False
    language = str(rule.get("language", ""))
    if language not in CLASSIC_ASP_LANGUAGES:
        return False
    excerpt = str((rule.get("evidence") or {}).get("excerpt", ""))
    return "request." in excerpt.lower()


_REFERENCE_RE = re.compile(
    r"(?i)(?P<key>[\"']?[A-Za-z0-9_.$-]*(?:password|passwd|pwd|secret|api[_-]?key|"
    r"apikey|access[_-]?key|client[_-]?secret|auth[_-]?token|token)[\"']?)"
    r"\s*(?P<op>=|:)\s*"
    r"(?P<value>[A-Za-z_$][A-Za-z0-9_$]*(?:\.[A-Za-z_$][A-Za-z0-9_$]*)*)"
    r"\s*(?=[;,)}\]\n]|$)"
)


def _assigned_name(text: str, start: int) -> str:
    """The identifier a value is assigned to, e.g. `apiKey` in `const apiKey = ...`."""

    line_start = text.rfind("\n", 0, start) + 1
    prefix = text[line_start:start]
    equals = prefix.rfind("=")
    if equals == -1:
        return ""
    before = prefix[:equals].strip()
    match = re.search(r"([A-Za-z_$][A-Za-z0-9_$]*)\s*$", before)
    return match.group(1) if match else ""


_IDENTIFIER = re.compile(r"^[A-Za-z_$][A-Za-z0-9_$]*$")


PLACEHOLDER_MARKERS = (
    "not-a-real", "not_a_real", "notreal", "sample", "demo", "example",
    "placeholder", "changeme", "change-me", "dummy", "fake", "xxx", "test-only",
)


def looks_like_sample_configuration(value: str, name: str = "") -> bool:
    """A value that is visibly a placeholder, not a credential.

    The report must still show it, still redact it, and still say where it is,
    but it must not claim a live credential: `NOT-A-REAL-PASSWORD` is the fixture
    telling the reader it is not one.
    """
    haystack = f"{value} {name}".lower()
    return any(marker in haystack for marker in PLACEHOLDER_MARKERS)


def iter_secret_findings(text: str, language: str = "") -> list[dict[str, Any]]:
    """Return redacted secret findings from file text.

    A finding needs a literal value: not a comparison, not an empty string, not
    an assignment between variables, and not a pointer at a secret store.

    One value is one finding. A line that reads the variable holding the literal
    is a use site of that finding, not a second secret, and a literal repeated
    under the same key is the same value again: the value lives in one place and
    the report must not count it twice.
    """

    spans = find_secret_spans(text, language)
    if not spans:
        return []

    # Which variable holds which literal, so a later read of it is a use site.
    definitions: dict[str, Any] = {}
    for span in spans:
        name = _assigned_name(text, span.start)
        if name and span.inner != name:
            definitions.setdefault(name, span)

    literals: list[Any] = []
    references: list[tuple[Any, Any, str]] = []
    for span in spans:
        owner = next(
            (
                candidate
                for name, candidate in definitions.items()
                if span.inner == name and candidate is not span
            ),
            None,
        )
        if owner is not None:
            references.append((owner, span, span.inner))
            continue
        literals.append(span)

    protected = tuple(definitions)
    findings: list[dict[str, Any]] = []
    by_value: dict[str, dict[str, Any]] = {}
    for span in literals:
        value = span.inner
        line = line_number(text, span.start)
        if value in by_value:
            by_value[value]["uses"].append(
                {
                    "line": line,
                    "excerpt": redact_secret(
                        _line_at(text, span.start), language, protected
                    ),
                    "kind": "the same literal repeated",
                }
            )
            continue
        name = _assigned_name(text, span.start) or ""
        finding = {
            "line": line,
            "excerpt": redact_secret(_line_at(text, span.start), language, protected),
            "match": mark_for(span.inner),
            "uses": [],
            # A placeholder is reported, redacted and located like any other
            # value, but it is not a credential claim: the report says so.
            "sample_configuration": looks_like_sample_configuration(span.inner, name),
        }
        by_value[value] = finding
        findings.append(finding)

    for owner, reference, name in references:
        finding = by_value.get(owner.inner)
        if finding is None:
            continue
        line = line_number(text, reference.start)
        if line == finding["line"]:
            continue
        if any(use["line"] == line for use in finding["uses"]):
            continue
        finding["uses"].append(
            {
                "line": line,
                "excerpt": redact_secret(
                    _line_at(text, reference.start), language, protected
                ),
                "kind": f"reads the variable {name}",
            }
        )

    # A reference that names a secret variable is a use site, wherever it is.
    for match in _REFERENCE_RE.finditer(text):
        name = match.group("value").rsplit(".", 1)[-1]
        owner = definitions.get(name)
        if owner is None:
            continue
        finding = by_value.get(owner.inner)
        if finding is None:
            continue
        line = line_number(text, match.start())
        if line == finding["line"] or line == line_number(text, owner.start):
            continue
        if any(use["line"] == line for use in finding["uses"]):
            continue
        finding["uses"].append(
            {
                "line": line,
                "excerpt": redact_secret(
                    _line_at(text, match.start()), language, protected
                ),
                "kind": f"reads the variable {name}",
            }
        )

    return findings


def line_number(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _line_at(text: str, offset: int) -> str:
    start = text.rfind("\n", 0, offset) + 1
    end = text.find("\n", offset)
    if end == -1:
        end = len(text)
    return " ".join(text[start:end].strip().split())[:180]


def is_config_file(language: str, category: str) -> bool:
    return category in CONFIG_CATEGORIES or language in {
        "INI Configuration",
        ".NET/XML Configuration",
        "XML",
        "JSON",
        "YAML",
        "Configuration",
    }
