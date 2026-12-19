from __future__ import annotations


def exposure_for(language: str, category: str) -> int:
    """How reachable the code is from outside the process."""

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
