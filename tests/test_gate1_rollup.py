"""Gate 1 six-state rollup: the failing fixture.

Nothing here is production code. These tests hold the invariants of the rollup map
(GATE1-ROLLUP.md) and must fail until ``blackbox.gate1_rollup`` exists.

    pytest tests/test_gate1_rollup.py -q

The rollup is a presentation layer over two inputs and stores nothing:

    rollup(manifest, analysis=None) -> Rollup

    .states            dict[str, int]  the six counts
    .by_path           dict[path, str] one six-state per regular file
    .reasons           dict[path, str] the manifest refusal reason, where there is one
    .pending           bool            True while no analysis run has filled Analysed
    .equation_complete bool            False while pending, True once Analysed is filled
    .subject_denominator int           copied from the manifest, never recomputed here

Two classifications are the owner's to settle and are written here as the map
proposes them: a deleted tracked file lands in Skipped, and a binary file lands in
Counted Only. Each is one word in ``SIX_STATES`` below, so flipping the decision
flips the test with it.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
from pathlib import Path

import pytest

from blackbox.input_manifest import build_manifest  # noqa: E402
from blackbox.gate1_rollup import rollup  # noqa: E402  (must fail first)

SIX_STATES = ("Analysed", "Counted Only", "Unsupported", "Skipped", "Failed", "Excluded")


# --- git fixtures, same shape as the input-contract fixture -------------------

def git(repo: Path, *args: str) -> str:
    env = dict(os.environ)
    env.update({
        "GIT_AUTHOR_NAME": "fixture", "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
        "GIT_COMMITTER_NAME": "fixture", "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
        "GIT_AUTHOR_DATE": "2026-01-01T00:00:00+00:00",
        "GIT_COMMITTER_DATE": "2026-01-01T00:00:00+00:00",
        "HOME": str(repo.parent), "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
    })
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True,
                          text=True, env=env, check=True).stdout


def new_repo(tmp_path: Path, name: str = "repo") -> Path:
    repo = tmp_path / name
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.name", "fixture")
    git(repo, "config", "user.email", "fixture@example.invalid")
    return repo


def write(repo: Path, rel: str, text: str) -> Path:
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def commit(repo: Path, message: str = "fixture") -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD").strip()


def mixed_repo(tmp_path: Path) -> Path:
    """Five regular files: two sources, a .gitignore, a generated file, a big binary.

    Same tree as the worked example in the rollup map, so the numbers in that
    document and the numbers here are the same numbers.
    """
    repo = new_repo(tmp_path)
    write(repo, "a.py", "def a():\n    return 1\n")
    write(repo, "pkg/b.py", "def b():\n    return 2\n")
    write(repo, ".gitignore", "*.log\n")
    write(repo, "gen/out.py", "def g():\n    return 8\n")
    write(repo, "big.bin", "x" * 4096)
    commit(repo)
    return repo


def manifest_of(repo: Path, **kwargs):
    return build_manifest(repo, scope={"rules": {"generated": ["gen/*"]},
                                       "max_size": 1024}, **kwargs)


# --- 1. the equation closes ------------------------------------------------

def test_six_states_sum_to_the_subject_denominator(tmp_path: Path):
    m = manifest_of(mixed_repo(tmp_path))
    r = rollup(m, analysis={"a.py": "analysed", "pkg/b.py": "analysed"})
    assert set(r.states) == set(SIX_STATES), "the view has six states and no others"
    assert sum(r.states.values()) == m.counts["subject"]["denominator"] == 5
    assert len(r.by_path) == 5


# --- 2. exclusivity --------------------------------------------------------

def test_no_file_is_in_two_states(tmp_path: Path):
    m = manifest_of(mixed_repo(tmp_path))
    r = rollup(m)
    counted = {state: 0 for state in SIX_STATES}
    for state in r.by_path.values():
        counted[state] = counted.get(state, 0) + 1
    assert counted == r.states


# --- 3. every state that is not Analysed carries its reason ----------------

def test_every_non_analysed_file_carries_a_reason(tmp_path: Path):
    m = manifest_of(mixed_repo(tmp_path))
    r = rollup(m)
    for path, state in r.by_path.items():
        if state == "Analysed":
            continue
        assert path in r.reasons, f"{path} is {state} with no reason"


# --- 4. an unmapped reason fails instead of dropping the row ---------------

def test_unmapped_reason_fails_the_rollup(tmp_path: Path):
    m = manifest_of(mixed_repo(tmp_path))
    # a manifest that grew a reason the map does not know must not lose a file
    m.final_states["a.py"] = "ingestion_refused"
    m.refusal_reasons["a.py"] = "some_new_reason_nobody_mapped"
    with pytest.raises(Exception) as err:
        rollup(m)
    assert "some_new_reason_nobody_mapped" in str(err.value)


# --- 5. pending is visible before the analysis run -------------------------

def test_analysed_is_pending_without_an_analysis_run(tmp_path: Path):
    m = manifest_of(mixed_repo(tmp_path))
    r = rollup(m)
    assert r.pending is True
    assert r.equation_complete is False
    assert r.states["Analysed"] == 0, "the manifest never ran a parser"
    assert r.states["Excluded"] == 1
    assert r.states["Skipped"] == 1
    assert r.states["Unsupported"] == 1
    assert r.states["Counted Only"] == 0
    assert r.states["Failed"] == 0
    assert r.pending_count == 2, "the two eligible files wait for the analysis run"


def test_analysis_run_fills_analysed_and_completes_the_equation(tmp_path: Path):
    m = manifest_of(mixed_repo(tmp_path))
    analysis = {"a.py": "analysed", "pkg/b.py": "analysed"}
    r = rollup(m, analysis=analysis)
    assert r.states["Analysed"] == 2
    assert r.pending is False
    assert r.equation_complete is True
    assert sum(r.states.values()) == 5


# --- 6. symlinks and gitlinks are not in the six ---------------------------

def test_symlinks_and_gitlinks_are_outside_the_six(tmp_path: Path):
    repo = mixed_repo(tmp_path)
    (repo / "link.py").symlink_to("a.py")
    commit(repo, "symlink")
    m = manifest_of(repo)
    r = rollup(m, analysis={"a.py": "analysed", "pkg/b.py": "analysed"})
    assert "link.py" not in r.by_path, "a symlink has its own denominator"
    assert sum(r.states.values()) == m.counts["subject"]["denominator"] == 5


# --- 7. the two owner decisions, written where they will be flipped --------

def test_deleted_tracked_lands_in_skipped(tmp_path: Path):
    repo = mixed_repo(tmp_path)
    (repo / "pkg/b.py").unlink()
    m = manifest_of(repo)
    r = rollup(m)
    assert r.by_path["pkg/b.py"] == "Skipped", (
        "proposed: absent, not out of scope. Flipping this to Excluded is one word "
        "in the map and one word here."
    )
    assert r.reasons["pkg/b.py"] == "deleted"


def test_binary_file_lands_in_counted_only(tmp_path: Path):
    # A file with a parser for its extension and binary content: this is the only
    # shape that reaches binary_not_text, because an extension with no parser is
    # refused as no_parser first and lands in Unsupported instead.
    repo = new_repo(tmp_path)
    write(repo, "weird.py", "abc\0def")
    write(repo, "blob.bin", "abc\0def")
    commit(repo)
    m = build_manifest(repo)
    r = rollup(m)
    assert r.by_path["weird.py"] == "Counted Only", (
        "proposed: read as bytes and counted, only text analysis is impossible"
    )
    assert r.reasons["weird.py"] == "binary_not_text"
    assert r.by_path["blob.bin"] == "Unsupported", (
        "no parser for the extension, so the binary check is never reached"
    )
    assert r.reasons["blob.bin"] == "no_parser"
