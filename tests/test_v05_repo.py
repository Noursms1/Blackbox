from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from blackbox import storage
from tests.repo_helpers import commit_file, init_origin, make_zip, make_zip_slip


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "legacy_sample"


def run_bb(args: list[str], *, home: Path, cwd: Path | None = None, input_text: str | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["BLACKBOX_HOME"] = str(home)
    # keep git from reading user config
    env.setdefault("GIT_CONFIG_GLOBAL", os.devnull)
    env.setdefault("GIT_CONFIG_NOSYSTEM", "1")
    return subprocess.run(
        [sys.executable, "-m", "blackbox", *args],
        cwd=str(cwd or ROOT),
        text=True,
        capture_output=True,
        env=env,
        input=input_text,
    )


def test_t1_migration_v3_creates_repo_tables(tmp_path: Path) -> None:
    db = tmp_path / "bb.db"
    conn = storage.open_db(db)
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        assert "repo_snapshots" in tables
        assert "precheck_findings" in tables
        cols = {r[1] for r in conn.execute("PRAGMA table_info(projects)").fetchall()}
        assert {"source_type", "source_ref", "authorized_by", "authorized_at", "license_detected", "workspace_path", "removed_at"} <= cols
        scan_cols = {r[1] for r in conn.execute("PRAGMA table_info(scans)").fetchall()}
        assert "commit_sha" in scan_cols
    finally:
        conn.close()


def test_t2_migration_v3_idempotent(tmp_path: Path) -> None:
    db = tmp_path / "bb.db"
    conn = storage.open_db(db)
    conn.close()
    conn2 = storage.open_db(db)
    try:
        version = conn2.execute("SELECT MAX(version) FROM schema_version").fetchone()[0]
        # v0.8.7 adds migration v6 (the shape identity on update_items), v7 (the
        # workspace layer above the engine), v8 (the approval record), v9 (the evidence
        # a proposal carries), v10 (the patch a verification was of), v11 (the renderer
        # that wrote a proposal's replacement) and v12/v13 (the intent: the replacement
        # kind and the source identity the patch is materialised from), v15 (the
        # tree commit, dirty state, manifest and engine commit a scan row carries) and
        # v16 (the register that gives a hidden value its number per engagement);
        # the assertion names the highest version the tree has, so a new migration has
        # to change it on purpose.
        assert version == 16
    finally:
        conn2.close()


def test_t3_add_local_origin_and_record_snapshot(tmp_path: Path) -> None:
    home = tmp_path / "home"
    origin = tmp_path / "origin"
    sha = init_origin(origin)
    r = run_bb(["repo", "add", "demo", str(origin), "--allow-local", "--authorized-by", "owner"], home=home)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Added repository: demo" in r.stdout
    assert sha[:7] in r.stdout
    conn = storage.open_db(home / "blackbox.db")
    try:
        proj = conn.execute("SELECT * FROM projects WHERE name='demo'").fetchone()
        assert proj is not None
        assert proj["source_type"] == "git"
        assert proj["authorized_by"] == "owner"
        snap = conn.execute("SELECT * FROM repo_snapshots WHERE project_id=?", (proj["id"],)).fetchone()
        assert snap is not None
        assert snap["commit_sha"] == sha
    finally:
        conn.close()


def test_t4_hooks_are_blocked(tmp_path: Path) -> None:
    home = tmp_path / "home"
    origin = tmp_path / "origin"
    init_origin(origin)
    # create a hook in origin; it should not execute during clone due to safe config
    hook = origin / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\necho HOOK_RAN > " + str(tmp_path / "hook_ran.txt") + "\nexit 1\n", encoding="utf-8")
    hook.chmod(hook.stat().st_mode | stat.S_IXUSR)
    r = run_bb(["repo", "add", "hookdemo", str(origin), "--allow-local", "--authorized-by", "owner"], home=home)
    assert r.returncode == 0, r.stdout + r.stderr
    assert not (tmp_path / "hook_ran.txt").exists()
    # workspace empty-hooks exists
    assert (home / "empty-hooks").exists()


def test_t5_symlink_outside_skipped(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("TOPSECRET\n", encoding="utf-8")
    proj = tmp_path / "proj"
    proj.mkdir()
    (proj / "ok.txt").write_text("ok\n", encoding="utf-8")
    (proj / "leak").symlink_to(outside / "secret.txt")

    db = tmp_path / "bb.db"
    res = storage.open_db(db)  # ensure migrated
    res.close()
    # use scan_project directly to observe skipped_outside_root
    from blackbox.scan import scan_project
    out = scan_project(proj, project_name="symproj", db=db)
    assert out["skipped_outside_root"] == 1
    # no target content leaked to DB evidence
    conn = storage.open_db(db)
    try:
        rows = conn.execute("SELECT payload_json FROM evidence").fetchall()
        blob = "\n".join(r[0] for r in rows)
        assert "TOPSECRET" not in blob
    finally:
        conn.close()


def test_t6_protocol_rejected_ext_fd(tmp_path: Path) -> None:
    home = tmp_path / "home"
    r1 = run_bb(["repo", "add", "bad1", "ext::sh -c echo pwned", "--allow-local", "--authorized-by", "owner"], home=home)
    assert r1.returncode == 2
    assert "unsafe" in (r1.stdout + r1.stderr).lower()
    r2 = run_bb(["repo", "add", "bad2", "fd::17/foo", "--allow-local", "--authorized-by", "owner"], home=home)
    assert r2.returncode == 2


def test_t7_token_redaction(tmp_path: Path, monkeypatch, capsys) -> None:
    # No network: simulate git returning an error that contains a credentialed URL.
    import subprocess as sp
    from blackbox import cli

    class FakeProc:
        returncode = 128
        stdout = ""
        stderr = "fatal: could not read from https://user:SECRET_TOKEN@example.invalid/repo.git"

    def fake_run(*args, **kwargs):
        return FakeProc()

    monkeypatch.setattr("blackbox.repo.gitrunner.subprocess.run", fake_run)
    monkeypatch.setattr("blackbox.repo.gitrunner.shutil.which", lambda name: "/usr/bin/git")
    monkeypatch.setenv("BLACKBOX_HOME", str(tmp_path / "home"))
    code = cli.main(["repo", "add", "priv", "https://github.com/example/private.git", "--authorized-by", "owner"])
    captured = capsys.readouterr()
    assert code == 5
    combined = captured.out + captured.err
    assert "SECRET_TOKEN" not in combined
    assert "***@" in combined or "git failed" in combined.lower()


def test_t8_zip_slip_and_bomb_rejected(tmp_path: Path) -> None:
    home = tmp_path / "home"
    slip = make_zip_slip(tmp_path / "slip.zip")
    r = run_bb(["repo", "add", "slip", str(slip), "--allow-local", "--authorized-by", "owner"], home=home)
    assert r.returncode == 2
    assert not (home / "workspaces" / "slip").exists()
    assert not (tmp_path / "evil.txt").exists()

    # bomb: highly compressible
    bomb = tmp_path / "bomb.zip"
    with zipfile.ZipFile(bomb, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("big.txt", b"A" * (1024 * 1024))  # 1MB highly compressible
    r2 = run_bb(["repo", "add", "bomb", str(bomb), "--allow-local", "--authorized-by", "owner"], home=home)
    assert r2.returncode == 2
    assert not (home / "workspaces" / "bomb").exists()


def test_t9_archive_import_scans_fixed_fixture_numbers(tmp_path: Path) -> None:
    home = tmp_path / "home"
    archive = tmp_path / "legacy.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        for p in FIXTURE.rglob("*"):
            if p.is_file():
                zf.write(p, p.relative_to(FIXTURE).as_posix())
    r = run_bb(["repo", "add", "legacyzip", str(archive), "--allow-local", "--authorized-by", "owner"], home=home)
    assert r.returncode == 0, r.stdout + r.stderr
    r2 = run_bb(["repo", "scan", "legacyzip"], home=home)
    assert r2.returncode == 0, r2.stdout + r2.stderr
    # fixed numbers from fixture
    assert "Files: 7" in r2.stdout
    assert "Analysed: 7" in r2.stdout
    assert "Skipped: 0" in r2.stdout


def test_t10_secret_in_any_text_file_creates_sec_secret_redacted(tmp_path: Path) -> None:
    home = tmp_path / "home"
    origin = tmp_path / "origin"
    init_origin(origin)
    commit_file(origin, "notes.txt", "hello\npassword = SuperSecret123\n", msg="add secret")
    r = run_bb(["repo", "add", "secrepo", str(origin), "--allow-local", "--authorized-by", "owner"], home=home)
    assert r.returncode == 0, r.stdout + r.stderr
    r2 = run_bb(["repo", "scan", "secrepo"], home=home)
    assert r2.returncode == 0, r2.stdout + r2.stderr

    conn = storage.open_db(home / "blackbox.db")
    try:
        rows = conn.execute("SELECT * FROM update_items WHERE reason_code='SEC-SECRET'").fetchall()
        assert len(rows) >= 1
        blob = json.dumps([dict(r) for r in rows], ensure_ascii=False)
        assert "SuperSecret123" not in blob
        assert "REDACTED" in blob
    finally:
        conn.close()
    # also no raw secret in workspace logs/meta (source file may contain it by design)
    ws = home / "workspaces" / "secrepo"
    for p in ws.rglob("*"):
        if not p.is_file():
            continue
        # skip source content; we only care about logs/meta
        rel = p.relative_to(ws).as_posix()
        if rel.startswith("source/"):
            continue
        try:
            txt = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        assert "SuperSecret123" not in txt


def test_t11_submodule_skipped_and_lfs_pointer_marked(tmp_path: Path) -> None:
    home = tmp_path / "home"
    origin = tmp_path / "origin"
    init_origin(origin)
    # fake submodule gitlink + .gitmodules (no actual submodule init needed)
    (origin / ".gitmodules").write_text('[submodule "vendor/lib"]\n\tpath = vendor/lib\n\turl = https://example.invalid/lib.git\n', encoding="utf-8")
    (origin / "vendor").mkdir()
    # LFS pointer file
    (origin / "vendor" / "big.bin").write_text(
        "version https://git-lfs.github.com/spec/v1\noid sha256:abc\nsize 123\n",
        encoding="utf-8",
    )
    from tests.repo_helpers import git
    git(["add", ".gitmodules", "vendor/big.bin"], origin)
    git(["commit", "-m", "add lfs and submodule"], origin)

    r = run_bb(["repo", "add", "lfssub", str(origin), "--allow-local", "--authorized-by", "owner"], home=home)
    assert r.returncode == 0, r.stdout + r.stderr
    r2 = run_bb(["repo", "scan", "lfssub"], home=home)
    assert r2.returncode == 0, r2.stdout + r2.stderr

    conn = storage.open_db(home / "blackbox.db")
    try:
        proj = conn.execute("SELECT id FROM projects WHERE name='lfssub'").fetchone()
        snap = conn.execute("SELECT * FROM repo_snapshots WHERE project_id=? ORDER BY id DESC LIMIT 1", (proj["id"],)).fetchone()
        pfs = conn.execute("SELECT kind, path, detail FROM precheck_findings WHERE snapshot_id=?", (snap["id"],)).fetchall()
        kinds = {(r["kind"], r["path"]) for r in pfs}
        assert ("submodule", "vendor/lib") in kinds, kinds
        # LFS pointer recorded as huge_file/precheck
        assert any(r["kind"] == "huge_file" and "lfs" in r["detail"].lower() for r in pfs), [dict(r) for r in pfs]
        # ledger marks BIN-OPAQUE for lfs pointer (or precheck indicates not downloaded); ensure no crash
        items = conn.execute("SELECT reason_code, title FROM update_items WHERE project_id=?", (proj["id"],)).fetchall()
        # BIN-OPAQUE may exist for lfs pointer
        assert any(r["reason_code"] == "BIN-OPAQUE" for r in items) or any(r["kind"] == "huge_file" for r in pfs)
    finally:
        conn.close()


def test_t12_sync_unchanged_then_changed(tmp_path: Path) -> None:
    home = tmp_path / "home"
    origin = tmp_path / "origin"
    sha1 = init_origin(origin)
    r = run_bb(["repo", "add", "syncdemo", str(origin), "--allow-local", "--authorized-by", "owner"], home=home)
    assert r.returncode == 0, r.stdout + r.stderr
    rscan = run_bb(["repo", "scan", "syncdemo"], home=home)
    assert rscan.returncode == 0, rscan.stdout + rscan.stderr

    r_same = run_bb(["repo", "sync", "syncdemo"], home=home)
    assert r_same.returncode == 0, r_same.stdout + r_same.stderr
    assert f"Up to date at {sha1}" in r_same.stdout

    sha2 = commit_file(origin, "hello2.txt", "world\n", msg="second")
    r2 = run_bb(["repo", "sync", "syncdemo"], home=home)
    assert r2.returncode == 0, r2.stdout + r2.stderr
    assert "Synced: syncdemo" in r2.stdout
    assert sha1 in r2.stdout
    assert sha2 in r2.stdout


def test_t13_remove_purge_keeps_db(tmp_path: Path) -> None:
    home = tmp_path / "home"
    origin = tmp_path / "origin"
    init_origin(origin)
    assert run_bb(["repo", "add", "rmme", str(origin), "--allow-local", "--authorized-by", "owner"], home=home).returncode == 0
    assert run_bb(["repo", "scan", "rmme"], home=home).returncode == 0
    ws = home / "workspaces" / "rmme"
    assert ws.exists()

    r = run_bb(["repo", "remove", "rmme", "--purge", "--yes"], home=home)
    assert r.returncode == 0, r.stdout + r.stderr
    assert not ws.exists()

    conn = storage.open_db(home / "blackbox.db")
    try:
        proj = conn.execute("SELECT * FROM projects WHERE name='rmme'").fetchone()
        assert proj is not None
        assert proj["removed_at"] is not None
        scans = conn.execute("SELECT COUNT(*) FROM scans WHERE project_id=?", (proj["id"],)).fetchone()[0]
        assert scans >= 1
    finally:
        conn.close()


def test_t14_weird_filenames_safe(tmp_path: Path) -> None:
    home = tmp_path / "home"
    origin = tmp_path / "origin"
    init_origin(origin)
    weird = "file with spaces & symbols #1.txt"
    commit_file(origin, weird, "content\n", msg="weird")
    r = run_bb(["repo", "add", "weird", str(origin), "--allow-local", "--authorized-by", "owner"], home=home)
    assert r.returncode == 0, r.stdout + r.stderr
    r2 = run_bb(["repo", "scan", "weird"], home=home)
    assert r2.returncode == 0, r2.stdout + r2.stderr


def test_t15_git_timeout_exit_5(monkeypatch, tmp_path: Path) -> None:
    # unit-style timeout test (no real sleep command; monkeypatch subprocess.Popen)
    from blackbox.repo.gitrunner import run_git, GitError
    import subprocess as sp

    class FakeProc:
        pid = 999999
        returncode = None
        def __init__(self):
            self.calls = 0
        def communicate(self, timeout=None, input=None):
            # The runner feeds a materialised patch on stdin; the fake matches the real
            # signature rather than only the call this test happens to make.
            self.calls += 1
            if self.calls == 1:
                raise sp.TimeoutExpired(cmd="git", timeout=timeout, output="out", stderr="err")
            return ("out", "err")
        def kill(self):
            return None

    monkeypatch.setattr("blackbox.repo.gitrunner.subprocess.Popen", lambda *a, **k: FakeProc())
    monkeypatch.setattr("blackbox.repo.gitrunner.os.killpg", lambda *a, **k: None)
    monkeypatch.setattr("blackbox.repo.gitrunner.os.getpgid", lambda pid: pid)
    with pytest.raises(GitError) as e:
        run_git(["status"], home=tmp_path, timeout=1)
    assert e.value.exit_code == 5
    assert "timed out" in str(e.value).lower()


# The only modules allowed to spawn a process, and why each one is here.
# `gitrunner` runs git. `exec.runner` runs the P1 gate's fixtures inside a
# container, which is the gate's entire purpose: it never runs the tree it
# analyses, and the container is what makes that true rather than a promise.
ALLOWED_SUBPROCESS = {
    "blackbox/repo/gitrunner.py",
    "blackbox/exec/runner.py",
}


def test_t16_no_subprocess_outside_gitrunner() -> None:
    # production code only (exclude tests/)
    for path in (ROOT / "blackbox").rglob("*.py"):
        rel = path.relative_to(ROOT).as_posix()
        if rel in ALLOWED_SUBPROCESS:
            continue
        text = path.read_text(encoding="utf-8")
        # The guard is against spawning a process outside the git runner, not
        # against naming one: an analyzer rule matches the call `subprocess.run`
        # in the code it reads, and that string spawns nothing. What is forbidden
        # is importing the module and calling it.
        assert "import subprocess" not in text, rel
        assert "from subprocess" not in text, rel
        assert "os.system(" not in text, rel


def test_t17_repo_show_golden(tmp_path: Path) -> None:
    home = tmp_path / "home"
    origin = tmp_path / "origin"
    sha = init_origin(origin)
    assert sha == "4c3d690b77cccfe3fad568d6d261ded0689038fc"
    r = run_bb(["repo", "add", "demo", str(origin), "--allow-local", "--authorized-by", "owner"], home=home)
    assert r.returncode == 0, r.stdout + r.stderr
    r2 = run_bb(["repo", "scan", "demo"], home=home)
    assert r2.returncode == 0, r2.stdout + r2.stderr

    show = run_bb(["repo", "show", "demo"], home=home)
    assert show.returncode == 0, show.stdout + show.stderr
    got = show.stdout.replace(str(origin), "<SOURCE>")
    golden = (ROOT / "tests" / "golden" / "repo_show.txt").read_text(encoding="utf-8")
    assert got == golden


def test_t18_remove_without_purge_keeps_workspace(tmp_path: Path) -> None:
    home = tmp_path / "home"
    origin = tmp_path / "origin"
    init_origin(origin)
    assert run_bb(["repo", "add", "keepws", str(origin), "--allow-local", "--authorized-by", "owner"], home=home).returncode == 0
    ws = home / "workspaces" / "keepws"
    r = run_bb(["repo", "remove", "keepws"], home=home)
    assert r.returncode == 0, r.stdout + r.stderr
    assert ws.exists()  # not purged


def test_t19_git_argv_contains_symlinks_and_lfs_flags(tmp_path: Path) -> None:
    """All safety -c flags must be present in every git invocation."""
    from blackbox.repo.gitrunner import _safe_base_args
    args, allowed = _safe_base_args(tmp_path / "home")
    joined = " ".join(args)
    assert "core.hooksPath=" in joined
    assert "core.symlinks=false" in joined
    assert "filter.lfs.smudge=" in joined
    assert "filter.lfs.required=false" in joined
    assert "core.fsmonitor=false" in joined
    assert "core.autocrlf=false" in joined
    assert "protocol.ext.allow=never" in joined
    assert allowed == "https:ssh"


def _process_is_running(pid: int) -> bool:
    """True only when the process is actually running.

    os.kill(pid, 0) succeeds for a zombie: the entry stays in the process table
    until something reaps it. Where PID 1 does not reap (containers, CI
    sandboxes), a child that was killed correctly lingers as a zombie and that
    call would report a working kill as a failure. On Linux, read the state from
    /proc and treat Z as gone.
    """
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    stat = Path(f"/proc/{pid}/stat")
    if stat.exists():
        try:
            fields = stat.read_text().rsplit(")", 1)[1].split()
            return fields[0] != "Z"
        except (OSError, IndexError):
            return True
    return True


def test_t20_timeout_kills_process_group(tmp_path: Path) -> None:
    """On timeout, the entire process group must be killed, not just git."""
    import os, signal, time
    import pytest as _pytest
    from blackbox.repo.gitrunner import run_git, GitError

    home = tmp_path / "home"
    home.mkdir()
    fake_git = tmp_path / "fakegit"
    fake_git.write_text(
        "#!/bin/sh\n"
        "sleep 60 &\n"
        f"echo $! > {tmp_path}/child.pid\n"
        "sleep 60\n"
    )
    fake_git.chmod(0o755)

    import blackbox.repo.gitrunner as gr
    orig = gr._git_executable
    gr._git_executable = lambda: str(fake_git)
    try:
        with _pytest.raises(GitError) as ei:
            run_git(["dummy"], home=home, timeout=2)
        assert ei.value.exit_code == 5
        assert "timed out" in str(ei.value)
        time.sleep(0.5)
        child_pid_file = tmp_path / "child.pid"
        assert child_pid_file.exists()
        child_pid = int(child_pid_file.read_text().strip())
        if _process_is_running(child_pid):
            os.kill(child_pid, signal.SIGKILL)
            _pytest.fail("child process survived timeout kill")
    finally:
        gr._git_executable = orig
