from __future__ import annotations

from pathlib import Path
from typing import Any


class ProposeError(RuntimeError):
    def __init__(self, message: str, *, exit_code: int = 2):
        super().__init__(message)
        self.exit_code = exit_code


def propose_fix(
    *,
    name: str,
    item_id: int,
    out: Path | None = None,
    db: str | Path | None = None,
) -> dict[str, Any]:
    raise NotImplementedError("v0.6 propose not implemented yet")
