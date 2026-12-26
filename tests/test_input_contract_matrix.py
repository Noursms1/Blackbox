"""Input contract matrix: the failing fixture.

Nothing here is production code. This module is the matrix from the input-contract
spec written as tests that must fail until ``blackbox.input_manifest`` exists, and
must pass only when the contract it describes is implemented.

Run it before writing any implementation:

    pytest tests/test_input_contract_matrix.py -q

Every test errors with ModuleNotFoundError until the module lands. That is the
point: the fixture goes red first, the implementation turns it green, and a
baseline row is written only after it is green.

Scope of this contract: the manifest knows inputs, content identity and locations.
It does not produce findings and it does not count call sites; those belong to the
analysis layer, and the finding-merge rule for a symlink is tested there.

The names below are provisional and chosen to match the spec's vocabulary. They
are pinned here so the tests can be written first; rename them and the tests move
with them.

CONTRACT
--------
``build_manifest(path, *, scope=None, engine=None) -> Manifest``

Manifest
  .schema_version        str   the version of this contract, "input-manifest/2" today.
                               It is recorded in the report as schema_version, and a
                               comparison refuses a record that carries none or another.
  .head                  str   the commit the snapshot came from, or "unborn" when
                               the tree has no first commit. The number travels in
                               the record rather than being inferred from it.
  .subject_hash          str   input identity and content
  .snapshot_state_hash   str   presence, index and dirty state
  .scope_hash            str   analysis scope (exclusion rules, config)
  .analyser_digest       str   engine, grammars, rule packs, and the parser list the
                               eligibility judgement uses
  .sparse                bool  a sparse checkout is in effect
  .external_sources      dict[str, {"hash": str | None, "affected": bool}]
                               "info_exclude", "core_excludes_file", "global_ignore",
                               "gitattributes". affected says whether the source
                               actually moved or classified anything, because the
                               file existing is not the same as the file acting.
                               global_ignore is always false: the boundary never
                               consults it. core_excludes_file is true when it acted,
                               because --exclude-standard honours the repository's
                               own setting and the boundary describes Git rather than
                               inventing one beside it.
  .entries               list[Entry]  every entry inside the boundary
  .occurrences           dict[str, list[str]]  content identity -> locations
  .dispositions          dict[path, str]  every entry, all types:
                               eligible, ingestion_refused, rule_excluded,
                               analysis_ineligible, content_occurrence, resolved,
                               absent
  .final_states          dict[path, str]  regular files only (present and deleted
                               tracked): eligible, ingestion_refused, rule_excluded,
                               analysis_ineligible. Eligibility is what the manifest
                               can state; it never ran a parser, so "analysed" is not
                               a fact this layer has and parser_failed cannot occur.
  .refusal_reasons       dict[path, str]
  .warnings              list[str]
  .submodule_boundary_claims_refused  bool
  .provenance            dict  at least: index_state, conflict_stages
  .counts                dict
        commit:        files, symlinks, gitlinks
        snapshot:      files, symlinks, gitlinks, deleted_tracked,
                       untracked_in_boundary, ignored
        subject:       denominator (present + deleted tracked)
        ingestion:     denominator (subject minus ingestion refusal), refused
        rule_excluded: count
        analysis:      denominator (eligible + analysis_ineligible: the candidates
                       handed to the analyser), eligible, ineligible
        states:        denominator, eligible, ingestion_refused, rule_excluded,
                       analysis_ineligible

Entry
  .path             str   posix, relative to the tree root
  .kind             str   file | symlink | gitlink | deleted
  .present          bool
  .tracked          bool
  .executable       bool
  .content_sha      str | None   the file's content hash; None when the content was
                                 not read, which is a different fact from the
                                 identity of absent content
  .target           str | None   symlink target
  .gitlink_sha      str | None
  .lfs_oid          str | None
  .lfs_size         int | None
  .classification   dict | None  {"label", "source": scope_rule | marker |
                                 gitattributes | heuristic, "pattern",
                                 "matched_on": path | name}

Count definitions, written once
  counts.snapshot.files        regular files present inside the boundary,
                               regardless of analysis scope and of final state
  counts.snapshot.deleted_tracked   its own number, never folded into files
  counts.subject.denominator   counts.snapshot.files + counts.snapshot.deleted_tracked
  counts.ingestion.denominator counts.subject.denominator - ingestion_refused
  counts.analysis.denominator  eligible + analysis_ineligible, never the subject
                               denominator minus rule-excluded

scope keys used here: rules={"generated": [...], "vendored": [...]},
  max_size=int, follow_symlinks=bool
engine keys used here: {"engine", "grammars", "rule_packs", "parsers"}
"""

from __future__ import annotations

import hashlib
import os
import subprocess
from contextlib import contextmanager
from pathlib import Path

import pytest

from blackbox.input_manifest import InputContractError, build_manifest  # noqa: E402


# --- git fixture helpers -----------------------------------------------------

def git(repo: Path, *args: str) -> str:
    env = dict(os.environ)
    env.update({
        "GIT_AUTHOR_NAME": "fixture",
        "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
        "GIT_COMMITTER_NAME": "fixture",
        "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
        "GIT_AUTHOR_DATE": "2026-01-01T00:00:00+00:00",
        "GIT_COMMITTER_DATE": "2026-01-01T00:00:00+00:00",
        "HOME": str(repo.parent),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
    })
    out = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True, text=True, env=env, check=True,
    )
    return out.stdout


def new_repo(tmp_path: Path, name: str = "repo") -> Path:
    repo = tmp_path / name
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.name", "fixture")
    git(repo, "config", "user.email", "fixture@example.invalid")
    return repo


def write(repo: Path, rel: str, text: str, mode: int | None = None) -> Path:
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    if mode is not None:
        p.chmod(mode)
    return p


def commit(repo: Path, message: str = "fixture") -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD").strip()


def base_repo(tmp_path: Path) -> Path:
    """A clean tree: two source files and a .gitignore. Three regular files."""
    repo = new_repo(tmp_path)
    write(repo, "a.py", "def a():\n    return 1\n")
    write(repo, "pkg/b.py", "def b():\n    return 2\n")
    write(repo, ".gitignore", "*.log\nbuild/\n")
    commit(repo)
    return repo


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


@contextmanager
def ambient_git_env(home: Path, global_ignore: Path | None = None):
    """Stand in for the machine the tests run on, not the fixture."""
    saved = {k: os.environ.get(k) for k in ("HOME", "GIT_CONFIG_GLOBAL")}
    os.environ["HOME"] = str(home)
    if global_ignore is not None:
        os.environ["GIT_CONFIG_GLOBAL"] = str(global_ignore)
    try:
        yield
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


# --- 1-2. index state is provenance, working-tree content is the subject -----

def test_staged_and_unstaged_same_content_share_subject_hash(tmp_path: Path):
    repo = base_repo(tmp_path)
    write(repo, "a.py", "def a():\n    return 42\n")
    unstaged = build_manifest(repo)

    git(repo, "add", "a.py")
    staged = build_manifest(repo)

    assert staged.subject_hash == unstaged.subject_hash, (
        "index state is provenance, not subject content"
    )
    assert staged.snapshot_state_hash != unstaged.snapshot_state_hash, (
        "the index state difference has to be visible in the state hash"
    )


def test_working_tree_content_is_the_subject(tmp_path: Path):
    repo = base_repo(tmp_path)
    clean = build_manifest(repo)
    write(repo, "a.py", "def a():\n    return 43\n")
    dirty = build_manifest(repo)
    assert dirty.subject_hash != clean.subject_hash
    assert dirty.counts["snapshot"]["files"] == clean.counts["snapshot"]["files"]


# --- 3. a deleted tracked file is an entry with its own state ----------------

def test_deleted_tracked_file_changes_identity_and_subtracts_present(tmp_path: Path):
    repo = base_repo(tmp_path)
    clean = build_manifest(repo)
    (repo / "pkg/b.py").unlink()
    after = build_manifest(repo)

    assert after.subject_hash != clean.subject_hash
    entry = next(e for e in after.entries if e.path == "pkg/b.py")
    assert entry.present is False
    assert entry.kind == "deleted"
    assert after.counts["commit"]["files"] == clean.counts["commit"]["files"] == 3
    assert after.counts["snapshot"]["deleted_tracked"] == 1
    assert after.counts["snapshot"]["files"] == clean.counts["snapshot"]["files"] - 1
    assert after.counts["states"]["denominator"] == (
        after.counts["snapshot"]["files"] + after.counts["snapshot"]["deleted_tracked"]
    )
    assert "pkg/b.py" in after.final_states, "a deleted file still has a final state"
    assert after.counts["subject"]["denominator"] == clean.counts["subject"]["denominator"], (
        "what should have been seen is unchanged by a deletion"
    )
    assert after.counts["analysis"]["denominator"] == clean.counts["analysis"]["denominator"] - 1, (
        "what reached the analyser dropped by exactly one"
    )


# --- 4-5. untracked and ignored ---------------------------------------------

def test_untracked_inside_boundary_outside_scope(tmp_path: Path):
    repo = base_repo(tmp_path)
    clean = build_manifest(repo)
    write(repo, "new.py", "def n():\n    return 3\n")
    after = build_manifest(repo, scope={"rules": {"generated": ["new.py"]}})

    assert after.subject_hash != clean.subject_hash, "it entered the boundary"
    assert after.counts["snapshot"]["files"] == clean.counts["snapshot"]["files"] + 1
    assert after.counts["snapshot"]["untracked_in_boundary"] == 1
    assert after.counts["subject"]["denominator"] == clean.counts["subject"]["denominator"] + 1
    assert after.counts["analysis"]["denominator"] == clean.counts["analysis"]["denominator"], (
        "an out-of-scope file must not enter the analysis denominator"
    )
    assert after.final_states["new.py"] == "rule_excluded"


def test_ignored_file_changes_only_the_ignored_count(tmp_path: Path):
    repo = base_repo(tmp_path)
    clean = build_manifest(repo)
    write(repo, "debug.log", "noise\n")
    after = build_manifest(repo)

    assert after.subject_hash == clean.subject_hash
    assert after.counts["snapshot"]["ignored"] == clean.counts["snapshot"]["ignored"] + 1
    assert after.counts["snapshot"]["files"] == clean.counts["snapshot"]["files"]
    assert "debug.log" not in after.dispositions


# --- 6. an external ignore source that acted is recorded --------------------

def test_external_ignore_source_is_recorded_only_when_it_acts(tmp_path: Path):
    repo = base_repo(tmp_path)
    clean = build_manifest(repo)

    write(repo, "hidden.py", "def h():\n    return 4\n")
    info = repo / ".git" / "info" / "exclude"
    info.parent.mkdir(parents=True, exist_ok=True)
    info.write_text("hidden.py\n", encoding="utf-8")

    after = build_manifest(repo)
    assert after.subject_hash == clean.subject_hash, "the file left the boundary"
    assert after.counts["snapshot"]["ignored"] == clean.counts["snapshot"]["ignored"] + 1
    source = after.external_sources["info_exclude"]
    assert source["hash"] is not None
    assert source["affected"] is True, (
        "the source that moved the file has to say it acted, not merely exist"
    )


# --- 7-9. submodules --------------------------------------------------------

def _with_submodule(tmp_path: Path, initialise: bool) -> Path:
    inner = new_repo(tmp_path, "inner")
    write(inner, "lib.py", "def l():\n    return 5\n")
    commit(inner)

    repo = base_repo(tmp_path)
    git(repo, "-c", "protocol.file.allow=always", "submodule", "add", "-q",
        str(inner), "vendor/inner")
    commit(repo, "add submodule")
    if not initialise:
        git(repo, "submodule", "deinit", "-q", "-f", "--all")
        import shutil
        shutil.rmtree(repo / "vendor" / "inner", ignore_errors=True)
    return repo


def test_initialised_submodule_is_a_gitlink_not_a_file(tmp_path: Path):
    repo = _with_submodule(tmp_path, initialise=True)
    m = build_manifest(repo)

    entry = next(e for e in m.entries if e.path == "vendor/inner")
    assert entry.kind == "gitlink"
    assert entry.gitlink_sha, "the gitlink sha is the identity of the entry"
    assert m.counts["commit"]["gitlinks"] == 1
    # a.py, pkg/b.py, .gitignore, .gitmodules. The submodule directory is not a file.
    assert m.counts["snapshot"]["files"] == 4
    assert m.dispositions["vendor/inner"] == "resolved"
    assert "vendor/inner" not in m.final_states, "final states are regular files only"


def test_submodule_content_change_moves_state_not_identity(tmp_path: Path):
    repo = _with_submodule(tmp_path, initialise=True)
    before = build_manifest(repo)
    write(repo, "vendor/inner/lib.py", "def l():\n    return 6\n")
    after = build_manifest(repo)

    assert after.subject_hash == before.subject_hash, "submodule content is outside the subject"
    assert after.snapshot_state_hash != before.snapshot_state_hash
    assert any("submodule" in w and "dirty" in w for w in after.warnings)
    assert after.submodule_boundary_claims_refused is True


def test_uninitialised_submodule_is_an_ingestion_refusal(tmp_path: Path):
    repo = _with_submodule(tmp_path, initialise=False)
    m = build_manifest(repo)
    assert m.dispositions.get("vendor/inner") == "ingestion_refused"
    assert m.refusal_reasons.get("vendor/inner") == "submodule_not_initialised"
    assert "vendor/inner" not in m.final_states, (
        "a gitlink disposition must not break the regular-file sum"
    )


# --- 10. LFS pointer --------------------------------------------------------

def test_lfs_pointer_keeps_identity_apart_from_absent_content(tmp_path: Path):
    repo = base_repo(tmp_path)
    oid = "0" * 64
    write(repo, "big.bin",
          f"version https://git-lfs.github.com/spec/v1\noid sha256:{oid}\nsize 1048576\n")
    commit(repo, "lfs pointer")

    pointer = ("version https://git-lfs.github.com/spec/v1\n"
               f"oid sha256:{oid}\nsize 1048576\n")
    m = build_manifest(repo)
    entry = next(e for e in m.entries if e.path == "big.bin")
    assert entry.lfs_oid == oid
    assert entry.lfs_size == 1048576
    assert entry.content_sha == sha(pointer), (
        "what is on disk is the pointer text, so its hash is the content hash; the "
        "oid and size carry the identity of the content that is absent"
    )
    write(repo, "big.bin", pointer.replace("size 1048576", "size 2097152"))
    assert build_manifest(repo).subject_hash != m.subject_hash, (
        "a changed pointer changes the subject identity"
    )
    assert m.dispositions["big.bin"] == "ingestion_refused"
    assert m.refusal_reasons["big.bin"] == "lfs_content_absent"


# --- 11-14. symlinks --------------------------------------------------------

def _symlink_repo(tmp_path: Path) -> Path:
    repo = base_repo(tmp_path)
    (repo / "link.py").symlink_to("a.py")
    commit(repo, "internal symlink")
    return repo


def test_internal_symlink_is_one_content_identity_with_two_locations(tmp_path: Path):
    repo = _symlink_repo(tmp_path)
    m = build_manifest(repo, scope={"follow_symlinks": True})

    identities = [k for k, v in m.occurrences.items() if "link.py" in v]
    assert len(identities) == 1, "one content, two locations, one identity"
    assert set(m.occurrences[identities[0]]) == {"link.py", "a.py"}
    assert m.dispositions["link.py"] == "content_occurrence"
    assert "link.py" not in m.final_states, (
        "a symlink disposition must not break the regular-file sum"
    )
    assert m.counts["snapshot"]["symlinks"] == 1
    assert m.counts["snapshot"]["files"] == 3


def test_symlink_follow_decision_does_not_touch_subject_hash(tmp_path: Path):
    repo = _symlink_repo(tmp_path)
    followed = build_manifest(repo, scope={"follow_symlinks": True})
    skipped = build_manifest(repo, scope={"follow_symlinks": False})
    assert followed.subject_hash == skipped.subject_hash
    assert followed.scope_hash != skipped.scope_hash


def test_symlink_to_ignored_target_is_refused(tmp_path: Path):
    repo = base_repo(tmp_path)
    write(repo, "debug.log", "noise\n")          # ignored, outside the boundary
    (repo / "to_log").symlink_to("debug.log")
    commit(repo, "symlink into ignored")

    m = build_manifest(repo, scope={"follow_symlinks": True})
    assert m.dispositions["to_log"] == "ingestion_refused"
    assert m.refusal_reasons["to_log"] == "symlink_target_outside_subject"


def test_symlink_pointing_outside_the_tree_is_refused(tmp_path: Path):
    repo = base_repo(tmp_path)
    outside = tmp_path / "outside.py"
    outside.write_text("def o():\n    return 9\n", encoding="utf-8")
    (repo / "escape.py").symlink_to(outside)
    commit(repo, "symlink out of the tree")

    m = build_manifest(repo, scope={"follow_symlinks": True})
    assert m.dispositions["escape.py"] == "ingestion_refused"
    assert m.refusal_reasons["escape.py"] == "symlink_target_outside_subject"


# --- 15. sparse checkout ----------------------------------------------------

def _sparse_repo(tmp_path: Path) -> Path:
    """Two directories, so a cone-mode sparse checkout can leave one out.

    Cone mode always keeps root-level files, so the absent file has to live in a
    directory that is not in the sparse set.
    """
    repo = new_repo(tmp_path)
    write(repo, "README.md", "fixture\n")
    write(repo, "pkg/a.py", "def a():\n    return 1\n")
    write(repo, "docs/b.py", "def b():\n    return 2\n")
    commit(repo)
    git(repo, "sparse-checkout", "init", "--cone")
    git(repo, "sparse-checkout", "set", "pkg")
    return repo


def test_sparse_checkout_claim_is_about_the_present_part(tmp_path: Path):
    repo = _sparse_repo(tmp_path)
    assert not (repo / "docs" / "b.py").exists(), "the fixture must actually be sparse"
    m = build_manifest(repo)
    assert m.counts["snapshot"]["files"] == 2
    assert m.counts["commit"]["files"] == 3
    assert m.sparse is True
    assert any("sparse" in w for w in m.warnings)


# --- 16. conflicted path ----------------------------------------------------

def test_conflicted_path_is_an_ingestion_refusal(tmp_path: Path):
    repo = base_repo(tmp_path)
    git(repo, "checkout", "-q", "-b", "side")
    write(repo, "a.py", "def a():\n    return 10\n")
    commit(repo, "side")
    git(repo, "checkout", "-q", "main")
    write(repo, "a.py", "def a():\n    return 20\n")
    commit(repo, "main")
    subprocess.run(["git", "-C", str(repo), "merge", "side"],
                   capture_output=True, text=True)

    m = build_manifest(repo)
    assert m.final_states["a.py"] == "ingestion_refused"
    assert m.refusal_reasons["a.py"] == "conflicted_unresolved"
    assert len(m.provenance["conflict_stages"]["a.py"]) == 3, (
        "the three index stages are separate provenance"
    )


# --- 17-19. precedence ------------------------------------------------------

def test_file_qualifying_for_all_three_layers_is_an_ingestion_refusal(tmp_path: Path):
    repo = base_repo(tmp_path)
    write(repo, "gen/blob.bin", "x" * 4096)
    commit(repo, "generated binary")

    m = build_manifest(repo, scope={
        "rules": {"generated": ["gen/*"]},
        "max_size": 1024,
    })
    assert m.final_states["gen/blob.bin"] == "ingestion_refused", (
        "precedence starts at ingestion, so over_size wins over the rule exclusion"
    )
    assert m.refusal_reasons["gen/blob.bin"] == "over_size"


def test_unreadable_file_is_never_called_rule_excluded(tmp_path: Path):
    repo = base_repo(tmp_path)
    write(repo, "secret.py", "def s():\n    return 7\n")
    commit(repo)
    (repo / "secret.py").chmod(0o000)
    try:
        m = build_manifest(repo, scope={"rules": {"generated": ["secret.py"]}})
    finally:
        (repo / "secret.py").chmod(0o644)
    if os.geteuid() == 0:
        pytest.skip("root can read anything; run this case as a normal user")
    assert m.final_states["secret.py"] == "ingestion_refused"
    assert m.refusal_reasons["secret.py"] == "permission_denied", (
        "a permission failure is named as one, not folded into a general unreadable, "
        "and it still beats the exclusion rule"
    )


def test_rule_excluded_file_is_never_called_analysis_refused(tmp_path: Path):
    repo = base_repo(tmp_path)
    write(repo, "gen/out.xyz", "not a language we parse\n")
    commit(repo, "generated, unparseable")

    m = build_manifest(repo, scope={"rules": {"generated": ["gen/*"]}})
    assert m.final_states["gen/out.xyz"] == "rule_excluded", (
        "it has no parser as well, and rule exclusion comes before analysis refusal"
    )
    assert m.refusal_reasons.get("gen/out.xyz") in (None, "generated")


# --- 20-21. scope and analyser digests --------------------------------------

def test_scope_rule_change_does_not_touch_subject_hash(tmp_path: Path):
    repo = base_repo(tmp_path)
    write(repo, "gen/out.py", "def g():\n    return 8\n")
    commit(repo, "generated source")

    wide = build_manifest(repo, scope={"rules": {"generated": []}})
    narrow = build_manifest(repo, scope={"rules": {"generated": ["gen/*"]}})
    assert wide.subject_hash == narrow.subject_hash
    assert wide.scope_hash != narrow.scope_hash


def test_engine_change_moves_analyser_digest_only(tmp_path: Path):
    repo = base_repo(tmp_path)
    old = build_manifest(repo, engine={"engine": "0.8.6", "grammars": {"py": "1"},
                                       "rule_packs": {"default": "1"}})
    new = build_manifest(repo, engine={"engine": "0.9.0", "grammars": {"py": "1"},
                                       "rule_packs": {"default": "1"}})
    assert old.subject_hash == new.subject_hash
    assert old.analyser_digest != new.analyser_digest


# --- 22-23. the sum invariants ----------------------------------------------

def test_final_states_sum_to_the_regular_file_denominator(tmp_path: Path):
    repo = base_repo(tmp_path)
    write(repo, "gen/out.py", "def g():\n    return 8\n")
    write(repo, "big.bin", "x" * 4096)
    write(repo, "debug.log", "noise\n")
    (repo / "link.py").symlink_to("a.py")
    commit(repo, "mixed tree")

    m = build_manifest(repo, scope={"rules": {"generated": ["gen/*"]},
                                    "max_size": 1024})
    files = m.counts["snapshot"]["files"]
    deleted = m.counts["snapshot"]["deleted_tracked"]
    assert files == 5, "a.py, pkg/b.py, .gitignore, gen/out.py, big.bin; link.py is a symlink"
    assert len(m.final_states) == files + deleted, (
        "every regular file, present or deleted tracked, has exactly one final state"
    )
    states = m.counts["states"]
    assert states["denominator"] == files + deleted
    assert (states["eligible"] + states["ingestion_refused"]
            + states["rule_excluded"] + states["analysis_ineligible"]
            ) == states["denominator"], "no file counted twice and none missing"
    assert m.counts["subject"]["denominator"] == files + deleted
    assert m.counts["ingestion"]["denominator"] == (
        states["denominator"] - states["ingestion_refused"]
    ), "after ingestion is what could be read"
    assert m.counts["analysis"]["denominator"] == (
        states["eligible"] + states["analysis_ineligible"]
    ), "the analysis denominator is what actually reached the analyser"
    assert m.counts["rule_excluded"]["count"] == states["rule_excluded"]
    assert m.final_states == {e.path: m.dispositions[e.path]
                              for e in m.entries if e.kind in {"file", "deleted"}}, (
        "final states are a view of dispositions, not a second source of truth"
    )
    assert "debug.log" not in m.dispositions, "ignored files are outside the boundary"
    assert "link.py" not in m.final_states


def test_sparse_checkout_moves_state_not_subject(tmp_path: Path):
    repo = new_repo(tmp_path)
    write(repo, "README.md", "fixture\n")
    write(repo, "pkg/a.py", "def a():\n    return 1\n")
    write(repo, "docs/b.py", "def b():\n    return 2\n")
    commit(repo)
    full = build_manifest(repo)

    git(repo, "sparse-checkout", "init", "--cone")
    git(repo, "sparse-checkout", "set", "pkg")
    sparse = build_manifest(repo)

    assert full.counts["snapshot"]["files"] != sparse.counts["snapshot"]["files"]
    assert full.subject_hash == sparse.subject_hash, (
        "presence is state, not content: the same commit in a sparse checkout is the "
        "same subject identity"
    )
    assert full.snapshot_state_hash != sparse.snapshot_state_hash, (
        "the two denominators must be visible in the state hash, or one subject hash "
        "would carry two different claims"
    )


# --- 24. isolation from the machine the tests run on ------------------------

def test_ambient_global_ignore_cannot_move_files(tmp_path: Path):
    repo = base_repo(tmp_path)
    clean = build_manifest(repo)

    home = tmp_path / "home"
    (home / ".config" / "git").mkdir(parents=True)
    global_ignore = home / ".config" / "git" / "ignore"
    global_ignore.write_text("a.py\n", encoding="utf-8")
    # A real global config pointing at that ignore file. Pointing GIT_CONFIG_GLOBAL
    # at the ignore file itself is not a config and git refuses to start on it, so
    # the fixture would prove nothing about an ambient ignore.
    global_config = home / ".config" / "git" / "config"
    global_config.write_text(
        f"[core]\n\texcludesFile = {global_ignore}\n", encoding="utf-8"
    )

    with ambient_git_env(home, global_config):
        m = build_manifest(repo)

    assert m.subject_hash == clean.subject_hash, (
        "a global ignore on the machine running the tests must not move a file out "
        "of the boundary behind the report's back"
    )
    assert m.counts["snapshot"]["files"] == clean.counts["snapshot"]["files"] == 3, (
        "the three files are still present; the ambient ignore moved nothing"
    )
    source = m.external_sources.get("global_ignore")
    if source is not None:
        assert source["affected"] is False, (
            "if the source is reported at all, it has to say it did not act"
        )


# --- 25. the denominators are layers, not one subtraction -------------------

def test_denominator_layers_move_independently(tmp_path: Path):
    repo = base_repo(tmp_path)
    clean = build_manifest(repo)
    assert clean.counts["subject"]["denominator"] == 3
    assert clean.counts["analysis"]["denominator"] == 3

    (repo / "pkg/b.py").unlink()
    after_delete = build_manifest(repo)
    assert after_delete.counts["subject"]["denominator"] == 3
    assert after_delete.counts["analysis"]["denominator"] == 2

    over_dir = tmp_path / "over"
    over_dir.mkdir()
    over_repo = new_repo(over_dir)
    write(over_repo, "small.py", "x = 1\n")
    write(over_repo, "big.py", "y = " + "1" * 2000 + "\n")
    commit(over_repo)
    over = build_manifest(over_repo, scope={"max_size": 1000})
    assert over.counts["subject"]["denominator"] == 2
    assert over.counts["analysis"]["denominator"] == 1, (
        "an over-size file leaves the subject denominator alone and drops the "
        "analysis denominator"
    )

    write(over_repo, "gen/out.py", "def g():\n    return 1\n")
    ruled = build_manifest(over_repo, scope={"max_size": 1000,
                                            "rules": {"generated": ["gen/*"]}})
    assert ruled.counts["subject"]["denominator"] == 3
    assert ruled.counts["analysis"]["denominator"] == 1, (
        "an untracked file excluded by a rule raises the subject denominator and "
        "leaves the analysis denominator alone"
    )


# --- 26-30. what are we standing on ----------------------------------------

def test_plain_directory_is_read_under_the_directory_contract(tmp_path: Path):
    """This was a refusal, and the owner ruled that the refusal removes the tool.

    A plain directory is not a small working tree - it has no tracked, ignored or
    deleted state - so it is read under a second contract rather than as an exception
    to this one. `tests/test_v165_directory_source.py` holds that contract.
    """
    plain = tmp_path / "plain"
    plain.mkdir()
    (plain / "a.py").write_text("x = 1\n", encoding="utf-8")
    manifest = build_manifest(plain)
    assert manifest.source_kind == "directory"
    assert manifest.counts["source_kind"] == "directory"
    assert manifest.counts["subject"]["denominator"] == 1


def test_bare_repository_is_a_named_refusal(tmp_path: Path):
    bare = tmp_path / "bare"
    subprocess.run(["git", "init", "--bare", "-q", str(bare)], check=True,
                   capture_output=True)
    with pytest.raises(InputContractError) as err:
        build_manifest(bare)
    assert err.value.code == "unsupported_source_kind"
    assert "bare" in err.value.detail


def test_git_directory_is_a_named_refusal(tmp_path: Path):
    repo = base_repo(tmp_path)
    with pytest.raises(InputContractError) as err:
        build_manifest(repo / ".git")
    assert err.value.code == "unsupported_source_kind"


def test_subdirectory_of_a_working_tree_reads_under_the_directory_contract(tmp_path: Path):
    """It was a refusal. The owner ruled that a source that is not the root of a
    working tree is read under the second contract, and a subdirectory is exactly
    that. `tests/test_v165_directory_source.py` holds the cost: an ignored directory
    inside the subtree is read in full and counted."""
    repo = base_repo(tmp_path)
    manifest = build_manifest(repo / "pkg")
    assert manifest.source_kind == "directory"
    assert manifest.counts["source_kind"] == "directory"
    assert any("inside the working tree at" in warning for warning in manifest.warnings)


def test_repo_without_a_first_commit_is_a_known_kind(tmp_path: Path):
    repo = new_repo(tmp_path)
    write(repo, "a.py", "x = 1\n")
    m = build_manifest(repo)
    assert m.source_kind == "working_tree"
    assert m.counts["commit"]["files"] == 0
    assert m.counts["subject"]["denominator"] == 1
    assert m.head == "unborn"


# --- 31-32. classification evidence ----------------------------------------

def test_classification_records_the_rule_that_matched(tmp_path: Path):
    repo = base_repo(tmp_path)
    write(repo, "gen/out.py", "def g():\n    return 8\n")
    commit(repo)
    m = build_manifest(repo, scope={"rules": {"generated": ["gen/*"]}})
    entry = next(e for e in m.entries if e.path == "gen/out.py")
    assert m.final_states["gen/out.py"] == "rule_excluded"
    assert entry.classification == {"label": "generated", "source": "scope_rule",
                                    "pattern": "gen/*", "matched_on": "path"}, (
        "a user scope rule records the rule, the pattern and what it matched"
    )


def test_pattern_negation_is_refused_by_name(tmp_path: Path):
    repo = base_repo(tmp_path)
    with pytest.raises(InputContractError) as err:
        build_manifest(repo, scope={"rules": {"generated": ["!pkg/b.py"]}})
    assert err.value.code == "unsupported_pattern_negation", (
        "fnmatch must not quietly treat a negation as an ordinary character"
    )


# --- 33-36. the named refusals that were missing ---------------------------

def test_dangling_symlink_is_named(tmp_path: Path):
    repo = base_repo(tmp_path)
    (repo / "gone.py").symlink_to("missing.py")
    commit(repo)
    m = build_manifest(repo)
    assert m.dispositions["gone.py"] == "ingestion_refused"
    assert m.refusal_reasons["gone.py"] == "symlink_dangling"


def test_symlink_to_a_directory_is_named(tmp_path: Path):
    repo = base_repo(tmp_path)
    (repo / "pkgdir").symlink_to("pkg")
    commit(repo)
    m = build_manifest(repo)
    assert m.dispositions["pkgdir"] == "ingestion_refused"
    assert m.refusal_reasons["pkgdir"] == "symlink_target_not_file"


def test_malformed_lfs_pointer_is_named(tmp_path: Path):
    repo = base_repo(tmp_path)
    write(repo, "half.bin", "version https://git-lfs.github.com/spec/v1\nsize 1024\n")
    commit(repo)
    m = build_manifest(repo)
    assert m.refusal_reasons["half.bin"] == "lfs_pointer_malformed"


def test_lfs_declared_size_over_the_limit_is_not_over_size(tmp_path: Path):
    repo = base_repo(tmp_path)
    oid = "1" * 64
    write(repo, "huge.bin",
          f"version https://git-lfs.github.com/spec/v1\noid sha256:{oid}\nsize 104857600\n")
    commit(repo)
    m = build_manifest(repo, scope={"max_size": 1024})
    assert m.final_states["huge.bin"] == "ingestion_refused"
    assert m.refusal_reasons["huge.bin"] == "lfs_content_absent", (
        "the declared size is not the size of what was read"
    )


# --- 37-41. what the identity must carry, and where the boundary comes from ---

def test_head_is_recorded_in_the_identity(tmp_path: Path):
    repo = base_repo(tmp_path)
    m = build_manifest(repo)
    assert m.head == git(repo, "rev-parse", "HEAD").strip(), (
        "a report saying snapshot from commit X carries the number in the record"
    )


def test_core_excludes_file_is_recorded_when_it_acts(tmp_path: Path):
    repo = base_repo(tmp_path)
    clean = build_manifest(repo)

    excludes = tmp_path / "excludes"
    excludes.write_text("hidden.py\n", encoding="utf-8")
    git(repo, "config", "core.excludesFile", str(excludes))
    write(repo, "hidden.py", "def h():\n    return 4\n")

    after = build_manifest(repo)
    assert after.subject_hash == clean.subject_hash, "the file left the boundary"
    source = after.external_sources["core_excludes_file"]
    assert source["hash"] is not None
    assert source["affected"] is True, (
        "the repository's own exclude file moved a file, so it is named as a source "
        "that acted rather than hidden behind tree rules"
    )


def test_parser_list_is_in_the_analyser_digest(tmp_path: Path):
    repo = base_repo(tmp_path)
    narrow = build_manifest(repo, engine={"engine": "0.8.6", "grammars": {},
                                          "rule_packs": {}, "parsers": [".py"]})
    wide = build_manifest(repo, engine={"engine": "0.8.6", "grammars": {},
                                        "rule_packs": {}, "parsers": [".py", ".md"]})
    assert narrow.subject_hash == wide.subject_hash
    assert narrow.analyser_digest != wide.analyser_digest, (
        "changing which extensions count as parseable changes eligibility, so it "
        "has to move the analyser digest"
    )


def test_over_size_is_decided_without_reading_the_file(tmp_path: Path):
    repo = base_repo(tmp_path)
    write(repo, "huge.py", "y = " + "1" * 5000 + "\n")
    commit(repo)
    m = build_manifest(repo, scope={"max_size": 1000})
    entry = next(e for e in m.entries if e.path == "huge.py")
    assert m.final_states["huge.py"] == "ingestion_refused"
    assert m.refusal_reasons["huge.py"] == "over_size"
    assert entry.content_sha is None, "the size is measured by stat before reading"


def test_eligibility_is_not_an_analysis_claim(tmp_path: Path):
    repo = base_repo(tmp_path)
    m = build_manifest(repo)
    assert m.final_states["a.py"] == "eligible"
    assert "analysed" not in set(m.final_states.values()), (
        "the manifest never ran a parser, so it cannot report analysis"
    )
    assert m.counts["analysis"]["denominator"] == (
        m.counts["analysis"]["eligible"] + m.counts["analysis"]["ineligible"]
    )
