from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

SAFE_GIT_CONFIGS: list[tuple[str, str]] = [
    ("core.hooksPath", ""),  # placeholder replaced at runtime
    ("core.symlinks", "false"),
    ("filter.lfs.smudge", ""),
    ("filter.lfs.required", "false"),
    ("core.fsmonitor", "false"),
    ("core.autocrlf", "false"),
    ("protocol.ext.allow", "never"),
    ("protocol.allow", "user"),
]

#: A full object id, and only that. A revision that is not 40 hexadecimal
#: characters is refused where an object id is required, because the value is
#: passed to git as an argument: a stored or supplied "sha" of any other shape is
#: either a name this layer did not resolve or an option in disguise.
FULL_SHA = re.compile(r"\A[0-9a-f]{40}\Z")

URL_SECRET_RE = re.compile(r"(https?://)([^@\s/]+)@")
# also redact user:token@ in general
URL_CRED_RE = re.compile(r"(?P<scheme>[a-zA-Z][a-zA-Z0-9+.-]*://)(?P<cred>[^/\s@]+)@")


#: The only ambient variables a local git read may see. Everything else is
#: dropped rather than inherited, so the environment cannot redirect the read.
ALLOWED_ENV: tuple[str, ...] = (
    "PATH",
    "HOME",
    "TMPDIR",
    "TMP",
    "TEMP",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "USER",
    "LOGNAME",
    "SYSTEMROOT",
    "COMSPEC",
    "WINDIR",
)


class GitError(RuntimeError):
    def __init__(self, message: str, *, exit_code: int = 5, stderr: str = ""):
        super().__init__(message)
        self.exit_code = exit_code
        self.stderr = stderr


@dataclass
class GitResult:
    args: list[str]
    returncode: int
    stdout: str
    stderr: str
    duration_ms: int


def require_full_sha(value: str, what: str) -> str:
    """Return the value if it is a full object id, and refuse it otherwise.

    A partial clone, a tampered row or a typo can hand this layer a "commit" that
    is really a ref, a short id or an option. Each of those either resolves to
    something the caller did not name or is read by git as an argument, so the
    check is on the shape and it happens before the value reaches a command line.
    """

    text = str(value or "").strip()
    if not FULL_SHA.match(text):
        raise GitError(
            f"{what} must be a full 40-character object id, not {text[:20]!r}",
            exit_code=2,
        )
    return text


def redact_url(text: str) -> str:
    if not text:
        return text
    # redact credentials in URLs
    def repl(m: re.Match[str]) -> str:
        return m.group("scheme") + "***@"

    return URL_CRED_RE.sub(repl, text)


def redact_text(text: str) -> str:
    # Redact URLs with creds and common token patterns.
    text = redact_url(text)
    # Basic token-like patterns (avoid leaking env tokens)
    token = os.environ.get("BLACKBOX_GIT_TOKEN")
    if token:
        text = text.replace(token, "[REDACTED]")
    return text


def ensure_empty_hooks(home: Path) -> Path:
    hooks = home / "empty-hooks"
    hooks.mkdir(parents=True, exist_ok=True)
    # ensure it's empty (best-effort; do not delete arbitrary files outside)
    return hooks


def _git_executable() -> str:
    git = shutil.which("git")
    if not git:
        raise GitError("git was not found in PATH. Install git to use 'blackbox repo ...'.", exit_code=1)
    return git


def _safe_base_args(home: Path, *, allow_file_protocol: bool = False) -> list[str]:
    hooks = ensure_empty_hooks(home)
    # `--no-replace-objects` comes first: a replace ref in the tree under analysis
    # would otherwise make git answer with content the commit does not contain,
    # and every read below is a claim about that content.
    args = [_git_executable(), "--no-replace-objects"]
    for k, v in SAFE_GIT_CONFIGS:
        if k == "core.hooksPath":
            v = str(hooks)
        args.extend(["-c", f"{k}={v}"])
    # protocol safety: only allow safe protocols for this invocation
    allow = "https:ssh"
    if allow_file_protocol:
        allow = "https:ssh:file"
    # We pass env GIT_ALLOW_PROTOCOL too; keep -c protocol.allow=user as contract requires.
    return args, allow


def _log_result(home: Path, result: GitResult) -> None:
    try:
        logs = home / "workspaces"
        # logs are per-workspace; but runner may not know workspace. Also store a global log.
        global_logs = home / "logs"
        global_logs.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        name = f"git-{ts}.log"
        content = (
            f"args: {redact_text(' '.join(result.args))}\n"
            f"returncode: {result.returncode}\n"
            f"duration_ms: {result.duration_ms}\n"
            f"--- stdout ---\n{redact_text(result.stdout)}\n"
            f"--- stderr ---\n{redact_text(result.stderr)}\n"
        )
        (global_logs / name).write_text(content, encoding="utf-8")
    except Exception:
        pass


def run_git(
    args: Sequence[str],
    *,
    cwd: Path | None = None,
    timeout: int = 600,
    home: Path,
    allow_file_protocol: bool = False,
    extra_env: dict[str, str] | None = None,
    log_dir: Path | None = None,
    input_text: str | None = None,
) -> GitResult:
    """Run git. `input_text` is fed on stdin and is never written to a file or a log.

    It exists for one caller: a patch materialised from a secret-bearing file is applied
    with `git apply -`, because a patch on disk is an artefact that gets copied, and this
    one carries a value that must not be copied.
    """
    if timeout <= 0:
        raise GitError("git timeout must be > 0", exit_code=2)
    base, allow_proto = _safe_base_args(home, allow_file_protocol=allow_file_protocol)
    cmd = base + [str(a) for a in args]

    # An allowlist, not a copy. `os.environ.copy()` handed git whatever the
    # caller happened to have set, and several of those variables redirect a read
    # rather than a connection: GIT_DIR, GIT_WORK_TREE, GIT_OBJECT_DIRECTORY,
    # GIT_ALTERNATE_OBJECT_DIRECTORIES, GIT_COMMON_DIR, GIT_INDEX_FILE,
    # GIT_SHALLOW_FILE and GIT_CONFIG_COUNT can each make git answer about a
    # different object store than the tree this manifest is meant to bound, and
    # GIT_SSH_COMMAND, GIT_ASKPASS, SSH_ASKPASS and the proxy variables hand the
    # call to something outside the process. Only what a local read needs passes.
    env = {name: os.environ[name] for name in ALLOWED_ENV if name in os.environ}
    env.setdefault("PATH", "/usr/bin:/bin")
    # The runner's own home, not the caller's: git reads a user config, an
    # exclude file and a hooks path from it, and none of those belong to the tree
    # being described.
    env["HOME"] = str(home)
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_ALLOW_PROTOCOL"] = allow_proto
    # Prevent git from reading system/global config that could re-enable hooks or helpers.
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    # A partial clone fetches a missing object on demand, and that fetch is an
    # outbound connection the caller did not ask for. Reading a tree is a local
    # operation: an object that is not here is reported as missing, not fetched.
    env["GIT_NO_LAZY_FETCH"] = "1"
    # Not setdefault: an inherited value would have won, and a global config is
    # one of the ways a read describes something other than the tree it names.
    # The allowlist above already keeps the variable from arriving; this makes the
    # pin explicit for a caller that passes it through `extra_env`.
    env["GIT_CONFIG_GLOBAL"] = os.devnull
    # Never pass token through argv; for https token we use GIT_ASKPASS helper if needed.
    if extra_env:
        for k, v in extra_env.items():
            env[k] = v

    start = datetime.now(timezone.utc)
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(cwd) if cwd else None,
            stdin=subprocess.PIPE if input_text is not None else None,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            shell=False,
            start_new_session=True,
        )
        try:
            stdout, stderr = proc.communicate(input=input_text, timeout=timeout)
            returncode = proc.returncode
        except subprocess.TimeoutExpired:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except ProcessLookupError:
                pass
            stdout, stderr = proc.communicate()
            returncode = 124

        duration_ms = int((datetime.now(timezone.utc) - start).total_seconds() * 1000)
        result = GitResult(
            args=[redact_text(x) for x in cmd],
            returncode=returncode,
            stdout=stdout or "",
            stderr=stderr or "",
            duration_ms=duration_ms,
        )

        if returncode == 124:
            _log_result(home, result)
            if log_dir:
                _log_to_dir(log_dir, result)
            raise GitError(
                f"git command timed out after {timeout}s: "
                f"{redact_text(' '.join(str(a) for a in args[:2]))}",
                exit_code=5,
                stderr=_tail(result.stderr),
            )
    except FileNotFoundError as exc:
        raise GitError(
            "git was not found in PATH. Install git to use 'blackbox repo ...'.",
            exit_code=1,
        ) from exc

    _log_result(home, result)
    if log_dir:
        _log_to_dir(log_dir, result)

    if result.returncode != 0:
        msg = _tail(result.stderr) or _tail(result.stdout) or f"git exited with code {result.returncode}"
        raise GitError(
            f"git failed (exit {result.returncode}): {redact_text(msg)}",
            exit_code=5,
            stderr=_tail(result.stderr),
        )
    return result


_APPLY_ALLOWLIST_COMMANDS = {
    "status", "rev-parse", "branch", "checkout", "apply",
    "add", "commit", "reset", "show",
}
_APPLY_FORBIDDEN_COMMANDS = {
    "push", "fetch", "pull", "remote", "clean", "rebase",
    "merge", "submodule", "clone",
}
_APPLY_FORBIDDEN_CHECKOUT_ARGS = {"--"}  # checkout -- . is forbidden


def _find_subcommand(args: Sequence[str]) -> str | None:
    """Find the first non-option git subcommand in args."""
    i = 0
    while i < len(args):
        a = args[i]
        if a.startswith("-") and a != "-":
            # skip option and possibly its value
            if a == "-c" and i + 1 < len(args):
                i += 2
                continue
            if a == "-C" and i + 1 < len(args):
                i += 2
                continue
            i += 1
            continue
        return a
    return None


def run_git_for_apply(
    args: Sequence[str],
    *,
    cwd: Path | None = None,
    timeout: int = 600,
    home: Path,
    allow_file_protocol: bool = False,
    extra_env: dict[str, str] | None = None,
    log_dir: Path | None = None,
    input_text: str | None = None,
) -> GitResult:
    """Wrapper around run_git for the v0.8 apply path.

    Validates the git subcommand against the apply allowlist (§H) BEFORE
    delegating to run_git. Forbidden commands raise GitError(exit_code=2)
    without invoking git.
    """
    sub = _find_subcommand([str(a) for a in args])
    if sub is None:
        raise GitError("No git subcommand found", exit_code=2)
    if sub in _APPLY_FORBIDDEN_COMMANDS:
        raise GitError(f"Forbidden git command in apply path: {sub}", exit_code=2)
    if sub not in _APPLY_ALLOWLIST_COMMANDS:
        raise GitError(f"Git command not in apply allowlist: {sub}", exit_code=2)

    # Additional argument-level guards
    if sub == "checkout":
        for a in args:
            if str(a) in _APPLY_FORBIDDEN_CHECKOUT_ARGS:
                raise GitError("checkout -- pathspec is forbidden in apply path", exit_code=2)

    if sub == "reset":
        # reset --hard only allowed; no --hard-less reset
        has_hard = any(str(a) == "--hard" for a in args)
        if not has_hard:
            raise GitError("Only 'reset --hard' is allowed in apply path", exit_code=2)

    return run_git(
        args,
        cwd=cwd,
        timeout=timeout,
        home=home,
        allow_file_protocol=allow_file_protocol,
        extra_env=extra_env,
        log_dir=log_dir,
        input_text=input_text,
    )


def _tail(text: str, lines: int = 20) -> str:
    text = redact_text(text or "").strip()
    if not text:
        return ""
    parts = text.splitlines()
    return "\n".join(parts[-lines:])


def _log_to_dir(log_dir: Path, result: GitResult) -> None:
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        name = f"git-{ts}.log"
        content = (
            f"args: {redact_text(' '.join(result.args))}\n"
            f"returncode: {result.returncode}\n"
            f"duration_ms: {result.duration_ms}\n"
            f"--- stdout ---\n{redact_text(result.stdout)}\n"
            f"--- stderr ---\n{redact_text(result.stderr)}\n"
        )
        (log_dir / name).write_text(content, encoding="utf-8")
    except Exception:
        pass
