from __future__ import annotations

import os
import subprocess
import zipfile
from pathlib import Path

FIXED_ENV = {
    "GIT_AUTHOR_NAME": "Blackbox Test",
    "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "Blackbox Test",
    "GIT_COMMITTER_EMAIL": "test@example.com",
    "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z",
    "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z",
}


def git(args: list[str], cwd: Path, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    e = os.environ.copy()
    e.update(FIXED_ENV)
    if env:
        e.update(env)
    return subprocess.run(["git", *args], cwd=str(cwd), text=True, capture_output=True, env=e, check=True)


def init_origin(origin: Path) -> str:
    origin.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["git", "init", "-b", "main"], cwd=str(origin), text=True, capture_output=True,
                       env={**os.environ, **FIXED_ENV})
    if r.returncode != 0:
        git(["init"], origin)
        git(["checkout", "-b", "main"], origin)
    (origin / "hello.txt").write_text("hello\n", encoding="utf-8")
    git(["add", "hello.txt"], origin)
    git(["commit", "-m", "init"], origin)
    return git(["rev-parse", "HEAD"], origin).stdout.strip()


def commit_file(origin: Path, name: str, content: str, msg: str = "update") -> str:
    (origin / name).write_text(content, encoding="utf-8")
    git(["add", name], origin)
    git(["commit", "-m", msg], origin)
    return git(["rev-parse", "HEAD"], origin).stdout.strip()


def make_zip(zip_path: Path, files: dict[str, bytes | str]) -> Path:
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w") as zf:
        for name, content in files.items():
            if isinstance(content, str):
                content = content.encode("utf-8")
            zf.writestr(name, content)
    return zip_path


def make_zip_slip(zip_path: Path) -> Path:
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("../evil.txt", "pwned")
    return zip_path
