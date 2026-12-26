"""The proposer is recorded where the proposal is made, and read where the apply is.

The separation-of-duties check was written and tested inside one process, and that is what
hid the defect: an in-process test hands the check whatever identity it wants, so it proves
the check and not the wiring. Here the three acts - propose, verify and apply - are three
separate processes, and the only thing they share is the database and the repository.

What that makes testable, in the order the product does it:

- the proposal records who proposed it, bound to the proposal, the patch digest and the
  base revision, at the moment the proposal is created;
- an empty, a placeholder, or the process user is refused as strictly as an approval's
  approver is refused, so the record cannot be made by an empty default;
- the applier's process learns the proposer from that record and from nowhere else, so the
  applier cannot be the proposer, and an approval column edited to name someone else
  changes neither answer;
- a proposal with no proposer record - every row written before this rule - is refused by
  name at apply rather than read as if it could show the separation.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from blackbox import storage
from blackbox.scan import scan_project

ROOT = Path(__file__).resolve().parents[1]
SECRET = "SuperSecret123"

#: The approval act has no command of its own yet, so it is a process like the others:
#: it reads the proposal's digest from the record, and the base from the repository.
APPROVE = """
import subprocess, sys
from blackbox import governance, linkdigest, storage

db, proposal_id, approved_by, requested_by, source_root = sys.argv[1:6]
conn = storage.open_db(db)
proposal = conn.execute("SELECT * FROM proposals WHERE id = ?", (int(proposal_id),)).fetchone()
if proposal is None:
    raise SystemExit(f"no proposal {proposal_id}")
base = subprocess.run(
    ["git", "-C", source_root, "rev-parse", "HEAD"], capture_output=True, text=True, check=True
).stdout.strip()
approval = governance.record(
    conn,
    project_id=int(proposal["project_id"]),
    action="apply",
    target_type="proposal",
    target_id=int(proposal_id),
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
    """A git workspace, a scan, and the SEC-SECRET item the scan found."""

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
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        env=_env(ctx),
    )


def _script(ctx: dict, source: str, args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", source, *args],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        env=_env(ctx),
    )


def propose(ctx: dict, requested_by: str) -> subprocess.CompletedProcess:
    return _process(
        ctx,
        ["repo", "propose", ctx["name"], "--item", str(ctx["item_id"]),
         "--requested-by", requested_by, "--db", str(ctx["db"])],
    )


def verify(ctx: dict, proposal_id: int) -> subprocess.CompletedProcess:
    return _process(
        ctx,
        ["repo", "verify", ctx["name"], "--proposal", str(proposal_id), "--db", str(ctx["db"])],
    )


def approve(ctx: dict, proposal_id: int, *, approved_by: str, requested_by: str) -> subprocess.CompletedProcess:
    return _script(
        ctx,
        APPROVE,
        [str(ctx["db"]), str(proposal_id), approved_by, requested_by, str(ctx["src"])],
    )


def apply(ctx: dict, proposal_id: int, applied_by: str) -> subprocess.CompletedProcess:
    return _process(
        ctx,
        ["repo", "apply", ctx["name"], "--proposal", str(proposal_id),
         "--applied-by", applied_by, "--yes", "--db", str(ctx["db"])],
    )


def _number(stdout: str, label: str) -> int:
    match = re.search(rf"^{label}: (\d+)$", stdout, re.MULTILINE)
    assert match is not None, f"no {label} in:\n{stdout}"
    return int(match.group(1))


def _proposed(ctx: dict, requested_by: str = "claude-code") -> int:
    proposed = propose(ctx, requested_by)
    assert proposed.returncode == 0, proposed.stderr
    return _number(proposed.stdout, "Proposal")


def test_the_proposer_is_recorded_by_propose_and_read_by_apply_in_another_process(
    tmp_path: Path,
) -> None:
    """Propose, verify and apply in three processes, and the proposer read from the record.

    The applier's process is given `--applied-by` and nothing else: the proposer identity it
    compares against can only come from the database the proposer's process wrote.
    """

    ctx = seed(tmp_path)
    proposal_id = _proposed(ctx, "claude-code")

    conn = storage.open_db(ctx["db"])
    try:
        binding = conn.execute(
            "SELECT * FROM proposal_proposers WHERE proposal_id = ?", (proposal_id,)
        ).fetchone()
        proposal = conn.execute(
            "SELECT * FROM proposals WHERE id = ?", (proposal_id,)
        ).fetchone()
    finally:
        conn.close()
    assert binding is not None, "the proposal recorded no proposer"
    assert binding["proposer"] == "claude-code"
    assert binding["patch_sha256"] == proposal["patch_sha256"]
    assert binding["base_sha"] == git(["rev-parse", "HEAD"], ctx["src"])
    assert binding["project_id"] == ctx["project_id"]

    verified = verify(ctx, proposal_id)
    assert verified.returncode == 0, verified.stderr
    approved = approve(ctx, proposal_id, approved_by="Nour Omar", requested_by="claude-code")
    assert approved.returncode == 0, approved.stderr

    # The same identity that proposed, in its own process: refused, and the refusal names
    # the proposer the record holds - which this process was never told.
    self_apply = apply(ctx, proposal_id, applied_by="claude-code")
    assert self_apply.returncode == 2, self_apply.stdout
    assert "approval_applier_is_the_proposer" in self_apply.stderr, self_apply.stderr
    assert "claude-code" in self_apply.stderr

    applied = apply(ctx, proposal_id, applied_by="blackbox-applier")
    assert applied.returncode == 0, applied.stderr
    assert "Status: applied" in applied.stdout

    conn = storage.open_db(ctx["db"])
    try:
        receipt = conn.execute(
            "SELECT * FROM apply_receipts WHERE target_id = ?", (proposal_id,)
        ).fetchone()
    finally:
        conn.close()
    assert receipt is not None and receipt["state"] == "applied"
    assert receipt["applied_by"] == "blackbox-applier"


@pytest.mark.parametrize("not_an_identity", ["", "   ", "local-user", "user", "agent", "system"])
def test_propose_refuses_a_proposer_that_is_empty_or_a_placeholder(
    tmp_path: Path, not_an_identity: str
) -> None:
    """The same rule the approver is held to, at the moment the proposal is written."""

    ctx = seed(tmp_path)
    refused = propose(ctx, not_an_identity)
    assert refused.returncode == 2, refused.stdout
    assert "proposal_proposer_not_an_identity" in refused.stderr, refused.stderr

    conn = storage.open_db(ctx["db"])
    try:
        count = conn.execute("SELECT COUNT(*) FROM proposals").fetchone()[0]
        bindings = conn.execute("SELECT COUNT(*) FROM proposal_proposers").fetchone()[0]
    finally:
        conn.close()
    assert count == 0, "a refused proposer still wrote a proposal"
    assert bindings == 0


def test_propose_refuses_a_missing_proposer(tmp_path: Path) -> None:
    """No default, so the identity cannot be the one nobody supplied."""

    ctx = seed(tmp_path)
    refused = _process(
        ctx,
        ["repo", "propose", ctx["name"], "--item", str(ctx["item_id"]), "--db", str(ctx["db"])],
    )
    assert refused.returncode == 2
    assert "--requested-by" in refused.stderr


def test_a_proposal_with_no_proposer_record_is_refused_by_name(tmp_path: Path) -> None:
    """Every proposal written before this rule is in this state, and it is refused by name."""

    ctx = seed(tmp_path)
    proposal_id = _proposed(ctx)
    assert verify(ctx, proposal_id).returncode == 0
    assert approve(ctx, proposal_id, approved_by="Nour Omar", requested_by="claude-code").returncode == 0

    conn = storage.open_db(ctx["db"])
    try:
        conn.execute("DELETE FROM proposal_proposers WHERE proposal_id = ?", (proposal_id,))
        conn.commit()
    finally:
        conn.close()

    refused = apply(ctx, proposal_id, applied_by="blackbox-applier")
    assert refused.returncode == 2, refused.stdout
    assert "proposer_not_recorded" in refused.stderr, refused.stderr


def test_an_approval_cannot_name_a_proposer_the_proposal_did_not_record(tmp_path: Path) -> None:
    ctx = seed(tmp_path)
    proposal_id = _proposed(ctx, "claude-code")
    assert verify(ctx, proposal_id).returncode == 0

    refused = approve(ctx, proposal_id, approved_by="Nour Omar", requested_by="someone-else")
    assert refused.returncode != 0
    assert "approval_proposer_mismatch" in refused.stderr, refused.stderr


def test_the_record_decides_who_proposed_and_not_the_approval_column(tmp_path: Path) -> None:
    """The column edited to name the applier does not open the gate.

    On master this edit was the whole attack: the separation compared the applier against
    approvals.requested_by, so naming the applier in that column made the applier "not the
    proposer" and the apply proceeded. The record is what the apply reads now, and the
    refusal quotes it.
    """

    ctx = seed(tmp_path)
    proposal_id = _proposed(ctx, "claude-code")
    assert verify(ctx, proposal_id).returncode == 0
    assert approve(ctx, proposal_id, approved_by="Nour Omar", requested_by="claude-code").returncode == 0

    conn = storage.open_db(ctx["db"])
    try:
        conn.execute("UPDATE approvals SET requested_by = 'blackbox-applier'")
        conn.commit()
    finally:
        conn.close()

    laundered = apply(ctx, proposal_id, applied_by="blackbox-applier")
    assert laundered.returncode == 2, laundered.stdout
    assert "approval_proposer_mismatch" in laundered.stderr, laundered.stderr
    assert "claude-code" in laundered.stderr, "the refusal must quote the record"

    # And the proposer itself still cannot apply, because the record has not moved either.
    self_apply = apply(ctx, proposal_id, applied_by="claude-code")
    assert self_apply.returncode == 2, self_apply.stdout
    assert "approval_proposer_mismatch" in self_apply.stderr, self_apply.stderr


def test_a_moved_base_voids_the_proposer_binding_as_it_voids_the_approval(tmp_path: Path) -> None:
    """The proposer is bound to the base it was recorded against, not to the proposal alone."""

    ctx = seed(tmp_path)
    proposal_id = _proposed(ctx, "claude-code")
    assert verify(ctx, proposal_id).returncode == 0

    # Somebody lands a commit on the base the proposal was made against.
    (ctx["src"] / "README.md").write_text("later\n", encoding="utf-8")
    git(["add", "-A"], ctx["src"])
    git(["commit", "-m", "later", "--no-gpg-sign"], ctx["src"])

    # A decision can still be recorded at the new base - that is the approver's act, and it
    # is about the patch, not about who proposed it. What cannot be shown is who proposed
    # this change against this base, because the record is bound to the old one.
    moved = approve(ctx, proposal_id, approved_by="Nour Omar", requested_by="claude-code")
    assert moved.returncode == 0, moved.stderr

    refused = apply(ctx, proposal_id, applied_by="blackbox-applier")
    assert refused.returncode == 2, refused.stdout
    assert "proposal_proposer_binding_mismatch" in refused.stderr, refused.stderr
