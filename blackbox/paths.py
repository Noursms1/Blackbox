from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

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

#: Why a directory was not entered.
PRUNED_IGNORED = "ignored_directory"
PRUNED_SYMLINK = "symlink_directory"
PRUNED_UNREADABLE = "unreadable_directory"


@dataclass(frozen=True)
class PrunedDirectory:
    """A directory the walk did not enter, and the rule that stopped it.

    A directory the walk skips is not an empty one. A file that is missing from
    the walk may be sitting in a directory nothing looked at, so the walk has to
    say which directories it did not enter; without that record, a deletion and a
    move into a build directory are the same observation.
    """

    path: str
    reason: str
    # What the directory held when the walk ran: a count and a digest over its
    # files' paths and sizes, stat only. A comparison recomputes both before it
    # reads the directory, so a tree that changed between the walk and the
    # comparison is reported instead of used.
    files: int = 0
    digest: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "reason": self.reason,
            "files": self.files,
            "digest": self.digest,
        }


@dataclass
class Walk:
    """What one pass over a tree took, and what it left behind."""

    files: list[Path] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    pruned: list[PrunedDirectory] = field(default_factory=list)


def is_within_root(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except Exception:
        return False


def walk_source_files(project_path: Path) -> Walk:
    """Walk a tree, and record the directories the walk did not enter.

    The files and the skipped paths are what ``collect_source_files`` has always
    returned. ``pruned`` is the part that used to be lost: an ignored directory,
    a symlinked directory, a directory that could not be listed. Each is a place
    the analysis has no record of, and a comparison that does not know about them
    reads a file's absence from a pruned directory as a deletion.
    """

    root = project_path.resolve()
    walk = Walk()
    stack = [root]
    while stack:
        current = stack.pop()
        try:
            entries = sorted(current.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            if current != root:
                walk.pruned.append(_pruned(root, current, PRUNED_UNREADABLE))
            continue
        for entry in entries:
            # Skip ignored directory names
            if entry.name in IGNORED_DIRECTORIES:
                walk.pruned.append(_pruned(root, entry, PRUNED_IGNORED))
                continue
            try:
                is_link = entry.is_symlink()
            except OSError:
                continue
            # Resolve and ensure inside root
            try:
                resolved = entry.resolve()
            except OSError:
                walk.skipped.append(_rel(entry, root))
                continue
            if not is_within_root(resolved, root):
                walk.skipped.append(_rel(entry, root))
                continue
            if is_link:
                # Symlink that resolves inside root: treat carefully.
                # If it points to a dir, do not traverse it as dir (avoid surprises) unless safe;
                # but easier to skip symlinked dirs and allow symlinked files inside root.
                if resolved.is_dir():
                    # skip symlinked dirs to avoid loops/duplication
                    walk.pruned.append(_pruned(root, entry, PRUNED_SYMLINK))
                    continue
                if resolved.is_file():
                    walk.files.append(entry)
                continue
            try:
                if entry.is_dir():
                    stack.append(entry)
                elif entry.is_file():
                    walk.files.append(entry)
            except OSError:
                continue
    walk.files.sort(key=lambda value: str(value).lower())
    walk.pruned.sort(key=lambda value: value.path)
    return walk


def collect_source_files(project_path: Path) -> tuple[list[Path], list[str]]:
    """Return (safe_files, skipped_outside_root_relative_or_path_strings).

    - Ignores IGNORED_DIRECTORIES.
    - Does not follow symlinks outside root.
    - Uses resolve()+relative_to(root) guard.
    """

    walk = walk_source_files(project_path)
    return walk.files, walk.skipped


def _pruned(root: Path, directory: Path, reason: str) -> PrunedDirectory:
    relative = _rel(directory, root)
    state = directory_state(root, relative)
    return PrunedDirectory(relative, reason, state["files"], state["digest"])


def directory_state(root: Path, relative: str) -> dict[str, Any]:
    """What one directory holds now: a file count and a path-and-size digest.

    It stats and never reads. The question is only whether the area a comparison
    is about to read is the same one the walk left, and paths plus sizes answer
    that at the cost of a walk rather than a hash of every file in `node_modules`.
    """

    base = root / relative
    lines: list[str] = []
    files = 0
    if base.is_dir():
        for directory, _directories, filenames in os.walk(base, followlinks=False):
            for name in sorted(filenames):
                candidate = Path(directory) / name
                try:
                    if candidate.is_symlink() or not candidate.is_file():
                        continue
                    if not is_within_root(candidate, root):
                        continue
                    size = candidate.stat().st_size
                    under = candidate.resolve().relative_to(root).as_posix()
                except (OSError, ValueError):
                    continue
                files += 1
                lines.append(f"{under}\0{size}")
    digest = hashlib.sha256("\n".join(sorted(lines)).encode("utf-8")).hexdigest()[:16]
    return {"files": files, "digest": digest}


def recorded_pruned_state(entries: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The pruned area as a snapshot recorded it, from its own per-directory records."""

    lines = [
        f"{entry.get('path', '')}\0{int(entry.get('files') or 0)}\0{entry.get('digest', '')}"
        for entry in entries
    ]
    return {
        "files": sum(int(entry.get("files") or 0) for entry in entries),
        "digest": hashlib.sha256("\n".join(sorted(lines)).encode("utf-8")).hexdigest()[:16],
    }


def read_pruned_state(
    project_path: Path, entries: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    """The pruned area as it is now, read from the tree the snapshot named."""

    root = project_path.resolve()
    now = [
        {"path": entry.get("path", ""), **directory_state(root, str(entry.get("path", "")))}
        for entry in entries
    ]
    return recorded_pruned_state(now)


def paths_with_content(
    project_path: Path,
    digest: str,
    *,
    size: int = 0,
    pruned: Sequence[PrunedDirectory] = (),
) -> list[str]:
    """Where this content sits inside the directories a walk did not enter.

    A file that is absent from an analysis is either gone or somewhere the walk
    did not look, and only the tree can say which. This reads the pruned
    directories for one sha256 and returns every path that carries it, so the
    answer is the content itself rather than a guess from the path.

    It compares the size before it hashes, so a deletion in a tree with a large
    build directory costs a stat per file rather than a read. ``size`` of 0 means
    the size is unknown and every candidate is hashed.
    """

    root = project_path.resolve()
    found: list[str] = []
    for entry in pruned:
        base = root / entry.path
        if not base.is_dir():
            continue
        for directory, _directories, filenames in os.walk(base, followlinks=False):
            for name in sorted(filenames):
                candidate = Path(directory) / name
                try:
                    if candidate.is_symlink() or not candidate.is_file():
                        continue
                    if not is_within_root(candidate, root):
                        continue
                    if size and candidate.stat().st_size != size:
                        continue
                    if _sha256_file(candidate) != digest:
                        continue
                except OSError:
                    continue
                found.append(candidate.relative_to(root).as_posix())
    return sorted(found)


def _sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def _rel(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except Exception:
        return path.name
