from __future__ import annotations

import re
from typing import Any

from blackbox.ledger.reasons import ReasonCode
from blackbox.redact import redact_text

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

SECRET_PATTERN = re.compile(
    r"(?i)(password|pwd|secret|api[_-]?key|token)\s*=\s*(\S+)"
)
SECRET_REDACT = re.compile(
    r"(?i)((?:password|pwd|secret|api[_-]?key|token)\s*=\s*)(\S+)"
)

# Safe-indirection allowlist (full-value match only, after trim).
# Quoted wrappers are accepted only when the inner value is a pure indirection.
_SAFE_INDIRECTION_VALUE = re.compile(
    r"(?:"
    r"\$\{[A-Za-z_][A-Za-z0-9_]*\}"                       # ${VAR}
    r"|\$[A-Za-z_][A-Za-z0-9_]*"                           # $VAR
    r"|\{\{\s*secrets\.[A-Za-z0-9_.]+\s*\}\}"           # {{ secrets.NAME }}
    r"|os\.environ\[[\"\'][A-Za-z_][A-Za-z0-9_]*[\"\']\]"    # os.environ["VAR"]
    r"|os\.environ\.get\([\"\'][A-Za-z_][A-Za-z0-9_]*[\"\']\)" # os.environ.get("VAR")
    r"|env\([\"\'][A-Za-z_][A-Za-z0-9_]*[\"\']\)"          # env("VAR")
    r"|secret://[A-Za-z0-9._/-]+"                          # secret://path
    r")"
)

CLASSIC_ASP_LANGUAGES = {"Classic ASP", "Classic ASP Application"}
CONFIG_CATEGORIES = {"configuration"}


def _is_safe_indirection_value(value: str) -> bool:
    """True only for full-value safe indirection (no partial/concat)."""
    v = (value or "").strip()
    # Accept quoted wrappers only when inner value is pure indirection.
    if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
        v = v[1:-1].strip()
    return bool(_SAFE_INDIRECTION_VALUE.fullmatch(v))


def redact_secret(text: str) -> str:
    """Redact secret-like values; never return the original value."""
    return redact_text(SECRET_REDACT.sub(r"\1[REDACTED]", text or ""))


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


def _extract_value_for_match(text: str, match: re.Match[str]) -> str:
    """Extract value after '=' for whitelist check (handles spaces like {{ secrets.X }})."""
    g2 = match.group(2)
    g2_stripped = g2.lstrip("'\"")
    # Fast path: no spaces and not a split '{{ ... }}' token.
    if " " not in g2 and "\t" not in g2 and not (g2_stripped.startswith("{{") and "}}" not in g2_stripped):
        return g2
    # Slow path: value may be "{{ secrets.X }}" (spaces inside braces).
    # Look for closing "}}" if g2 starts with "{{" (or quoted "{{").
    if g2_stripped.startswith("{{"):
        line_start = text.rfind("\n", 0, match.start()) + 1
        line_end = text.find("\n", match.start())
        if line_end == -1:
            line_end = len(text)
        line = text[line_start:line_end]
        eq = line.find("=", match.start() - line_start)
        if eq == -1:
            return g2
        rest = line[eq + 1:].strip()
        end = rest.find("}}")
        if end != -1:
            candidate = rest[:end + 2]
            # include closing quote if it was a quoted wrapper
            if rest[:1] in ("'", '"') and len(rest) > end + 2 and rest[end + 2] == rest[0]:
                candidate = rest[:end + 3]
            return candidate
    return g2


def iter_secret_findings(text: str) -> list[dict[str, Any]]:
    """Return redacted secret findings from file text."""
    findings: list[dict[str, Any]] = []
    for match in SECRET_PATTERN.finditer(text):
        value = _extract_value_for_match(text, match)
        if _is_safe_indirection_value(value):
            continue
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
