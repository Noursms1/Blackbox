"""Compare a report to its golden without depending on where the repo lives.

A golden that records the absolute path of the fixture makes the suite's verdict
depend on the directory it runs from: the same code fails in one checkout and
passes in another, so a green run proves less than it looks like it does. The
fixture root is replaced with `<PROJECT>` on both sides, and `analysis` is
dropped because it carries the timestamp and platform of the run itself.
"""

from __future__ import annotations

from pathlib import Path

PROJECT = "<PROJECT>"
# `analysis` carries the timestamp and the platform of the run. The provenance
# block carries the measurement date, the engine commit that is running and the
# state a carried number resolves to against that engine, which are properties
# of the run rather than of the analysis: they are pinned by
# `tests/test_v189_provenance_contract.py` with an injected clock and engine
# identity, not by a golden that would move on every commit.
RUN_SPECIFIC = {"analysis", "provenance", "measurements", "capability_measurements"}


def _substitute(value: object, root: str) -> object:
    if isinstance(value, str):
        return value.replace(root, PROJECT)
    if isinstance(value, dict):
        return {key: _substitute(item, root) for key, item in value.items()}
    if isinstance(value, list):
        return [_substitute(item, root) for item in value]
    return value


def stable(report: dict, root: Path | str) -> dict:
    """The report with the fixture path replaced and run-specific keys removed."""

    root_text = str(Path(root).resolve())
    body = {key: value for key, value in report.items() if key not in RUN_SPECIFIC}
    return _substitute(body, root_text)  # type: ignore[return-value]
