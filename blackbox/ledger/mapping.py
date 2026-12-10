from __future__ import annotations

import re
from typing import Any

from blackbox.ledger.reasons import ReasonCode

# Compatibility finding title -> ReasonCode
COMPATIBILITY_TITLE_MAP: dict[str, ReasonCode] = {
    "Classic ADO database access": ReasonCode.COM_ACTIVEX,
    "COM or ActiveX dependency": ReasonCode.COM_ACTIVEX,
    "Visual Basic 6 runtime dependency": ReasonCode.RT_EOL,
    "Borland Database Engine dependency": ReasonCode.DEP_OBSOLETE,
    "Explicit 32-bit assumption": ReasonCode.BIT_32,
    "Legacy character encoding": ReasonCode.ENC_LEGACY,
    "Older .NET Framework target": ReasonCode.RT_EOL,
}

SECRET_PATTERN = re.compile(
    r"(?i)(password|pwd|secret|api[_-]?key|token)\s*=\s*(\S+)"
)
SECRET_REDACT = re.compile(
    r"(?i)((?:password|pwd|secret|api[_-]?key|token)\s*=\s*)(\S+)"
)

CLASSIC_ASP_LANGUAGES = {"Classic ASP", "Classic ASP Application"}
CONFIG_CATEGORIES = {"configuration"}


def redact_secret(text: str) -> str:
    """Redact secret-like values; never return the original value."""
    return SECRET_REDACT.sub(r"\1[REDACTED]", text or "")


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


def iter_secret_findings(text: str) -> list[dict[str, Any]]:
    """Return redacted secret findings from file text."""
    findings: list[dict[str, Any]] = []
    for match in SECRET_PATTERN.finditer(text):
        raw_line = _line_at(text, match.start())
        findings.append(
            {
                "line": line_number(text, match.start()),
                "excerpt": redact_secret(raw_line),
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
