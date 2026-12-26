from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import patch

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
    res = apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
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


def test_apply_uses_allowlist_and_disables_hooks(tmp_path: Path, monkeypatch) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    wrapper_calls: list[list[str]] = []
    popen_cmds: list[list[str]] = []

    import blackbox.repo.gitrunner as gr

    real_wrapper = gr.run_git_for_apply

    def wrapper_spy(args, **kwargs):
        wrapper_calls.append([str(a) for a in args])
        return real_wrapper(args, **kwargs)

    monkeypatch.setattr(gr, "run_git_for_apply", wrapper_spy)

    # Spy on Popen to see the final command (includes base safe configs injected by run_git)
    real_popen = subprocess.Popen

    def popen_spy(*args, **kwargs):
        if args and isinstance(args[0], list):
            popen_cmds.append(list(args[0]))
        return real_popen(*args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", popen_spy)

    apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])

    # allowlist: every command through the wrapper must be an allowed subcommand
    assert wrapper_calls, "expected wrapper git calls"
    allowed = {"status", "rev-parse", "branch", "checkout", "apply", "add", "commit", "reset", "show"}
    for argv in wrapper_calls:
        sub = _subcommand(argv)
        assert sub in allowed, f"command not in apply allowlist: {argv}"

    # hooks: Popen final command must carry -c core.hooksPath= (and core.symlinks=false)
    assert popen_cmds, "expected Popen invocations"
    hooks_seen = False
    symlinks_seen = False
    for cmd in popen_cmds:
        if "-c" in cmd and any("core.hooksPath" in a for a in cmd):
            hooks_seen = True
        if any("core.symlinks=false" in a for a in cmd):
            symlinks_seen = True
    assert hooks_seen, "no Popen command carried -c core.hooksPath= (hooks not disabled)"
    assert symlinks_seen, "no Popen command carried core.symlinks=false"


def test_run_git_for_apply_delegates_to_run_git(tmp_path: Path, monkeypatch) -> None:
    # run_git_for_apply must delegate to run_git with the same args
    from blackbox.repo.gitrunner import run_git_for_apply

    calls: list[list[str]] = []

    import blackbox.repo.gitrunner as gr

    def spy(args, **kwargs):
        calls.append([str(a) for a in args])
        return gr.GitResult(args=args, returncode=0, stdout="", stderr="", duration_ms=0)

    monkeypatch.setattr(gr, "run_git", spy)
    run_git_for_apply(["status", "--porcelain"], home=tmp_path, cwd=tmp_path)

    assert calls, "run_git was not called by run_git_for_apply"
    assert calls[0] == ["status", "--porcelain"], f"args not passed through: {calls[0]}"


def test_patch_sha256_verified_before_apply(tmp_path: Path, monkeypatch) -> None:
    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    # tamper patch content but keep DB sha
    ctx["patch_path"].write_text(ctx["patch_text"] + "\n# evil\n", encoding="utf-8")
    before_head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ctx["src"], capture_output=True, text=True, check=True).stdout.strip()
    with pytest.raises(ApplyError) as e:
        apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    assert e.value.exit_code == 2
    after_head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ctx["src"], capture_output=True, text=True, check=True).stdout.strip()
    assert after_head == before_head
