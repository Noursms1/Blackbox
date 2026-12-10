from __future__ import annotations

import os
import shutil
import zipfile
from pathlib import Path

from blackbox.repo.workspace import WorkspaceError

MAX_TOTAL_BYTES = 2 * 1024 * 1024 * 1024  # 2 GB
MAX_RATIO = 200


def _is_symlink_member(info: zipfile.ZipInfo) -> bool:
    # Unix symlink mode in external_attr high bits
    mode = (info.external_attr >> 16) & 0o170000
    return mode == 0o120000


def _safe_member_name(name: str) -> str:
    # normalize separators
    name = name.replace("\\", "/")
    if not name or name.endswith("/"):
        return name
    if name.startswith("/"):
        raise WorkspaceError(f"Archive member has absolute path: {name}", exit_code=2)
    # drive letters
    if re_match_drive(name):
        raise WorkspaceError(f"Archive member has absolute path: {name}", exit_code=2)
    parts = name.split("/")
    if any(p == ".." for p in parts):
        raise WorkspaceError(f"Archive member escapes root (..): {name}", exit_code=2)
    # also reject empty/./tricky
    clean = "/".join(p for p in parts if p not in ("", "."))
    if not clean:
        raise WorkspaceError(f"Archive member has invalid path: {name}", exit_code=2)
    return clean


def re_match_drive(name: str) -> bool:
    import re
    return bool(re.match(r"^[A-Za-z]:", name))


def import_zip_archive(archive_path: Path, dest_source: Path) -> dict[str, int]:
    """Safely extract zip into dest_source (atomic)."""
    archive_path = archive_path.resolve()
    if not archive_path.exists() or not archive_path.is_file():
        raise WorkspaceError(f"Archive not found: {archive_path}", exit_code=2)
    if archive_path.suffix.lower() != ".zip":
        raise WorkspaceError("Only .zip archives are supported for import in v0.5", exit_code=2)

    parent = dest_source.parent
    parent.mkdir(parents=True, exist_ok=True)
    tmp = parent / (".tmp-extract-" + dest_source.name)
    if tmp.exists():
        shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True, exist_ok=False)

    total = 0
    files = 0
    try:
        with zipfile.ZipFile(archive_path) as zf:
            infos = zf.infolist()
            for info in infos:
                name = info.filename.replace("\\", "/")
                if _is_symlink_member(info):
                    raise WorkspaceError(f"Archive contains symlink member: {name}", exit_code=2)
                # directories ok
                clean = _safe_member_name(name)
                if clean.endswith("/"):
                    (tmp / clean).mkdir(parents=True, exist_ok=True)
                    continue
                # skip directory entries
                if info.is_dir():
                    (tmp / clean).mkdir(parents=True, exist_ok=True)
                    continue

                # size/bomb checks
                size = int(info.file_size)
                comp = int(info.compress_size) if info.compress_size else 1
                if size < 0 or comp < 0:
                    raise WorkspaceError(f"Archive member has invalid size: {name}", exit_code=2)
                if total + size > MAX_TOTAL_BYTES:
                    raise WorkspaceError("Archive exceeds total unpacked size limit (2GB)", exit_code=2)
                ratio = (size / comp) if comp > 0 else float("inf")
                if ratio > MAX_RATIO and size > 1024 * 1024:  # guard against tiny header quirks
                    raise WorkspaceError(f"Archive compression ratio too high: {name}", exit_code=2)
                # also detect obvious bomb when compress_size is tiny but file_size huge
                if comp <= 1024 and size > MAX_RATIO * 1024:
                    raise WorkspaceError(f"Archive compression ratio too high: {name}", exit_code=2)

                target = (tmp / clean).resolve()
                if not target.is_relative_to(tmp.resolve()):
                    raise WorkspaceError(f"Archive member escapes root: {name}", exit_code=2)
                target.parent.mkdir(parents=True, exist_ok=True)

                with zf.open(info, "r") as src, target.open("wb") as out:
                    written = 0
                    while True:
                        chunk = src.read(1024 * 1024)
                        if not chunk:
                            break
                        written += len(chunk)
                        if total + written > MAX_TOTAL_BYTES:
                            raise WorkspaceError("Archive exceeds total unpacked size limit (2GB)", exit_code=2)
                        out.write(chunk)
                total += written
                files += 1

        # atomic move
        if dest_source.exists():
            shutil.rmtree(dest_source)
        tmp.replace(dest_source)
        return {"files": files, "total_bytes": total}
    except WorkspaceError:
        shutil.rmtree(tmp, ignore_errors=True)
        # ensure no partial dest
        if dest_source.exists() and not any(dest_source.iterdir()):
            try:
                dest_source.rmdir()
            except Exception:
                pass
        raise
    except zipfile.BadZipFile as exc:
        shutil.rmtree(tmp, ignore_errors=True)
        raise WorkspaceError(f"Invalid zip archive: {exc}", exit_code=2) from exc
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
