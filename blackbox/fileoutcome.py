"""What the analysis did with one file, recorded once, so two runs can be compared.

A delta may say a finding disappeared only when the file it lived in was read
this time. That fact has to be recorded by the run that read it, or the two
sides of a comparison classify the same file differently and the delta reports a
disappearance the tool cannot support. This module is that record, and the words
for it.

The outcomes are few on purpose:

- ``analysed``: a rule read the file, and the read finished without an error.
- ``discovery_only``: the file was read and its language identified, and no rule
  analyses that language. A zero count here is a statement about the tool.
- ``not_analysed``: the file was not read, and ``reason`` says why.

``partial`` and ``truncated`` are flags rather than outcomes because a file can
be read and still not read whole: an adapter that raised after collecting some
findings, or input that stopped at the budget. Only a file whose ``read_whole``
is true supports the claim that something it used to hold is gone.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

ANALYSED = "analysed"
DISCOVERY_ONLY = "discovery_only"
NOT_ANALYSED = "not_analysed"

OUTCOMES: tuple[str, ...] = (ANALYSED, DISCOVERY_ONLY, NOT_ANALYSED)

READ_AS_TEXT = "text"

REASON_BINARY = "binary"
REASON_UNKNOWN_LANGUAGE = "unknown_language"
REASON_UNREADABLE = "unreadable"
REASON_ANALYSIS_ERROR = "analysis_error"
REASON_OUTSIDE_ROOT = "outside_root"
#: The file was text, no analyser reads its language, and it was over the budget the
#: text rules work within, so nothing read it at all.
REASON_OVER_BUDGET = "over_budget"

REASONS: tuple[str, ...] = (
    REASON_BINARY,
    REASON_UNKNOWN_LANGUAGE,
    REASON_UNREADABLE,
    REASON_ANALYSIS_ERROR,
    REASON_OUTSIDE_ROOT,
    REASON_OVER_BUDGET,
)


@dataclass
class FileOutcome:
    """One file, in one analysis: how it was read, and what that read covered."""

    path: str
    sha256: str = ""
    # The size the file had when it was hashed. A comparison uses it to look for
    # this file's content elsewhere in the tree without hashing every candidate.
    size_bytes: int = 0
    language: str = ""
    maturity: str = ""
    outcome: str = NOT_ANALYSED
    reason: str = ""
    #: What read this file, when that is not a language analyser. The secret scan
    #: reads any text inside the budget whatever the detector called the file, so a
    #: file no analyser knows can still have been read whole. Empty when nothing
    #: read it beyond the language analyser the outcome already describes.
    read_as: str = ""
    partial: bool = False
    truncated: bool = False
    findings: int = 0
    # Why the read did not finish, when it did not. The type and the message of
    # the failure, so a reader can see it without re-running the analysis.
    note: str = ""

    @property
    def read_whole(self) -> bool:
        """Whether this file's silence is evidence that a finding is not there.

        Only a file a rule read, in full, without an error qualifies. A file that
        was identified but not analysed, that could not be read, whose adapter
        raised part way, or whose input stopped at the budget, says nothing about
        what it does not contain.
        """

        read = self.outcome == ANALYSED or self.read_as == READ_AS_TEXT
        return read and not self.partial and not self.truncated

    def as_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "sha256": self.sha256,
            "size_bytes": self.size_bytes,
            "language": self.language,
            "maturity": self.maturity,
            "outcome": self.outcome,
            "reason": self.reason,
            "read_as": self.read_as,
            "partial": self.partial,
            "truncated": self.truncated,
            "findings": self.findings,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, row: Mapping[str, Any]) -> "FileOutcome":
        return cls(
            path=str(row.get("path") or ""),
            sha256=str(row.get("sha256") or ""),
            size_bytes=int(row.get("size_bytes") or 0),
            language=str(row.get("language") or ""),
            maturity=str(row.get("maturity") or ""),
            outcome=str(row.get("outcome") or NOT_ANALYSED),
            reason=str(row.get("reason") or ""),
            read_as=str(row.get("read_as") or ""),
            partial=bool(row.get("partial")),
            truncated=bool(row.get("truncated")),
            findings=int(row.get("findings") or 0),
            note=str(row.get("note") or ""),
        )


def classify(
    *,
    binary: bool = False,
    language: str = "",
    maturity: str = "",
    unreadable: bool = False,
    errored: bool = False,
    read: bool = False,
) -> tuple[str, str]:
    """The outcome and reason for a file, from what the analysis saw.

    The order matters: a binary is never analysed whatever its language says, an
    unreadable file is not "unknown language" (the tool failed, the format did
    not), and a language the registry identifies with no rule behind it is
    discovery only rather than analysed.
    """

    if binary:
        return NOT_ANALYSED, REASON_BINARY
    if unreadable:
        return NOT_ANALYSED, REASON_UNREADABLE
    if errored:
        return ANALYSED, REASON_ANALYSIS_ERROR
    if not language or language == "Unknown":
        return NOT_ANALYSED, REASON_UNKNOWN_LANGUAGE
    if maturity == "discovery-only":
        return DISCOVERY_ONLY, ""
    return ANALYSED, ""
