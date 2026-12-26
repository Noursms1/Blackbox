"""Evidence cases: a claim and the measurements taken about it, adjudicated.

The engine reads a case, never measures it: no network, no execution, no writes.
The verdict is a pure function of the case document and the rule set, so the same
inputs replay to the same answer.
"""

from blackbox.cases.adjudicate import adjudicate
from blackbox.cases.model import CaseDocument, CaseRefused, load_case

__all__ = ["CaseDocument", "CaseRefused", "load_case", "adjudicate"]
