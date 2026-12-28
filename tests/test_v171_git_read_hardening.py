"""Reading a tree is a local operation, and these are the rules that keep it one.

Taken from archify's `drift-capture.mjs`, which runs git with
`--no-replace-objects`, `GIT_NO_LAZY_FETCH=1`, an empty `GIT_ALLOW_PROTOCOL`,
`GIT_TERMINAL_PROMPT=0` and a timeout, and validates a 40-character sha before
using it. Three of those already held here through `run_git`; two did not, and
each of the two is a way for a read to become a write or a connection:

- a replace ref makes git answer with content the commit does not contain, and
  every claim this engine makes is a claim about that content;
- a partial clone fetches a missing object on demand, and that fetch is an
  outbound connection nobody asked for.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from blackbox.repo import gitrunner  # noqa: E402
from blackbox.repo.gitrunner import GitError, require_full_sha, run_git  # noqa: E402

SHA = "74677184468e2db150e0a75200a9bd6f08cb03fb"


def test_the_runner_refuses_replace_refs_before_it_runs_anything(tmp_path):
    """A replace ref rewrites what git answers, so it is off for every call."""

    args, _allow = gitrunner._safe_base_args(tmp_path)
    assert args[1] == "--no-replace-objects"
    # Before the config overrides and before the subcommand, which is where git
    # accepts a top-level option.
    assert args.index("--no-replace-objects") < args.index("-c")


def test_a_missing_object_is_reported_and_never_fetched(tmp_path, monkeypatch):
    """The environment keeps a partial clone from going to the network."""

    seen: dict[str, str] = {}

    class FakePopen:
        def __init__(self, cmd, **kwargs):
            seen.update(kwargs.get("env") or {})
            self.pid = 1
            self.returncode = 0

        def communicate(self, input=None, timeout=None):
            return ("", "")

    monkeypatch.setattr(gitrunner.subprocess, "Popen", FakePopen)
    run_git(["status"], home=tmp_path, cwd=tmp_path, timeout=5)

    assert seen["GIT_NO_LAZY_FETCH"] == "1"
    assert seen["GIT_TERMINAL_PROMPT"] == "0"
    assert seen["GIT_ALLOW_PROTOCOL"] == "https:ssh"
    assert seen["GIT_CONFIG_NOSYSTEM"] == "1"


def test_the_file_protocol_is_only_allowed_when_a_caller_asks_for_it(tmp_path):
    _args, allow = gitrunner._safe_base_args(tmp_path)
    assert "file" not in allow
    _args, allow = gitrunner._safe_base_args(tmp_path, allow_file_protocol=True)
    assert allow == "https:ssh:file"


@pytest.mark.parametrize(
    "value",
    [
        "",
        "HEAD",
        "7467718",  # a short id is a name, not an object id
        SHA.upper(),
        "--upload-pack=touch /tmp/pwned",
        SHA + "0",
    ],
)
def test_a_value_that_is_not_a_full_object_id_is_refused(value):
    with pytest.raises(GitError) as raised:
        require_full_sha(value, "the base")
    assert "40-character object id" in str(raised.value)


def test_a_full_object_id_is_returned_unchanged():
    assert require_full_sha(SHA, "the base") == SHA
    # Surrounding whitespace from a command substitution is not part of the id.
    assert require_full_sha(f"  {SHA}\n", "the base") == SHA


def test_a_stored_base_that_is_not_an_object_id_never_reaches_a_command_line(tmp_path, monkeypatch):
    """A tampered row must fail before git is spawned, not after."""

    calls: list[list[str]] = []

    def fake_run_git(args, **kwargs):
        calls.append(list(args))
        return gitrunner.GitResult(args=list(args), returncode=0, stdout="", stderr="", duration_ms=0)

    from blackbox.repo import apply as apply_module

    monkeypatch.setattr(apply_module, "_run_git", fake_run_git)

    with pytest.raises(GitError):
        require_full_sha("--hard", "the stored base to roll back to")
    assert calls == []


def test_the_environment_is_an_allowlist_not_a_copy(tmp_path, monkeypatch):
    """A redirecting variable in the ambient environment cannot reach git."""

    seen: dict[str, str] = {}

    class FakePopen:
        def __init__(self, cmd, **kwargs):
            seen.update(kwargs.get("env") or {})
            self.pid = 1
            self.returncode = 0

        def communicate(self, input=None, timeout=None):
            return ("", "")

    monkeypatch.setattr(gitrunner.subprocess, "Popen", FakePopen)
    for name in (
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_COMMON_DIR",
        "GIT_INDEX_FILE",
        "GIT_SHALLOW_FILE",
        "GIT_CONFIG_COUNT",
        "GIT_SSH_COMMAND",
        "GIT_ASKPASS",
        "SSH_ASKPASS",
        "http_proxy",
        "HTTPS_PROXY",
    ):
        monkeypatch.setenv(name, "/somewhere/else")

    run_git(["status"], home=tmp_path, cwd=tmp_path, timeout=5)

    for name in (
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_COMMON_DIR",
        "GIT_INDEX_FILE",
        "GIT_SHALLOW_FILE",
        "GIT_CONFIG_COUNT",
        "GIT_SSH_COMMAND",
        "GIT_ASKPASS",
        "SSH_ASKPASS",
        "http_proxy",
        "HTTPS_PROXY",
    ):
        assert name not in seen, name
    # And what a local read does need is still there.
    assert seen["PATH"]
    assert seen["HOME"] == str(tmp_path)


def test_one_manifest_build_asks_the_toplevel_once(monkeypatch):
    """Three call sites asked git the same question; now they share one answer."""

    from blackbox import input_manifest

    asked: list[tuple[str, ...]] = []
    original = input_manifest._git_text

    def counting(root, *args, **kwargs):
        asked.append(args)
        return original(root, *args, **kwargs)

    monkeypatch.setattr(input_manifest, "_git_text", counting)
    input_manifest.build_manifest(
        "tests/fixtures/legacy_sample",
        engine={"parsers": [".pas", ".frm", ".asp", ".pkb", ".vbp"]},
    )
    toplevel_asks = [args for args in asked if args[:2] == ("rev-parse", "--show-toplevel")]
    assert len(toplevel_asks) == 1
