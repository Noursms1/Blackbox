from __future__ import annotations

import re

from blackbox.models import BusinessRule, Evidence
from blackbox.reader import excerpt_at, line_number

RULE_PATTERNS = [
    (
        r"(?i)\bIF\b.+?(?:THEN\b|:)",
        "conditional-rule",
        "Conditional business-rule candidate",
    ),
    (
        r"(?i)\b(?:VALIDATE|VALIDATION|ISVALID|CHECK)\w*\b",
        "validation",
        "Validation logic candidate",
    ),
    (
        r"(?i)\b(?:TOTAL|AMOUNT|PRICE|TAX|DISCOUNT|SALARY|BALANCE)\w*\s*[:=]",
        "calculation",
        "Financial or calculation rule candidate",
    ),
    (
        r"(?i)\bCASE\b.+?\bWHEN\b",
        "decision-table",
        "Multi-branch decision candidate",
    ),
    (
        r"(?i)\bRAISE(?:_APPLICATION_ERROR)?\b",
        "exception-rule",
        "Business exception or rejection candidate",
    ),
]

def extract_business_rules(
    relative_path: str,
    language: str,
    text: str,
) -> list[BusinessRule]:
    findings: list[BusinessRule] = []

    for pattern, rule_type, description in RULE_PATTERNS:
        for match in re.finditer(pattern, text):
            findings.append(
                BusinessRule(
                    rule_type=rule_type,
                    description=description,
                    language=language,
                    confidence=0.55,
                    status="inferred",
                    evidence=Evidence(
                        file=relative_path,
                        line=line_number(text, match.start()),
                        excerpt=excerpt_at(text, match.start()),
                        method="business-rule heuristic",
                    ),
                )
            )

    return findings[:1000]
