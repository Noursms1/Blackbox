from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


@dataclass(frozen=True)
class ReasonDef:
    code: str
    default_severity: int
    title: str
    description: str


class ReasonCode(str, Enum):
    RT_EOL = "RT-EOL"
    LANG_EOL = "LANG-EOL"
    API_REMOVED = "API-REMOVED"
    DEP_VULN = "DEP-VULN"
    DEP_OBSOLETE = "DEP-OBSOLETE"
    COM_ACTIVEX = "COM-ACTIVEX"
    BIT_32 = "BIT-32"
    ENC_LEGACY = "ENC-LEGACY"
    SEC_INJECT = "SEC-INJECT"
    SEC_SECRET = "SEC-SECRET"
    BIN_OPAQUE = "BIN-OPAQUE"
    ARCH_COUPLING = "ARCH-COUPLING"


REASON_DEFS: dict[ReasonCode, ReasonDef] = {
    ReasonCode.RT_EOL: ReasonDef(
        ReasonCode.RT_EOL.value, 4,
        "Runtime / framework end of life",
        "A runtime or framework version has reached end of support.",
    ),
    ReasonCode.LANG_EOL: ReasonDef(
        ReasonCode.LANG_EOL.value, 4,
        "Language / version end of life",
        "A language or language version has reached end of support.",
    ),
    ReasonCode.API_REMOVED: ReasonDef(
        ReasonCode.API_REMOVED.value, 4,
        "Removed or deprecated API",
        "Code uses an API removed in the target runtime/version.",
    ),
    ReasonCode.DEP_VULN: ReasonDef(
        ReasonCode.DEP_VULN.value, 5,
        "Vulnerable dependency",
        "A dependency has a known vulnerability.",
    ),
    ReasonCode.DEP_OBSOLETE: ReasonDef(
        ReasonCode.DEP_OBSOLETE.value, 3,
        "Obsolete dependency/component",
        "A dependency or component is obsolete or unsupported.",
    ),
    ReasonCode.COM_ACTIVEX: ReasonDef(
        ReasonCode.COM_ACTIVEX.value, 3,
        "COM/ActiveX dependency",
        "Code depends on COM/ActiveX components.",
    ),
    ReasonCode.BIT_32: ReasonDef(
        ReasonCode.BIT_32.value, 2,
        "32-bit assumption",
        "Code assumes a 32-bit runtime or platform.",
    ),
    ReasonCode.ENC_LEGACY: ReasonDef(
        ReasonCode.ENC_LEGACY.value, 3,
        "Legacy text encoding",
        "Legacy encoding may corrupt text (including Arabic) during migration.",
    ),
    ReasonCode.SEC_INJECT: ReasonDef(
        ReasonCode.SEC_INJECT.value, 5,
        "Potential injection risk",
        "User input may be concatenated into a query/command.",
    ),
    ReasonCode.SEC_SECRET: ReasonDef(
        ReasonCode.SEC_SECRET.value, 5,
        "Hardcoded secret",
        "A secret-like value appears in source/configuration.",
    ),
    ReasonCode.BIN_OPAQUE: ReasonDef(
        ReasonCode.BIN_OPAQUE.value, 2,
        "Opaque binary legacy artifact",
        "A legacy binary artifact requires authorised export for deep analysis.",
    ),
    ReasonCode.ARCH_COUPLING: ReasonDef(
        ReasonCode.ARCH_COUPLING.value, 3,
        "Architectural coupling / cycle",
        "Dependency graph contains a cycle indicating hidden coupling.",
    ),
}


def get_reason_def(code: ReasonCode | str) -> ReasonDef:
    if isinstance(code, str):
        code = ReasonCode(code)
    return REASON_DEFS[code]
