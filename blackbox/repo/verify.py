from __future__ import annotations

from pathlib import Path
from typing import Any


class VerifyError(RuntimeError):
    def __init__(self, message: str, *, exit_code: int = 2):
        super().__init__(message)
        self.exit_code = exit_code


def verify_patch(
    *,
    name: str,
    patch_path: Path,
    against_item_id: int | None = None,
    db: str | Path | None = None,
) -> dict[str, Any]:
    raise NotImplementedError("v0.6 verify not implemented yet")
