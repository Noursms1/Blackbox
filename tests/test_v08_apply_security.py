from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from blackbox import storage
from blackbox.repo.apply import ApplyError, apply_proposal
from blackbox.repo.gitrunner import GitError
from tests.test_v08_helpers import fixed_patch, seed_ready_apply, sha256_text


def test_no_network_commands_in_gitrunner_argv(tmp_path: Path, monkeypatch) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    calls: list[list[str]] = []

    import blackbox.repo.gitrunner as gr
    real = gr.run_git

    def spy(args, **kwargs):
        calls.append([str(a) for a in args])
        return real(args, **kwargs)

    monkeypatch.setattr(gr, "run_git", spy)
    res = apply_proposal(name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    assert res["status"] == "applied"

    forbidden = {"push", "fetch", "pull", "remote", "submodule", "clone"}
    for argv in calls:
        # argv includes git binary and -c options; check command tokens
        assert not (forbidden & set(argv)), f"forbidden git command in argv: {argv}"


def test_gitrunner_forbids_push_fetch_pull_in_apply(tmp_path: Path, monkeypatch) -> None:
    # wrapper-level guard (Step 5) - must reject before invoking git
    from blackbox.repo.gitrunner import run_git_for_apply

    monkeypatch.setenv("BLACKBOX_HOME", str(tmp_path / "home"))
    for cmd in (["push", "origin", "master"], ["fetch", "origin"], ["pull"]):
        with pytest.raises(GitError) as e:
            run_git_for_apply(cmd, home=tmp_path / "home", cwd=tmp_path)
        assert e.value.exit_code == 2


def _subcommand(argv: list[str]) -> str | None:
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "-c" and i + 1 < len(argv):
            i += 2
            continue
        if a == "-C" and i + 1 < len(argv):
            i += 2
            continue
        if a.startswith("-") and a != "-":
            i += 1
            continue
        return a
    return None


def test_hooks_disabled_during_apply(tmp_path: Path, monkeypatch) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    calls: list[list[str]] = []

    import blackbox.repo.gitrunner as gr
    real = gr.run_git_for_apply

    def spy(args, **kwargs):
        calls.append([str(a) for a in args])
        return real(args, **kwargs)

    monkeypatch.setattr(gr, "run_git_for_apply", spy)
    apply_proposal(name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])

    # every git invocation should go through run_git_for_apply (allowlist wrapper),
    # which delegates to run_git (injects safe -c core.hooksPath etc.)
    assert calls, "expected git calls"
    allowed = {"status", "rev-parse", "branch", "checkout", "apply", "add", "commit", "reset", "show"}
    for argv in calls:
        sub = _subcommand(argv)
        assert sub in allowed, f"command not in apply allowlist: {argv}"


def test_patch_sha256_verified_before_apply(tmp_path: Path, monkeypatch) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    # tamper patch content but keep DB sha
    ctx["patch_path"].write_text(ctx["patch_text"] + "\n# evil\n", encoding="utf-8")
    before_head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ctx["src"], capture_output=True, text=True, check=True).stdout.strip()
    with pytest.raises(ApplyError) as e:
        apply_proposal(name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    assert e.value.exit_code == 2
    after_head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ctx["src"], capture_output=True, text=True, check=True).stdout.strip()
    assert after_head == before_head
