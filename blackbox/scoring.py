from __future__ import annotations


# The categories whose content is executed when the project runs. A file in any
# other category - documentation, configuration, data, a form definition, a
# project file, a binary - cannot run, so a finding in it cannot be reachable
# code and it must never outrank the code it sits next to.
EXECUTABLE_CATEGORIES = frozenset({"source", "script"})

# A file can be filed under a category that does not run and still carry code
# that does. A VB6 `.frm` is a form definition and its event handlers are VB6
# that runs when the form opens, so the language decides there, not the
# category. The other form definitions - Delphi `.dfm`, HTML, CSS - hold no
# code and stay non-executable.
EXECUTABLE_LANGUAGES = frozenset({"Visual Basic 6 Form"})

# What a file that cannot run is worth on the exposure axis. One, the same as
# configuration: the finding is real, the reachability it implies is not.
NON_EXECUTABLE_EXPOSURE = 1


def has_executable_content(language: str, category: str) -> bool:
    """True when the file's own content is code that can run.

    `language` decides for the files whose category does not describe their
    content - a VB6 form - and the category decides for the rest.
    """

    return category in EXECUTABLE_CATEGORIES or language in EXECUTABLE_LANGUAGES


def exposure_for(language: str, category: str) -> int:
    """How reachable the code is from outside the process.

    A file that cannot execute scores the floor, whatever language it is
    written in, so a README that carries a credential is still reported but
    cannot take the top of the list from the code around it. Real source keeps
    exactly the score it had.
    """

    if not has_executable_content(language, category):
        return NON_EXECUTABLE_EXPOSURE
    if language in {"Classic ASP", "Classic ASP Application", "PHP", "JavaScript", "TypeScript"}:
        return 3
    if category in {"configuration", "script"}:
        return 1
    return 2


def centrality_for(path: str, in_degree: dict[str, int]) -> int:
    """How many files depend on this one; the top decile is worth more."""

    deg = in_degree.get(path, 0)
    if deg <= 0:
        base = 1
    else:
        base = 2
    # Top 10% (at least one file) get 3.
    if not in_degree:
        return base
    values = sorted(in_degree.values(), reverse=True)
    n = len(values)
    top_k = max(1, (n + 9) // 10)  # ceil(n*0.1)
    threshold = values[top_k - 1]
    if deg >= threshold and deg > 0:
        return 3
    return base


def priority_score(
    severity: int,
    exposure: int,
    centrality: int,
    confidence: float,
) -> float:
    """The single priority formula shared by the ledger and the report."""

    return round(severity * exposure * centrality * confidence, 2)
