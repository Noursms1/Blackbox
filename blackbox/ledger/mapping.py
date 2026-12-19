from __future__ import annotations

import re
from typing import Any

from blackbox.ledger.reasons import ReasonCode
from blackbox.redact import _ASSIGNMENT_RE, find_secret_spans, redact_text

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

def redact_secret(text: str, language: str = "") -> str:
    """Redact secret values; never return the original value.

    Only the span of a value that was identified as a secret is replaced, so a
    comparison, a variable name and an operator pass through untouched.
    """

    return redact_text(text or "", language)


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


def iter_secret_findings(text: str, language: str = "") -> list[dict[str, Any]]:
    """Return redacted secret findings from file text.

    A finding needs a literal value: not a comparison, not an empty string, not
    an assignment between variables, and not a pointer at a secret store.
    """

    findings: list[dict[str, Any]] = []
    for span in find_secret_spans(text, language):
        raw_line = _line_at(text, span.start)
        findings.append(
            {
                "line": line_number(text, span.start),
                "excerpt": redact_secret(raw_line, language),
                "match": "[REDACTED]",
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
