from __future__ import annotations

from pathlib import Path
from typing import Any


class SandboxError(RuntimeError):
    def __init__(self, message: str, *, exit_code: int = 2):
        super().__init__(message)
        self.exit_code = exit_code


class Sandbox:
    def __init__(self, source_root: Path, *, home: Path | None = None):
        self.source_root = Path(source_root)
        self.home = home
        self.path: Path | None = None

    def __enter__(self) -> "Sandbox":
        raise NotImplementedError("v0.6 sandbox not implemented yet")

    def __exit__(self, exc_type, exc, tb) -> None:
        self.cleanup()

    def create(self) -> Path:
        raise NotImplementedError("v0.6 sandbox not implemented yet")

    def apply_patch(self, patch_path: Path) -> None:
        raise NotImplementedError("v0.6 sandbox not implemented yet")

    def scan(self, *, db: Path | None = None, project_name: str = "sandbox") -> dict[str, Any]:
        raise NotImplementedError("v0.6 sandbox not implemented yet")

    def cleanup(self) -> None:
        raise NotImplementedError("v0.6 sandbox not implemented yet")
