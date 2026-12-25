from __future__ import annotations

import json
import os
import re
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from blackbox import __version__
from blackbox import storage
from blackbox.repo.gitrunner import redact_url

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


class WorkspaceError(ValueError):
    def __init__(self, message: str, *, exit_code: int = 2):
        super().__init__(message)
        self.exit_code = exit_code


@dataclass
class SourceSpec:
    kind: str  # git | archive | local
    original: str
    redacted: str
    local_path: Path | None = None
    is_local: bool = False


def resolve_home() -> Path:
    env = os.environ.get("BLACKBOX_HOME")
    if env:
        return Path(env).expanduser().resolve()
    return (Path.home() / ".blackbox").resolve()


def validate_name(name: str) -> str:
    if not NAME_RE.match(name or ""):
        raise WorkspaceError(
            "Invalid repository name. Use ^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$",
            exit_code=2,
        )
    return name


def source_kind_of(root: Path) -> str:
    """The input contract a tree is read under, so a copy can present the same one.

    A plain directory and a working tree are two contracts with different boundaries and
    different denominators. The sandbox is the source plus a patch and nothing else, so it
    has to be read under the same contract; a copy that silently changed kind would make
    every comparison of the two a comparison of the isolation. One function, so the
    sandbox, the validation and a proposal's evidence cannot disagree about a path.
    """

    from blackbox.input_manifest import InputContractError, _source_kind

    try:
        kind, _ = _source_kind(str(root))
    except InputContractError:
        return "unsupported"
    return kind


def ensure_home_layout(home: Path) -> None:
    (home / "empty-hooks").mkdir(parents=True, exist_ok=True)
    (home / "workspaces").mkdir(parents=True, exist_ok=True)


def workspace_dir(home: Path, name: str) -> Path:
    validate_name(name)
    ws = (home / "workspaces" / name).resolve()
    base = (home / "workspaces").resolve()
    if not ws.is_relative_to(base):
        raise WorkspaceError("Workspace path escapes BLACKBOX_HOME/workspaces", exit_code=2)
    return ws


def _looks_like_local(path_str: str) -> bool:
    if path_str.startswith("file://"):
        return True
    p = Path(path_str)
    return p.exists() or path_str.startswith("/") or path_str.startswith("./") or path_str.startswith("../")


def classify_source(source: str, *, allow_local: bool) -> SourceSpec:
    raw = source.strip()
    if not raw:
        raise WorkspaceError("Source is required", exit_code=2)

    lower = raw.lower()
    # Dangerous protocols
    if lower.startswith("ext::") or lower.startswith("fd::"):
        raise WorkspaceError("Unsupported or unsafe git protocol", exit_code=2)
    if "://" in raw:
        scheme = raw.split("://", 1)[0].lower()
        if scheme in {"https", "ssh"}:
            return SourceSpec(kind="git", original=raw, redacted=redact_url(raw), is_local=False)
        if scheme in {"file"}:
            if not allow_local:
                raise WorkspaceError("Local/file sources require --allow-local", exit_code=2)
            local = Path(raw[7:]).expanduser().resolve()
            return SourceSpec(kind="git", original=raw, redacted=redact_url(raw), local_path=local, is_local=True)
        # http is not in allowlist per contract (only https, ssh, git@host)
        raise WorkspaceError("Unsupported or unsafe URL protocol (allowed: https://, ssh://, git@host:, local with --allow-local)", exit_code=2)

    # scp-like git@host:path
    if re.match(r"^[A-Za-z0-9._-]+@[A-Za-z0-9._-]+:.+", raw):
        return SourceSpec(kind="git", original=raw, redacted=raw, is_local=False)

    # local path or archive
    if _looks_like_local(raw):
        if not allow_local:
            raise WorkspaceError("Local/file sources require --allow-local", exit_code=2)
        p = Path(raw).expanduser().resolve()
        if not p.exists():
            raise WorkspaceError(f"Local source does not exist: {raw}", exit_code=2)
        if p.is_file() and p.suffix.lower() in {".zip", ".tar", ".gz", ".tgz", ".7z", ".rar", ".jar", ".war", ".ear"}:
            # only zip supported for actual import; others recorded/rejected by archive importer
            kind = "archive"
        elif p.is_dir():
            # local dir -> treat as git repo if it has .git, else archive-like dir import? contract says git url/path/archive.zip
            kind = "git"
        else:
            kind = "archive"
        return SourceSpec(kind=kind, original=str(p), redacted=str(p), local_path=p, is_local=True)

    raise WorkspaceError("Unsupported source. Use https://, ssh://, git@host:, or local path/archive with --allow-local", exit_code=2)


def is_git_repo(path: Path) -> bool:
    return (path / ".git").exists()


def write_meta(ws: Path, data: dict[str, Any]) -> None:
    meta = {
        "blackbox_version": __version__,
        **data,
    }
    (ws / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read_meta(ws: Path) -> dict[str, Any]:
    p = ws / "meta.json"
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def make_writable_best_effort(root: Path) -> None:
    if not root.exists():
        return
    for p in root.rglob("*"):
        try:
            mode = p.stat().st_mode
            p.chmod(mode | stat.S_IWUSR | stat.S_IXUSR)
        except Exception:
            pass
    try:
        mode = root.stat().st_mode
        root.chmod(mode | stat.S_IWUSR | stat.S_IXUSR)
    except Exception:
        pass


def make_readonly_best_effort(root: Path) -> str | None:
    """Best-effort chmod read-only. Returns warning message on failure."""
    try:
        for p in root.rglob("*"):
            try:
                mode = p.stat().st_mode
                if p.is_file():
                    p.chmod(mode & ~stat.S_IWUSR & ~stat.S_IWGRP & ~stat.S_IWOTH)
                elif p.is_dir():
                    # keep dirs traversable
                    p.chmod(mode & ~stat.S_IWUSR & ~stat.S_IWGRP & ~stat.S_IWOTH | stat.S_IXUSR)
            except Exception:
                pass
        try:
            mode = root.stat().st_mode
            root.chmod(mode & ~stat.S_IWUSR & ~stat.S_IWGRP & ~stat.S_IWOTH | stat.S_IXUSR)
        except Exception:
            pass
        return None
    except Exception as exc:
        return f"read-only chmod not fully applied: {exc}"


def remove_workspace(ws: Path) -> None:
    # Make writable before deletion (best-effort)
    if not ws.exists():
        return
    for p in ws.rglob("*"):
        try:
            mode = p.stat().st_mode
            p.chmod(mode | stat.S_IWUSR | stat.S_IXUSR)
        except Exception:
            pass
    shutil.rmtree(ws, ignore_errors=False)
