from __future__ import annotations

import os
import shutil
import stat
import uuid
from pathlib import Path
from typing import Any

from blackbox.repo.gitrunner import run_git, GitError
from blackbox.repo.workspace import make_writable_best_effort, resolve_home, source_kind_of


class SandboxError(RuntimeError):
    def __init__(self, message: str, *, exit_code: int = 2):
        super().__init__(message)
        self.exit_code = exit_code


def _parse_patch_paths(patch_text: str) -> list[str]:
    paths: list[str] = []
    for line in patch_text.splitlines():
        if line.startswith(("+++ ", "--- ")):
            raw = line[4:].strip()
            if raw == "/dev/null":
                continue
            # strip a/ b/ prefixes
            if raw.startswith("a/") or raw.startswith("b/"):
                raw = raw[2:]
            paths.append(raw)
    return paths


def _validate_patch_paths(paths: list[str], root: Path) -> None:
    root_resolved = root.resolve()
    for p in paths:
        if not p or "\x00" in p:
            raise SandboxError("Invalid patch path", exit_code=2)
        # normalize separators
        norm = p.replace("\\", "/")
        if norm.startswith("/") or norm.startswith("..") or "/../" in f"/{norm}/" or norm == "..":
            raise SandboxError(f"Patch path escapes sandbox root: {p}", exit_code=2)
        if norm == ".git" or norm.startswith(".git/") or "/.git/" in f"/{norm}/":
            raise SandboxError(f"Patch touches forbidden .git path: {p}", exit_code=2)
        target = (root_resolved / norm).resolve()
        try:
            target.relative_to(root_resolved)
        except Exception as exc:
            raise SandboxError(f"Patch path escapes sandbox root: {p}", exit_code=2) from exc


def _chmod_readonly(root: Path) -> None:
    for p in root.rglob("*"):
        try:
            mode = p.stat().st_mode
            if p.is_file():
                p.chmod(mode & ~stat.S_IWUSR & ~stat.S_IWGRP & ~stat.S_IWOTH)
            elif p.is_dir():
                p.chmod(mode & ~stat.S_IWUSR & ~stat.S_IWGRP & ~stat.S_IWOTH | stat.S_IXUSR)
        except Exception:
            pass
    try:
        mode = root.stat().st_mode
        root.chmod(mode & ~stat.S_IWUSR & ~stat.S_IWGRP & ~stat.S_IWOTH | stat.S_IXUSR)
    except Exception:
        pass


class Sandbox:
    def __init__(self, source_root: Path, *, home: Path | None = None, readonly: bool = False):
        self.source_root = Path(source_root)
        self.home = Path(home) if home is not None else resolve_home()
        self.path: Path | None = None
        self.readonly = readonly
        #: The contract the sandbox presents, recorded so a caller can check it against
        #: the source's rather than assume it.
        self.source_kind = ""

    def __enter__(self) -> "Sandbox":
        self.create()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.cleanup()

    def create(self) -> Path:
        base = self.home / "sandboxes"
        base.mkdir(parents=True, exist_ok=True)
        temp = (base / f"sandbox-{uuid.uuid4().hex}").resolve()
        self.source_kind = source_kind_of(self.source_root)
        # copytree with symlinks=False; fail if target exists
        # Exclude .git from sandbox copy (sandbox creates its own baseline repo).
        def _ignore(d, names):
            if Path(d).resolve() == self.source_root.resolve():
                return [n for n in names if n == ".git"]
            return []
        shutil.copytree(self.source_root, temp, symlinks=False, ignore=_ignore)
        try:
            os.chmod(temp, 0o700)
        except Exception:
            pass
        # A working-tree source is copied as a working tree: `git apply` and the tracked
        # file set both need the repository. A plain-directory source is copied as a
        # plain directory, because making it a working tree would add a boundary the
        # source does not have - `.gitignore` would start excluding files the directory
        # contract reads - and the copy would stop being the source plus a patch.
        # `git apply` works in a directory that is not a repository.
        if self.source_kind == "working_tree":
            run_git(["-C", str(temp), "init", "--template=", "--quiet"], home=self.home, cwd=temp)
            run_git(["-C", str(temp), "add", "-A"], home=self.home, cwd=temp)
            run_git(
                ["-c", "user.name=blackbox", "-c", "user.email=blackbox@localhost",
                 "-C", str(temp), "commit", "-m", "sandbox baseline", "--no-gpg-sign"],
                home=self.home,
                cwd=temp,
            )
        if self.readonly:
            _chmod_readonly(temp)
        self.path = temp
        return temp

    def apply_patch(self, patch_path: Path) -> None:
        if self.path is None:
            raise SandboxError("Sandbox not created", exit_code=2)
        patch_path = Path(patch_path)
        text = patch_path.read_text(encoding="utf-8", errors="replace")
        paths = _parse_patch_paths(text)
        if not paths:
            # still allow but require at least parseable patch; git apply --check will decide
            pass
        _validate_patch_paths(paths, self.path)

        # allow writes for patch apply
        make_writable_best_effort(self.path)
        try:
            # validate then apply via gitrunner
            run_git(["-C", str(self.path), "apply", "--check", "--whitespace=nowarn", str(patch_path.resolve())],
                    home=self.home, cwd=self.path)
            run_git(["-C", str(self.path), "apply", "--whitespace=nowarn", str(patch_path.resolve())],
                    home=self.home, cwd=self.path)
        except GitError as exc:
            raise SandboxError(f"Patch apply failed: {exc}", exit_code=2) from exc
        finally:
            _chmod_readonly(self.path)

    def apply_patch_text(self, text: str) -> None:
        """Apply a patch held in memory, through stdin: it is never written to a file."""

        if self.path is None:
            raise SandboxError("Sandbox not created", exit_code=2)
        paths = _parse_patch_paths(text)
        _validate_patch_paths(paths, self.path)
        make_writable_best_effort(self.path)
        try:
            for extra in (["--check"], []):
                run_git(
                    ["-C", str(self.path), "apply", *extra, "--whitespace=nowarn", "-"],
                    home=self.home,
                    cwd=self.path,
                    input_text=text,
                )
        except GitError as exc:
            raise SandboxError(f"Patch apply failed: {exc}", exit_code=2) from exc
        finally:
            _chmod_readonly(self.path)

    def scan(self, *, db: Path | None = None, project_name: str = "sandbox") -> dict[str, Any]:
        if self.path is None:
            raise SandboxError("Sandbox not created", exit_code=2)
        from blackbox.scan import scan_project
        return scan_project(self.path, project_name=project_name, db=db)

    def cleanup(self) -> None:
        if self.path is None:
            return
        path = self.path
        self.path = None
        try:
            make_writable_best_effort(path)
        except Exception:
            pass
        shutil.rmtree(path, ignore_errors=True)
