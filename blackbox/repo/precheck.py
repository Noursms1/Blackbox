from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from blackbox.ledger.mapping import iter_secret_findings, redact_secret
from blackbox.paths import collect_source_files

EXECUTABLE_EXTS = {
    ".exe", ".dll", ".ocx", ".com", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".wsf", ".msi", ".scr",
}
ARCHIVE_EXTS = {".zip", ".jar", ".war", ".ear", ".tar", ".gz", ".tgz", ".7z", ".rar"}
LICENSE_NAMES = {"license", "copying", "license.txt", "license.md", "copying.txt", "copying.md"}
LFS_PREFIX = "version https://git-lfs.github.com/spec/v1"


@dataclass
class PrecheckFinding:
    kind: str
    path: str
    detail: str
    severity: int


def _classify_license(text: str) -> str:
    t = text.lower()
    if "mit license" in t or ("permission is hereby granted, free of charge" in t and "mit" in t):
        return "MIT"
    if "apache license" in t and "version 2.0" in t:
        return "Apache-2.0"
    if "gnu general public license" in t and "version 3" in t:
        return "GPL-3.0"
    if "gnu general public license" in t and "version 2" in t:
        return "GPL-2.0"
    if "bsd license" in t or "redistribution and use in source and binary forms" in t:
        return "BSD"
    if "mit" in t and "permission is hereby granted" in t:
        return "MIT"
    return "Proprietary/Unknown"


def _is_text_file(path: Path, limit: int = 1024 * 1024) -> bool:
    try:
        if path.stat().st_size > limit:
            return False
        with path.open("rb") as f:
            chunk = f.read(8192)
        if b"\x00" in chunk:
            return False
        return True
    except Exception:
        return False


def _read_text_limited(path: Path, limit: int = 1024 * 1024) -> str | None:
    try:
        if path.stat().st_size > limit:
            return None
        data = path.read_bytes()
        if b"\x00" in data[:8192]:
            return None
        return data.decode("utf-8", errors="replace")
    except Exception:
        return None


def _is_executable_bit(path: Path) -> bool:
    try:
        mode = path.stat().st_mode
        return bool(mode & 0o111)
    except Exception:
        return False


def _find_submodules(root: Path) -> list[str]:
    gm = root / ".gitmodules"
    if not gm.exists() or not gm.is_file():
        return []
    try:
        text = gm.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return [".gitmodules"]
    # parse path = ...
    names = []
    for line in text.splitlines():
        m = re.match(r"\s*path\s*=\s*(.+)\s*$", line)
        if m:
            names.append(m.group(1).strip())
    return names or [".gitmodules"]


def run_prechecks(source_root: Path, *, blob_limit_bytes: int = 50 * 1024 * 1024) -> dict[str, Any]:
    root = source_root.resolve()
    files, skipped_outside = collect_source_files(root)
    findings: list[PrecheckFinding] = []
    lfs_pointers = 0
    submodule_names = _find_submodules(root)
    submodules_skipped = len(submodule_names)

    for name in submodule_names:
        findings.append(PrecheckFinding(
            kind="submodule",
            path=name,
            detail="submodule not imported",
            severity=2,
        ))

    for skipped in skipped_outside:
        findings.append(PrecheckFinding(
            kind="symlink_outside",
            path=skipped,
            detail="path resolves outside source root; skipped",
            severity=3,
        ))

    license_detected = None
    # license detection
    for p in files:
        if p.name.lower() in LICENSE_NAMES or p.name.lower().startswith("license") or p.name.lower().startswith("copying"):
            text = _read_text_limited(p, limit=256 * 1024)
            if text is not None:
                license_detected = _classify_license(text)
                rel = p.resolve().relative_to(root).as_posix()
                findings.append(PrecheckFinding(
                    kind="license",
                    path=rel,
                    detail=f"license detected: {license_detected}",
                    severity=1,
                ))
                break

    for p in files:
        rel = p.resolve().relative_to(root).as_posix()
        ext = p.suffix.lower()
        try:
            size = p.stat().st_size
        except Exception:
            size = 0

        # huge file
        if size > blob_limit_bytes:
            findings.append(PrecheckFinding(kind="huge_file", path=rel, detail=f"file exceeds blob limit ({size} bytes)", severity=2))

        # LFS pointer
        lfs = False
        try:
            with p.open("rb") as f:
                head = f.read(200)
            if head.startswith(LFS_PREFIX.encode("utf-8")):
                lfs = True
                lfs_pointers += 1
                findings.append(PrecheckFinding(kind="huge_file", path=rel, detail="git-lfs pointer (not downloaded)", severity=2))
        except Exception:
            pass

        # executable
        if ext in EXECUTABLE_EXTS or (os.name != "nt" and _is_executable_bit(p) and ext not in {".md", ".txt", ""}):
            findings.append(PrecheckFinding(kind="executable", path=rel, detail=f"executable artifact ({ext or 'exec-bit'})", severity=2))

        # nested archive
        if ext in ARCHIVE_EXTS:
            findings.append(PrecheckFinding(kind="archive", path=rel, detail="nested archive not unpacked", severity=1))

        # secret (text files <= 1MB)
        if not lfs and _is_text_file(p, limit=1024 * 1024):
            text = _read_text_limited(p, limit=1024 * 1024)
            if text is not None:
                for sec in iter_secret_findings(text):
                    findings.append(PrecheckFinding(
                        kind="secret",
                        path=rel,
                        detail=f"secret pattern at line {sec['line']}: {sec['excerpt']}",
                        severity=5,
                    ))

    # de-dupe obvious duplicates
    uniq = []
    seen = set()
    for f in findings:
        k = (f.kind, f.path, f.detail)
        if k in seen:
            continue
        seen.add(k)
        uniq.append(f)

    counts: dict[str, int] = {}
    for f in uniq:
        counts[f.kind] = counts.get(f.kind, 0) + 1

    return {
        "findings": uniq,
        "counts": counts,
        "license_detected": license_detected,
        "submodules_skipped": submodules_skipped,
        "lfs_pointers": lfs_pointers,
        "skipped_outside_root": len(skipped_outside),
    }
