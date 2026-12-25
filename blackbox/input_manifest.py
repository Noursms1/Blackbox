"""The input contract: identity of the inputs a report is computed on.

What this module does, and nothing else:

* reads one local working tree and produces two subject hashes (content identity,
  and presence/index/dirty state), a scope hash and an analyser digest;
* records every entry inside the subject boundary with its full field set;
* returns content identities and their locations, so one content can have two
  locations without becoming two things;
* assigns every entry a disposition, and exposes final states for regular files
  as a view of those dispositions, never as a second source of truth.

What it does not do: findings, call sites, comparison, fetching, network,
permissions, scope inference beyond the rules it is handed.

Declared boundary sources: the boundary uses ``.gitignore`` inside the tree and
``.git/info/exclude``. It does not use a global ignore file or
``core.excludesFile``; those are reported with ``affected: false`` because they
never act here. That is a decision, not an accident: the boundary may therefore
differ from ``git status`` on a machine with a global ignore, and the report says
which boundary it used instead of inheriting a silent one. Attributes follow the
same rule: only ``.gitattributes`` inside the tree is consulted, and this slice
classifies by user scope rule only, so ``affected`` is false until attribute
classification exists.

Only a working tree is supported. A plain directory, a bare repository, a git
directory, a subdirectory of a working tree, and a direct commit are refused with
``unsupported_source_kind``: a plain directory is not a small case of a working
tree, since it has no tracked, no ignored and no deleted, so its boundary and its
denominators are different.

Standard library only.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from blackbox.repo.gitrunner import GitError, run_git

SCHEMA_VERSION = "input-manifest/1"
HASH_ALGORITHM = "sha256"

# Languages this slice has a parser for. Everything else is no_parser, which is an
# analysis refusal and not a statement that the file is unimportant.
PARSER_EXTENSIONS = frozenset({
    ".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".kt", ".go", ".rb", ".php",
    ".cs", ".c", ".h", ".cc", ".cpp", ".hpp", ".rs", ".swift", ".scala",
})

LFS_POINTER_HEADER = b"version https://git-lfs.github.com/spec/v1"

FILE_MODES = {"100644", "100755"}
SYMLINK_MODE = "120000"
GITLINK_MODE = "160000"

# Final states, in precedence order. A file takes the first one that applies.
PRECEDENCE = ("ingestion_refused", "rule_excluded", "analysis_ineligible", "eligible")


class InputContractError(Exception):
    """The one error type the API raises: a code, the path, and a detail."""

    def __init__(self, code: str, path, detail: str = ""):
        self.code = code
        self.path = str(path)
        self.detail = detail
        super().__init__(f"{code}: {self.path}" + (f" ({detail})" if detail else ""))


# --------------------------------------------------------------------------- #
# data shapes
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class Entry:
    path: str
    kind: str                  # file | symlink | gitlink | deleted
    present: bool
    tracked: bool
    executable: bool = False
    content_sha: str | None = None
    target: str | None = None
    gitlink_sha: str | None = None
    lfs_oid: str | None = None
    lfs_size: int | None = None
    classification: dict | None = None


@dataclass
class Manifest:
    root: str
    source_kind: str
    head: str
    subject_hash: str
    snapshot_state_hash: str
    scope_hash: str
    analyser_digest: str
    sparse: bool
    external_sources: dict
    entries: list
    occurrences: dict
    dispositions: dict
    final_states: dict
    refusal_reasons: dict
    warnings: list
    submodule_boundary_claims_refused: bool
    provenance: dict
    counts: dict


# --------------------------------------------------------------------------- #
# git plumbing, isolated from the machine the process happens to run on
# --------------------------------------------------------------------------- #

_GIT_HOME: Path | None = None


def _git_home() -> Path:
    """One scratch home per process, for the runner's hooks and logs.

    The runner refuses to run without a home to point `core.hooksPath` at, and it
    writes one log per call there. Nothing in the manifest reads those logs; the
    directory exists so that the runner can keep its own contract.
    """
    global _GIT_HOME
    if _GIT_HOME is None:
        _GIT_HOME = Path(tempfile.mkdtemp(prefix="blackbox-manifest-git-"))
    return _GIT_HOME


class _Proc:
    """The three fields this module reads, so the runner's contract stays behind it."""

    __slots__ = ("returncode", "stdout", "stderr")

    def __init__(self, returncode: int, stdout: str, stderr: str):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def _run(root: str, args: list[str]) -> _Proc:
    """Every git call in this module goes through the repository's git runner.

    The runner is the one place that disables hooks, pins the protocol set, keeps
    git from reading a system or global config, times the call out and logs it.
    Spawning git here instead would mean a second, weaker copy of those rules, and
    a global ignore or a hooks path on the machine running the tests could move a
    file out of the boundary behind the report's back. Sources that could have
    acted are reported instead, with `affected`.
    """
    try:
        result = run_git(
            args,
            cwd=Path(root),
            home=_git_home(),
            extra_env={
                "GIT_OPTIONAL_LOCKS": "0",
                # The runner leaves GIT_CONFIG_GLOBAL alone when the environment
                # already sets it. A manifest has to be the same document on a
                # machine with a global ignore as on one without, so the ambient
                # value is overridden rather than inherited.
                "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_CONFIG_NOSYSTEM": "1",
            },
        )
    except GitError as exc:
        return _Proc(exc.exit_code or 5, "", exc.stderr or str(exc))
    return _Proc(result.returncode, result.stdout, result.stderr)


def _git(root: str, *args: str, check: bool = True) -> bytes:
    proc = _run(root, list(args))
    if check and proc.returncode != 0:
        raise InputContractError(
            "git_failed", root,
            f"git {' '.join(args)}: {proc.stderr.strip()}",
        )
    return proc.stdout.encode("utf-8", "replace")


def _git_text(root: str, *args: str, check: bool = True) -> str:
    return _git(root, *args, check=check).decode("utf-8", "surrogateescape")


def _split_z(raw: bytes) -> list[str]:
    return [p.decode("utf-8", "surrogateescape") for p in raw.split(b"\0") if p]


# --------------------------------------------------------------------------- #
# hashing helpers
# --------------------------------------------------------------------------- #

def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical(fields: list[str]) -> bytes:
    """Length-prefixed fields, so two different records cannot encode alike."""
    out = bytearray()
    for f in fields:
        b = f.encode("utf-8", "surrogateescape")
        out += str(len(b)).encode() + b":" + b
    return bytes(out)


def _digest(fields: list[str]) -> str:
    return f"{HASH_ALGORITHM}:{_sha256_bytes(_canonical(fields))}"


# --------------------------------------------------------------------------- #
# what are we standing on
# --------------------------------------------------------------------------- #

def _source_kind(path: str) -> tuple[str, str]:
    """Return (kind, root). Only a working tree is supported."""
    real = os.path.realpath(path)
    if not os.path.isdir(real):
        raise InputContractError("unsupported_source_kind", path, "path is not a directory")

    looks_like_git_dir = (
        os.path.isfile(os.path.join(real, "HEAD"))
        and os.path.isdir(os.path.join(real, "objects"))
    )
    if looks_like_git_dir and not os.path.isdir(os.path.join(real, ".git")):
        bare = _git_text(real, "rev-parse", "--is-bare-repository", check=False).strip()
        if bare == "true":
            raise InputContractError("unsupported_source_kind", path, "bare repository")
        raise InputContractError("unsupported_source_kind", path, "a git directory, not a working tree")

    top = _git_text(real, "rev-parse", "--show-toplevel", check=False).strip()
    if not top:
        raise InputContractError(
            "unsupported_source_kind", path,
            "not a git working tree; a plain directory has no tracked, ignored or deleted files",
        )
    if os.path.realpath(top) != real:
        raise InputContractError(
            "unsupported_source_kind", path,
            f"subdirectory of a working tree whose root is {top}",
        )
    return "working_tree", os.path.realpath(top)


# --------------------------------------------------------------------------- #
# reading the tree
# --------------------------------------------------------------------------- #

@dataclass
class _IndexEntry:
    mode: str
    sha: str
    stage: int
    path: str


def _read_index(root: str) -> dict[str, list[_IndexEntry]]:
    by_path: dict[str, list[_IndexEntry]] = {}
    for record in _split_z(_git(root, "ls-files", "-s", "-z", check=False)):
        meta, _, path = record.partition("\t")
        parts = meta.split()
        if len(parts) != 3:
            continue
        mode, sha, stage = parts
        by_path.setdefault(path, []).append(_IndexEntry(mode, sha, int(stage), path))
    return by_path


def _read_head_tree(root: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for record in _split_z(_git(root, "ls-tree", "-r", "-z", "HEAD", check=False)):
        meta, _, path = record.partition("\t")
        parts = meta.split()
        if len(parts) == 3:
            out[path] = parts[0]
    return out


def _read_status(root: str) -> dict[str, str]:
    out: dict[str, str] = {}
    raw = _git(root, "status", "--porcelain=v1", "-z",
               "--untracked-files=all", "--ignored=matching", check=False)
    for record in _split_z(raw):
        if len(record) < 4:
            continue
        code, path = record[:2], record[3:]
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        out[path] = code
    return out


def _untracked(root: str) -> list[str]:
    return _split_z(_git(root, "ls-files", "-o", "--exclude-standard", "-z", check=False))


def _ignored(root: str) -> list[str]:
    return _split_z(_git(root, "ls-files", "-o", "-i", "--exclude-standard", "-z", check=False))


def _ignore_sources(root: str, paths: list[str]) -> dict[str, str]:
    """path -> the file that ignored it, in one git call rather than one per file."""
    if not paths:
        return {}
    out: dict[str, str] = {}
    # check-ignore takes its paths as arguments rather than on stdin: the runner
    # does not hand a child a pipe to write into, and `-z` is only accepted with
    # --stdin. A record is then `source:line:pattern<TAB>path`, split at the first
    # tab, so a tab inside a path survives; a path containing a newline would not,
    # and those go one call at a time where the whole output is one record.
    plain = [path for path in paths if "\n" not in path]
    for start in range(0, len(plain), 200):
        batch = plain[start:start + 200]
        proc = _run(root, ["check-ignore", "-v", "--no-index", *batch])
        wanted = set(batch)
        for line in proc.stdout.splitlines():
            meta, _, pathname = line.partition("\t")
            if pathname and pathname in wanted:
                out[pathname] = meta.split(":", 1)[0]
    for path in paths:
        if "\n" in path:
            proc = _run(root, ["check-ignore", "-v", "--no-index", path])
            if proc.stdout.strip():
                out[path] = proc.stdout.split("\t", 1)[0].split(":", 1)[0]
    return out


def _ignore_source(root: str, path: str) -> str | None:
    """One path, for the rare caller that is not walking the ignored set."""
    return _ignore_sources(root, [path]).get(path)


def _is_sparse(root: str) -> bool:
    value = _git_text(root, "config", "--get", "core.sparseCheckout", check=False).strip()
    return value.lower() in {"true", "1", "yes"}


def _submodules(root: str) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for line in _git_text(root, "submodule", "status", check=False).splitlines():
        if not line.strip():
            continue
        marker, rest = line[0], line[1:].split()
        if len(rest) < 2:
            continue
        path = rest[1]
        initialised = marker != "-"
        dirty = False
        if initialised:
            proc = _run(os.path.join(root, path), ["status", "--porcelain"])
            dirty = bool(proc.stdout.strip())
        out[path] = {"initialised": initialised, "dirty": dirty}
    return out


def _read_bytes(path: str) -> tuple[bytes | None, str | None]:
    """Return (bytes, refusal reason when it could not be read)."""
    try:
        with open(path, "rb") as fh:
            return fh.read(), None
    except PermissionError:
        return None, "permission_denied"
    except OSError:
        return None, "unreadable"


def _index_blob(root: str, sha: str) -> bytes | None:
    proc = _run(root, ["cat-file", "-p", sha])
    return proc.stdout.encode("utf-8", "replace") if proc.returncode == 0 else None


# --------------------------------------------------------------------------- #
# rules and scope
# --------------------------------------------------------------------------- #

def _match(path: str, patterns: list[str]) -> tuple[str, str] | None:
    """Return (pattern, matched_on) for the first rule that matches."""
    for pattern in patterns or []:
        if pattern.startswith("!"):
            raise InputContractError(
                "unsupported_pattern_negation", path,
                f"pattern {pattern!r}: negation is not implemented and is not "
                f"treated as an ordinary character",
            )
        if pattern.endswith("/"):
            if path.startswith(pattern):
                return pattern, "path"
            continue
        if fnmatch.fnmatch(path, pattern):
            return pattern, "path"
        if fnmatch.fnmatch(PurePosixPath(path).name, pattern):
            return pattern, "name"
    return None


def _scope_of(scope: dict | None) -> dict:
    scope = scope or {}
    rules = scope.get("rules") or {}
    return {
        "generated": list(rules.get("generated") or []),
        "vendored": list(rules.get("vendored") or []),
        "max_size": scope.get("max_size"),
        "follow_symlinks": bool(scope.get("follow_symlinks", True)),
    }


def _engine_of(engine: dict | None) -> dict:
    engine = engine or {}
    parsers = engine.get("parsers")
    return {
        "engine": engine.get("engine"),
        "grammars": dict(engine.get("grammars") or {}),
        "rule_packs": dict(engine.get("rule_packs") or {}),
        # the extension list decides eligibility, so it belongs in the digest:
        # changing it changes states and must not leave the digest standing still
        "parsers": sorted(parsers) if parsers else sorted(PARSER_EXTENSIONS),
    }


# --------------------------------------------------------------------------- #
# the build
# --------------------------------------------------------------------------- #

def build_manifest(path, *, scope: dict | None = None, engine: dict | None = None) -> Manifest:
    source_kind, root = _source_kind(str(path))
    scope_cfg = _scope_of(scope)
    engine_cfg = _engine_of(engine)

    # validated up front, so a refused pattern fails before anything is read
    for patterns in (scope_cfg["generated"], scope_cfg["vendored"]):
        for pattern in patterns:
            if pattern.startswith("!"):
                raise InputContractError(
                    "unsupported_pattern_negation", root, f"pattern {pattern!r}",
                )

    index = _read_index(root)
    head_sha = _git_text(root, "rev-parse", "--verify", "HEAD", check=False).strip()
    head = _read_head_tree(root)
    status = _read_status(root)                       # read once, distributed below
    unmerged = {p for p, entries in index.items() if any(e.stage != 0 for e in entries)}
    conflicted = {p: sorted(e.stage for e in entries if e.stage != 0)
                  for p, entries in index.items() if p in unmerged}
    sparse = _is_sparse(root)
    submodules = _submodules(root)
    ignored_paths = set(_ignored(root))
    untracked_paths = [p for p in _untracked(root) if p not in ignored_paths]

    warnings: list[str] = []
    if sparse:
        warnings.append(
            "sparse checkout: the claim is about the present part; the absent part is "
            "absent because of sparse"
        )

    entries: list[Entry] = []
    lfs_state: dict[str, str] = {}
    dispositions: dict[str, str] = {}
    refusal_reasons: dict[str, str] = {}
    contents: dict[str, bytes] = {}

    def add(entry: Entry) -> Entry:
        entries.append(entry)
        return entry

    # --- index entries
    for p, records in sorted(index.items()):
        stage0 = next((e for e in records if e.stage == 0), None)
        record = stage0 or records[0]
        mode = record.mode
        abspath = os.path.join(root, p)
        present = os.path.lexists(abspath)

        if p in unmerged:
            data, _ = _read_bytes(abspath)
            data = data or b""
            contents[p] = data
            add(Entry(path=p, kind="file", present=present, tracked=True,
                      content_sha=_sha256_bytes(data)))
            continue

        if mode == GITLINK_MODE:
            state = submodules.get(p, {"initialised": False, "dirty": False})
            add(Entry(path=p, kind="gitlink", present=present, tracked=True,
                      gitlink_sha=record.sha))
            if not state["initialised"]:
                dispositions[p] = "ingestion_refused"
                refusal_reasons[p] = "submodule_not_initialised"
            else:
                dispositions[p] = "resolved"
                if state["dirty"]:
                    warnings.append(
                        f"submodule dirty: {p}; no claim crosses the submodule boundary"
                    )
            continue

        if mode == SYMLINK_MODE:
            target = os.readlink(abspath) if present else None
            add(Entry(path=p, kind="symlink", present=present, tracked=True, target=target))
            continue

        # a regular file
        if not present:
            if sparse:
                data = _index_blob(root, record.sha) or b""
                contents[p] = data
                add(Entry(path=p, kind="file", present=False, tracked=True,
                          executable=mode == "100755", content_sha=_sha256_bytes(data)))
            else:
                add(Entry(path=p, kind="deleted", present=False, tracked=True,
                          executable=mode == "100755"))
            continue

        max_size = scope_cfg.get("max_size")
        if max_size is not None and os.stat(abspath).st_size > max_size:
            # measured before reading: a huge file is refused, not paid for
            add(Entry(path=p, kind="file", present=True, tracked=True,
                      executable=mode == "100755"))
            dispositions[p] = "ingestion_refused"
            refusal_reasons[p] = "over_size"
            continue

        data, read_refusal = _read_bytes(abspath)
        if data is None:
            add(Entry(path=p, kind="file", present=True, tracked=True,
                      executable=mode == "100755"))
            refusal_reasons[p] = read_refusal or "unreadable"
            dispositions[p] = "ingestion_refused"
            continue

        if data.startswith(LFS_POINTER_HEADER):
            oid, size, malformed = None, None, False
            for line in data.decode("utf-8", "replace").splitlines():
                if line.startswith("oid sha256:"):
                    oid = line.split(":", 1)[1].strip() or None
                elif line.startswith("size "):
                    try:
                        size = int(line.split(" ", 1)[1])
                    except (ValueError, IndexError):
                        malformed = True
            if oid is None or size is None:
                malformed = True
            add(Entry(path=p, kind="file", present=True, tracked=True,
                      executable=mode == "100755",
                      content_sha=_sha256_bytes(data),
                      lfs_oid=oid, lfs_size=size))
            lfs_state[p] = "lfs_pointer_malformed" if malformed else "lfs_content_absent"
            continue

        contents[p] = data
        add(Entry(path=p, kind="file", present=True, tracked=True,
                  executable=mode == "100755", content_sha=_sha256_bytes(data)))

    # --- untracked files inside the boundary (ignored is outside it)
    for p in sorted(untracked_paths):
        abspath = os.path.join(root, p)
        if os.path.islink(abspath):
            add(Entry(path=p, kind="symlink", present=True, tracked=False,
                      target=os.readlink(abspath)))
            continue
        if not os.path.isfile(abspath):
            continue
        max_size = scope_cfg.get("max_size")
        if max_size is not None and os.stat(abspath).st_size > max_size:
            add(Entry(path=p, kind="file", present=True, tracked=False))
            dispositions[p] = "ingestion_refused"
            refusal_reasons[p] = "over_size"
            continue
        data, read_refusal = _read_bytes(abspath)
        if data is None:
            add(Entry(path=p, kind="file", present=True, tracked=False))
            refusal_reasons[p] = read_refusal or "unreadable"
            dispositions[p] = "ingestion_refused"
            continue
        if data.startswith(LFS_POINTER_HEADER):
            add(Entry(path=p, kind="file", present=True, tracked=False,
                      content_sha=_sha256_bytes(data), lfs_oid=None, lfs_size=None))
            lfs_state[p] = "lfs_pointer_malformed"
            continue
        contents[p] = data
        add(Entry(path=p, kind="file", present=True, tracked=False,
                  executable=os.access(abspath, os.X_OK),
                  content_sha=_sha256_bytes(data)))

    # --- content identities and their locations
    occurrences: dict[str, list[str]] = {}
    for p, data in contents.items():
        occurrences.setdefault(f"{HASH_ALGORITHM}:{_sha256_bytes(data)}", []).append(p)

    # --- symlink dispositions
    root_prefix = os.path.realpath(root) + os.sep
    for entry in [e for e in entries if e.kind == "symlink"]:
        if entry.target is None:
            dispositions[entry.path] = "ingestion_refused"
            refusal_reasons[entry.path] = "unreadable"
            continue
        resolved = os.path.realpath(
            os.path.join(os.path.dirname(os.path.join(root, entry.path)), entry.target)
        )
        if not resolved.startswith(root_prefix):
            dispositions[entry.path] = "ingestion_refused"
            refusal_reasons[entry.path] = "symlink_target_outside_subject"
            continue
        rel = os.path.relpath(resolved, os.path.realpath(root)).replace(os.sep, "/")
        if rel in ignored_paths or _ignore_source(root, rel) is not None:
            dispositions[entry.path] = "ingestion_refused"
            refusal_reasons[entry.path] = "symlink_target_outside_subject"
            continue
        if not os.path.exists(resolved):
            dispositions[entry.path] = "ingestion_refused"
            refusal_reasons[entry.path] = "symlink_dangling"
            continue
        if os.path.isdir(resolved):
            dispositions[entry.path] = "ingestion_refused"
            refusal_reasons[entry.path] = "symlink_target_not_file"
            continue
        target_entry = next((e for e in entries if e.path == rel and e.kind == "file"), None)
        if target_entry is None or target_entry.content_sha is None:
            dispositions[entry.path] = "ingestion_refused"
            refusal_reasons[entry.path] = "unreadable"
            continue
        identity = f"{HASH_ALGORITHM}:{target_entry.content_sha}"
        locations = occurrences.setdefault(identity, [])
        if entry.path not in locations:
            locations.append(entry.path)
        dispositions[entry.path] = "content_occurrence"

    # --- regular files: one final state each, under the written precedence
    ctx = {
        "root": root,
        "scope": scope_cfg,
        "status": status,
        "unmerged": unmerged,
        "ignored": ignored_paths,
        "lfs": lfs_state,
        "parsers": set(engine_cfg["parsers"]),
    }
    for entry in entries:
        if entry.kind not in {"file", "deleted"}:
            continue
        if entry.path in dispositions:
            continue                                   # already refused while reading
        state, reason = _final_state(entry, ctx)
        dispositions[entry.path] = state
        if reason:
            refusal_reasons[entry.path] = reason
        if state == "rule_excluded":
            pattern, matched_on = _match(entry.path, scope_cfg[reason])
            entry_classification = {
                "label": reason,                       # generated | vendored
                "source": "scope_rule",
                "pattern": pattern,
                "matched_on": matched_on,
            }
            object.__setattr__(entry, "classification", entry_classification)

    # --- final states are a view of dispositions for regular files, never a second
    #     source of truth
    final_states = {e.path: dispositions[e.path] for e in entries
                    if e.kind in {"file", "deleted"} and e.path in dispositions}

    # --- counts, by layer
    commit_files = sum(1 for m in head.values() if m in FILE_MODES)
    commit_symlinks = sum(1 for m in head.values() if m == SYMLINK_MODE)
    commit_gitlinks = sum(1 for m in head.values() if m == GITLINK_MODE)

    present_files = sum(1 for e in entries if e.kind == "file" and e.present)
    deleted_tracked = sum(1 for e in entries if e.kind == "deleted")
    untracked_in_boundary = sum(1 for e in entries if not e.tracked)

    subject_denominator = present_files + deleted_tracked
    state_counts = {state: 0 for state in PRECEDENCE}
    for state in final_states.values():
        state_counts[state] = state_counts.get(state, 0) + 1

    after_ingestion = subject_denominator - state_counts["ingestion_refused"]
    analysis_denominator = (state_counts["eligible"] + state_counts["analysis_ineligible"])

    counts = {
        "commit": {"files": commit_files, "symlinks": commit_symlinks,
                   "gitlinks": commit_gitlinks},
        "snapshot": {"files": present_files,
                     "symlinks": sum(1 for e in entries if e.kind == "symlink" and e.present),
                     "gitlinks": sum(1 for e in entries if e.kind == "gitlink"),
                     "deleted_tracked": deleted_tracked,
                     "untracked_in_boundary": untracked_in_boundary,
                     "ignored": len(ignored_paths)},
        "subject": {"denominator": subject_denominator},
        "ingestion": {"denominator": after_ingestion,
                      "refused": state_counts["ingestion_refused"]},
        "rule_excluded": {"count": state_counts["rule_excluded"]},
        "analysis": {"denominator": analysis_denominator,
                     "eligible": state_counts["eligible"],
                     "ineligible": state_counts["analysis_ineligible"]},
        "states": {"denominator": subject_denominator,
                   "eligible": state_counts["eligible"],
                   "ingestion_refused": state_counts["ingestion_refused"],
                   "rule_excluded": state_counts["rule_excluded"],
                   "analysis_ineligible": state_counts["analysis_ineligible"]},
    }

    # --- the two subject hashes
    subject_fields = [SCHEMA_VERSION, HASH_ALGORITHM]
    for entry in sorted(entries, key=lambda e: e.path.encode("utf-8", "surrogateescape")):
        identity = (entry.content_sha or entry.target or entry.gitlink_sha or "absent")
        subject_fields += [entry.kind, entry.path, identity,
                           "x" if entry.executable else "-"]
        if entry.lfs_oid or entry.lfs_size is not None:
            subject_fields += ["lfs", entry.lfs_oid or "-",
                               str(entry.lfs_size) if entry.lfs_size is not None else "-"]

    state_fields = [SCHEMA_VERSION, HASH_ALGORITHM, "sparse" if sparse else "full"]
    for entry in sorted(entries, key=lambda e: e.path.encode("utf-8", "surrogateescape")):
        code = status.get(entry.path, "  ")
        sub = submodules.get(entry.path, {})
        state_fields += [
            entry.path,
            "present" if entry.present else "absent",
            code.replace(" ", "_"),
            "init" if sub.get("initialised") else ("uninit" if sub else "-"),
            "dirty" if sub.get("dirty") else "-",
            "lfs-absent" if entry.lfs_oid else "-",
        ]
    state_fields.append("|".join(sorted(f"{k}={v}" for k, v in status.items())))

    return Manifest(
        root=root,
        source_kind=source_kind,
        head=head_sha or "unborn",
        subject_hash=_digest(subject_fields),
        snapshot_state_hash=_digest(state_fields),
        scope_hash=_digest([SCHEMA_VERSION, json.dumps(scope_cfg, sort_keys=True, ensure_ascii=False)]),
        analyser_digest=_digest([SCHEMA_VERSION, json.dumps(engine_cfg, sort_keys=True, ensure_ascii=False)]),
        sparse=sparse,
        external_sources=_external_sources(root, ignored_paths),
        entries=entries,
        occurrences={k: sorted(v) for k, v in occurrences.items()},
        dispositions=dispositions,
        final_states=final_states,
        refusal_reasons=refusal_reasons,
        warnings=warnings,
        submodule_boundary_claims_refused=any(
            s.get("dirty") or not s.get("initialised") for s in submodules.values()
        ),
        provenance={
            "index_state": "|".join(sorted(f"{k}={v}" for k, v in status.items())),
            "conflict_stages": conflicted,
        },
        counts=counts,
    )


def _final_state(entry: Entry, ctx: dict) -> tuple[str, str | None]:
    """One state, by precedence: ingestion refusal, rule exclusion, analysis
    refusal, eligible. State is read once, before this runs."""
    path = entry.path
    root = ctx["root"]
    scope = ctx["scope"]

    # 1. ingestion refusal
    if entry.kind == "deleted":
        return "ingestion_refused", "deleted"
    if path in ctx["lfs"]:
        # the declared size is not the size of what was read, so the size limit
        # never applies to a pointer whose content is absent
        return "ingestion_refused", ctx["lfs"][path]
    if path in ctx["unmerged"]:
        return "ingestion_refused", "conflicted_unresolved"
    # 2. rule exclusion
    for label in ("generated", "vendored"):
        if _match(path, scope[label]) is not None:
            return "rule_excluded", label

    # 3. eligibility for analysis. This layer never runs a parser, so the honest
    #    statement is that the file is a candidate, not that it was analysed.
    if PurePosixPath(path).suffix.lower() not in ctx["parsers"]:
        return "analysis_ineligible", "no_parser"
    data, _ = _read_bytes(os.path.join(root, path))
    if data and b"\0" in data:
        return "analysis_ineligible", "binary_not_text"

    return "eligible", None


def _external_sources(root: str, ignored_paths: set[str]) -> dict:
    sources: dict[str, dict] = {}

    attribution = _ignore_sources(root, sorted(ignored_paths))

    def resolve(src: str) -> str:
        # git reports the source as it was configured: relative to the tree or absolute
        return os.path.realpath(src if os.path.isabs(src) else os.path.join(root, src))

    used = {resolve(src) for src in attribution.values() if src}

    info = os.path.join(root, ".git", "info", "exclude")
    info_bytes, _ = _read_bytes(info)
    sources["info_exclude"] = {
        "hash": _sha256_bytes(info_bytes) if info_bytes is not None else None,
        "affected": os.path.realpath(info) in used,
    }

    # --exclude-standard honours core.excludesFile from the repository's own config.
    # It is not closed by the environment isolation, so it is recorded when it acts:
    # that describes what happened instead of pretending the boundary ignored it.
    configured = _git_text(root, "config", "--get", "core.excludesFile", check=False).strip()
    if configured:
        path = configured if os.path.isabs(configured) else os.path.join(root, configured)
        data, _ = _read_bytes(path)
        sources["core_excludes_file"] = {
            "hash": _sha256_bytes(data) if data is not None else None,
            "affected": os.path.realpath(path) in used,
        }

    global_ignore = os.environ.get("GIT_CONFIG_GLOBAL")
    if not global_ignore or global_ignore == os.devnull:
        candidate = os.path.join(os.path.expanduser("~"), ".config", "git", "ignore")
        global_ignore = candidate if os.path.exists(candidate) else None
    if global_ignore and os.path.exists(global_ignore):
        data, _ = _read_bytes(global_ignore)
        sources["global_ignore"] = {
            "hash": _sha256_bytes(data or b""),
            # reported so the choice is visible, and false because the boundary
            # never consults it
            "affected": False,
        }

    attrs, _ = _read_bytes(os.path.join(root, ".gitattributes"))
    sources["gitattributes"] = {
        "hash": _sha256_bytes(attrs) if attrs is not None else None,
        "affected": False,   # this slice classifies by user scope rule only
    }
    return sources
