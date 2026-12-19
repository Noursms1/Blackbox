#!/usr/bin/env python3
"""Build CipherLangApp_Windows.zip (owner-authorized 2026-11-15).

Zips the project (source + tests + windows_export + docs) to a phone-visible
path: /storage/emulated/0/belgi_data/Connect/CipherLangApp_Windows.zip

Excluded: .venv, __pycache__, caches, state files with runtime data.
"""
import os
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = Path(os.environ.get("CLA_ZIP_OUT",
                          "/storage/emulated/0/belgi_data/Connect"))

EXCLUDE_DIRS = {".venv", "__pycache__", ".git", ".pytest_cache",
                ".mypy_cache", "node_modules", "state", "uploads", ".cla"}
EXCLUDE_EXT = {".pyc", ".pyo", ".log", ".db", ".sqlite3"}


def keep(path: Path) -> bool:
    parts = set(path.parts)
    if parts & EXCLUDE_DIRS:
        return False
    if path.suffix.lower() in EXCLUDE_EXT:
        return False
    return True


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    zip_path = OUT / "CipherLangApp_Windows.zip"
    n = 0
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(ROOT.rglob("*")):
            if p.is_file():
                rel = p.relative_to(ROOT)
                if not keep(rel):
                    continue
                z.write(p, str(rel))
                n += 1
    size_mb = zip_path.stat().st_size / 1_048_576
    print(f"OK: {zip_path} ({n} files, {size_mb:.1f} MB)")


if __name__ == "__main__":
    main()
