from __future__ import annotations

from pathlib import Path

# Keep in sync with scanner.IGNORED_DIRECTORIES (shared constant).
IGNORED_DIRECTORIES = {
    ".git",
    ".svn",
    ".hg",
    ".idea",
    ".vs",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    "bin",
    "obj",
    "dist",
    "build",
}


def is_within_root(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except Exception:
        return False


def collect_source_files(project_path: Path) -> tuple[list[Path], list[str]]:
    """Return (safe_files, skipped_outside_root_relative_or_path_strings).

    - Ignores IGNORED_DIRECTORIES.
    - Does not follow symlinks outside root.
    - Uses resolve()+relative_to(root) guard.
    """
    root = project_path.resolve()
    safe: list[Path] = []
    skipped: list[str] = []
    # Use os.walk to avoid following symlinked dirs.
    stack = [root]
    while stack:
        current = stack.pop()
        try:
            entries = sorted(current.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            continue
        for entry in entries:
            # Skip ignored directory names
            if entry.name in IGNORED_DIRECTORIES:
                continue
            try:
                is_link = entry.is_symlink()
            except OSError:
                continue
            # Resolve and ensure inside root
            try:
                resolved = entry.resolve()
            except OSError:
                skipped.append(_rel(entry, root))
                continue
            if not is_within_root(resolved, root):
                skipped.append(_rel(entry, root))
                continue
            if is_link:
                # Symlink that resolves inside root: treat carefully.
                # If it points to a dir, do not traverse it as dir (avoid surprises) unless safe;
                # but easier to skip symlinked dirs and allow symlinked files inside root.
                if resolved.is_dir():
                    # skip symlinked dirs to avoid loops/duplication
                    continue
                if resolved.is_file():
                    safe.append(entry)
                continue
            try:
                if entry.is_dir():
                    stack.append(entry)
                elif entry.is_file():
                    safe.append(entry)
            except OSError:
                continue
    safe.sort(key=lambda value: str(value).lower())
    return safe, skipped


def _rel(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except Exception:
        try:
            return path.relative_to(root).as_posix()
        except Exception:
            return str(path)
