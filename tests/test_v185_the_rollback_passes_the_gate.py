"""The rollback passes the gate the apply passes, and it does not erase the commit.

A rollback returns the tree to the base the apply started from, so it is a change to the
working tree and to a branch - and it went through no gate at all: `repo rollback` took no
identity, consulted no approval, wrote no receipt, and ran `git reset --hard` on a y/N prompt,
leaving an audit row naming `local-user`, a value the apply path refuses by name. It also left
the applied commit reachable only through the reflog.

What this file holds, in his order:

- the executor is named and may not be empty or a placeholder, exactly as the applier may not;
- the rollback approval is bound to the project, the proposal, the patch digest, the base, the
  applied commit and the branch, and the approver is neither the proposer nor the executor;
- the executor may be the one who applied the change - they are repairing their own work - so
  the separation asserted here is between approver and executor, and nothing stronger;
- the applied commit is pinned under a named ref before the reset, and the ref is in the
  receipt, so a rollback returns the branch without erasing the evidence;
- a proposal applied before the proposer record existed is refused by name, the same way the
  apply refuses it;
- a process that died between the reset and the status update is settled from the receipt.

The crash-point tests - a child killed at each point, assertion in the parent - are the closing
step of B-10 and are not here.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from blackbox import storage
from blackbox.repo.apply import apply_proposal, rollback_proposal
from blackbox.scan import scan_project

ROOT = Path(__file__).resolve().parents[1]
SECRET = "SuperSecret123"

APPROVE = """
import subprocess, sys
from blackbox import governance, linkdigest, storage

db, target, approved_by, requested_by, source_root, action = sys.argv[1:7]
conn = storage.open_db(db)
if action == "rollback":
    applied = conn.execute("SELECT * FROM applied_proposals WHERE id = ?", (int(target),)).fetchone()
    if applied is None:
        raise SystemExit(f"no applied proposal {target}")
    approval = governance.record(
        conn,
        project_id=int(applied["project_id"]),
        action="rollback",
        target_type="applied_proposal",
        target_id=int(target),
        patch_sha256=str(applied["patch_sha256"]),
        base_sha=str(applied["base_sha"]),
        target_commit_sha=str(applied["apply_commit_sha"]),
        target_branch=str(applied["branch_name"]),
        approved_by=approved_by,
        requested_by=requested_by,
        digest_alg=linkdigest.current_alg(),
    )
else:
    proposal = conn.execute("SELECT * FROM proposals WHERE id = ?", (int(target),)).fetchone()
    if proposal is None:
        raise SystemExit(f"no proposal {target}")
    base = subprocess.run(
        ["git", "-C", source_root, "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    approval = governance.record(
        conn,
        project_id=int(proposal["project_id"]),
        action="apply",
        target_type="proposal",
        target_id=int(target),
        patch_sha256=str(proposal["patch_sha256"]),
        base_sha=base,
        approved_by=approved_by,
        requested_by=requested_by,
        digest_alg=linkdigest.current_alg(),
    )
print(f"Approval: {approval['id']}")
"""


def git(args: list[str], cwd: Path) -> str:
    result = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {result.stderr}")
    return (result.stdout or "").strip()


def seed(tmp_path: Path, *, name: str = "demo") -> dict:
    home = tmp_path / "home"
    db = home / "blackbox.db"
    ws = home / "workspaces" / name
    src = ws / "source"
    src.mkdir(parents=True)
    (src / "config.ini").write_text(f"password={SECRET}\n", encoding="utf-8")
    git(["init", "-b", "master"], src)
    git(["config", "user.email", "t@t.local"], src)
    git(["config", "user.name", "Test"], src)
    git(["add", "-A"], src)
    git(["commit", "-m", "init", "--no-gpg-sign"], src)
    (ws / "logs").mkdir(parents=True)
    (ws / "meta.json").write_text(
        f'{{"name":"{name}","source_type":"local","source_ref":"local","commit_sha":null}}\n',
        encoding="utf-8",
    )
    os.environ["BLACKBOX_HOME"] = str(home)
    scan_project(src, project_name=name, db=db)
    conn = storage.open_db(db)
    try:
        project = conn.execute("SELECT id FROM projects WHERE name=?", (name,)).fetchone()
        conn.execute(
            "UPDATE projects SET workspace_path=?, source_ref='local', source_type='git'"
            " WHERE id=?",
            (str(ws), project["id"]),
        )
        conn.commit()
        item = conn.execute(
            "SELECT id FROM update_items WHERE project_id=? AND reason_code='SEC-SECRET'"
            " ORDER BY id LIMIT 1",
            (project["id"],),
        ).fetchone()
        assert item is not None, "the fixture produced no SEC-SECRET item"
        return {
            "home": home,
            "db": db,
            "ws": ws,
            "src": src,
            "name": name,
            "project_id": int(project["id"]),
            "item_id": int(item["id"]),
        }
    finally:
        conn.close()


def _env(ctx: dict) -> dict:
    env = dict(os.environ)
    env["BLACKBOX_HOME"] = str(ctx["home"])
    env["PYTHONPATH"] = str(ROOT) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    return env


def _process(ctx: dict, args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "blackbox", *args],
        cwd=str(ROOT), capture_output=True, text=True, env=_env(ctx),
    )


def _script(ctx: dict, source: str, args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", source, *args],
        cwd=str(ROOT), capture_output=True, text=True, env=_env(ctx),
    )


def _number(stdout: str, label: str) -> int:
    match = re.search(rf"^{label}: (\d+)$", stdout, re.MULTILINE)
    assert match is not None, f"no {label} in:\n{stdout}"
    return int(match.group(1))


def rollback(ctx: dict, applied_id: int, *, by: str | None) -> subprocess.CompletedProcess:
    args = ["repo", "rollback", ctx["name"], "--rollback", str(applied_id), "--yes", "--db", str(ctx["db"])]
    if by is not None:
        args += ["--rolled-back-by", by]
    return _process(ctx, args)


def approve(ctx: dict, target: int, *, action: str, approved_by: str, requested_by: str) -> subprocess.CompletedProcess:
    return _script(
        ctx, APPROVE,
        [str(ctx["db"]), str(target), approved_by, requested_by, str(ctx["src"]), action],
    )


def applied_fixture(tmp_path: Path) -> dict:
    """Propose, verify, approve and apply in four separate processes; return the context."""

    ctx = seed(tmp_path)
    proposed = _process(
        ctx,
        ["repo", "propose", ctx["name"], "--item", str(ctx["item_id"]),
         "--requested-by", "claude-code", "--db", str(ctx["db"])],
    )
    assert proposed.returncode == 0, proposed.stderr
    proposal_id = _number(proposed.stdout, "Proposal")
    verified = _process(ctx, ["repo", "verify", ctx["name"], "--proposal", str(proposal_id), "--db", str(ctx["db"])])
    assert verified.returncode == 0, verified.stderr
    approved = approve(ctx, proposal_id, action="apply", approved_by="Nour Omar", requested_by="claude-code")
    assert approved.returncode == 0, approved.stderr
    applied = _process(
        ctx,
        ["repo", "apply", ctx["name"], "--proposal", str(proposal_id),
         "--applied-by", "blackbox-applier", "--yes", "--db", str(ctx["db"])],
    )
    assert applied.returncode == 0, applied.stderr
    conn = storage.open_db(ctx["db"])
    try:
        row = conn.execute("SELECT * FROM applied_proposals ORDER BY id DESC").fetchone()
    finally:
        conn.close()
    assert row is not None and row["status"] == "applied"
    ctx = dict(ctx)
    ctx.update(
        proposal_id=proposal_id,
        applied_id=int(row["id"]),
        apply_commit_sha=str(row["apply_commit_sha"]),
        apply_branch=str(row["branch_name"]),
        base_sha=str(row["base_sha"]),
    )
    return ctx


def test_the_rollback_requires_an_identity(tmp_path: Path) -> None:
    """`repo rollback` took no identity at all, and the audit row named `local-user`."""

    ctx = applied_fixture(tmp_path)
    refused = rollback(ctx, ctx["applied_id"], by=None)
    assert refused.returncode == 2, refused.stdout
    assert "--rolled-back-by" in refused.stderr


@pytest.mark.parametrize("not_an_identity", ["", "   ", "local-user", "user", "agent", "system"])
def test_the_rollback_refuses_an_executor_that_is_empty_or_a_placeholder(
    tmp_path: Path, not_an_identity: str
) -> None:
    ctx = applied_fixture(tmp_path)
    # The approval is in place, so the identity is the first thing left to refuse: presence
    # comes before who, as it does on the apply path.
    assert approve(
        ctx, ctx["applied_id"], action="rollback",
        approved_by="Nour Omar", requested_by="claude-code",
    ).returncode == 0
    refused = rollback(ctx, ctx["applied_id"], by=not_an_identity)
    assert refused.returncode == 2, refused.stdout
    assert "approval_applier_not_an_identity" in refused.stderr, refused.stderr


def test_a_rollback_with_no_approval_is_refused(tmp_path: Path) -> None:
    """On master this command succeeded: the tree went back and nothing had approved it."""

    ctx = applied_fixture(tmp_path)
    head_before = git(["rev-parse", "HEAD"], ctx["src"])
    refused = rollback(ctx, ctx["applied_id"], by="blackbox-applier")
    assert refused.returncode == 2, refused.stdout
    assert "approval_missing" in refused.stderr, refused.stderr
    assert git(["rev-parse", "HEAD"], ctx["src"]) == head_before, "nothing may move before the gate"


def test_the_executor_may_be_the_one_who_applied_it(tmp_path: Path) -> None:
    """The separation is between approver and executor; the applier may repair its own work."""

    ctx = applied_fixture(tmp_path)
    approved = approve(
        ctx, ctx["applied_id"], action="rollback",
        approved_by="Nour Omar", requested_by="claude-code",
    )
    assert approved.returncode == 0, approved.stderr

    done = rollback(ctx, ctx["applied_id"], by="blackbox-applier")
    assert done.returncode == 0, done.stderr
    assert "Status: rolled_back" in done.stdout
    assert git(["rev-parse", "HEAD"], ctx["src"]) == ctx["base_sha"]


def test_the_approver_may_not_execute_the_rollback(tmp_path: Path) -> None:
    ctx = applied_fixture(tmp_path)
    approved = approve(
        ctx, ctx["applied_id"], action="rollback",
        approved_by="Nour Omar", requested_by="claude-code",
    )
    assert approved.returncode == 0, approved.stderr

    refused = rollback(ctx, ctx["applied_id"], by="Nour Omar")
    assert refused.returncode == 2, refused.stdout
    assert "approval_approver_is_the_executor" in refused.stderr, refused.stderr


def test_the_executor_may_also_be_the_proposer(tmp_path: Path) -> None:
    """The three separations are approver/executor and approver/proposer, and that is all.

    The executor is not checked against the proposer: that fourth condition was proposed and
    struck by his word. This test holds the absence, so nobody reads a stronger separation
    into the product than the one it makes.
    """

    ctx = applied_fixture(tmp_path)
    assert approve(
        ctx, ctx["applied_id"], action="rollback",
        approved_by="Nour Omar", requested_by="claude-code",
    ).returncode == 0

    done = rollback(ctx, ctx["applied_id"], by="claude-code")
    assert done.returncode == 0, done.stderr
    assert "Status: rolled_back" in done.stdout


def test_a_legacy_applied_row_is_refused_by_name(tmp_path: Path) -> None:
    """Applied before the proposer record existed: no verifiable separation, refused."""

    ctx = applied_fixture(tmp_path)
    conn = storage.open_db(ctx["db"])
    try:
        conn.execute("DELETE FROM proposal_proposers WHERE proposal_id = ?", (ctx["proposal_id"],))
        conn.commit()
    finally:
        conn.close()
    # The decision can be recorded - it is about the act, not about who proposed the change
    # being undone - and the rollback refuses it, by the same name the apply path uses.
    approved = approve(
        ctx, ctx["applied_id"], action="rollback",
        approved_by="Nour Omar", requested_by="claude-code",
    )
    assert approved.returncode == 0, approved.stderr
    refused = rollback(ctx, ctx["applied_id"], by="blackbox-applier")
    assert refused.returncode == 2, refused.stdout
    assert "proposer_not_recorded" in refused.stderr, refused.stderr


def test_the_applied_commit_survives_the_rollback_under_a_named_ref(tmp_path: Path) -> None:
    ctx = applied_fixture(tmp_path)
    assert approve(
        ctx, ctx["applied_id"], action="rollback",
        approved_by="Nour Omar", requested_by="claude-code",
    ).returncode == 0
    done = rollback(ctx, ctx["applied_id"], by="blackbox-applier")
    assert done.returncode == 0, done.stderr

    ref = f"refs/blackbox/rolled-back/{ctx['proposal_id']}/{ctx['apply_commit_sha']}"
    assert git(["rev-parse", ref], ctx["src"]) == ctx["apply_commit_sha"], (
        "the rollback erased the only reference to the commit it undid"
    )
    conn = storage.open_db(ctx["db"])
    try:
        receipt = conn.execute("SELECT * FROM apply_receipts WHERE action='rollback'").fetchone()
    finally:
        conn.close()
    assert receipt is not None and receipt["state"] == "applied"
    assert receipt["pinned_ref"] == ref


def test_a_rollback_that_died_after_its_reset_settles_from_the_receipt(
    tmp_path: Path, monkeypatch
) -> None:
    """The state a kill between the reset and the status update leaves, reached for real."""

    ctx = applied_fixture(tmp_path)
    assert approve(
        ctx, ctx["applied_id"], action="rollback",
        approved_by="Nour Omar", requested_by="claude-code",
    ).returncode == 0
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    done = rollback_proposal(
        name=ctx["name"], applied_id=ctx["applied_id"], yes=True, db=ctx["db"],
        actor="blackbox-applier",
    )
    assert done["status"] == "rolled_back"

    # The repository is not rewound: the branch is at the base, exactly as the reset left it.
    # Only the record goes back to "an attempt, outcome unknown".
    conn = storage.open_db(ctx["db"])
    conn.execute("UPDATE apply_receipts SET state='reserved', result_json='' WHERE action='rollback'")
    conn.execute("UPDATE applied_proposals SET status='rolling_back' WHERE id=?", (ctx["applied_id"],))
    conn.commit()
    conn.close()

    again = rollback_proposal(
        name=ctx["name"], applied_id=ctx["applied_id"], yes=True, db=ctx["db"],
        actor="blackbox-applier",
    )
    assert again["status"] == "rolled_back"
    conn = storage.open_db(ctx["db"])
    try:
        receipt = conn.execute("SELECT * FROM apply_receipts WHERE action='rollback'").fetchone()
        row = conn.execute("SELECT status FROM applied_proposals WHERE id=?", (ctx["applied_id"],)).fetchone()
    finally:
        conn.close()
    assert receipt["state"] == "applied"
    assert row["status"] == "rolled_back"
