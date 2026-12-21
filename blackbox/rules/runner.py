"""Run the language rule packs over one file and return report findings.

The packs carry rules for Python, JavaScript, Java, Go and PHP, each with its CWE
and OWASP label, its framework and its branch. This module is the runner: it
takes a file's text and language, applies every rule the packs hold for that
language, and returns one finding per rule per line in the shape the report's
register takes.

Two refusals, both deliberate:

- A rule is applied only to the language it was written for. A Python rule run
  over Java source is a false positive with a plausible name.
- A rule that carries no CWE and no OWASP label still reports, with the empty
  label and `unlabelled: True`, because a rule that silently loses its label is
  a rule that cannot be reported. Nothing is dropped for being unlabelled.
"""

from __future__ import annotations

from typing import Any

from blackbox.rules import registry

# Blackbox's language names, as the detector writes them, to the pack names.
LANGUAGE_NAMES = {
    "Python": "python",
    "JavaScript": "javascript",
    "TypeScript": "javascript",
    "Java": "java",
    "Go": "go",
    "PHP": "php",
}


def pack_name_for(language: str) -> str | None:
    return LANGUAGE_NAMES.get(language)


def findings_for(relative_path: str, language: str, text: str) -> list[dict[str, Any]]:
    """One finding per rule per line, with the rule's own labels kept."""

    name = pack_name_for(language)
    if name is None:
        return []
    module = registry.get(name)
    if module is None:
        return []

    rows: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()
    lines = text.splitlines()
    for rule in module.all_rules():
        for index, line in enumerate(lines, start=1):
            if not rule.pattern.search(line):
                continue
            key = (rule.id, index)
            if key in seen:
                continue
            seen.add(key)
            rows.append(
                {
                    "category": "security" if rule.category == "security" else rule.category,
                    "title": rule.name,
                    "severity": rule.severity,
                    "impact": rule.severity,
                    "likelihood": "possible",
                    "confidence": 0.6,
                    "consequence": rule.desc,
                    "recommendation": rule.fix,
                    "file": relative_path,
                    "line": index,
                    "excerpt": line.strip()[:120],
                    # The label the rule carries, kept as it was written.
                    "rule_id": rule.id,
                    "cwe": rule.cwe or "",
                    "owasp": rule.owasp or "",
                    "unlabelled": not (rule.cwe or rule.owasp),
                    "framework": rule.framework or "",
                    "branch": rule.branch or "",
                    "analysis": "rule_pack",
                }
            )
    return rows
