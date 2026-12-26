"""The patch for a secret is materialised from the live file, and never stored.

A patch for a `SEC-SECRET` item carries the secret. A stored patch is an artefact: it gets
copied, backed up, indexed, attached to a ticket. So the proposal stores the intent - the
replacement kind, its reference, and the source it was made against - and the patch is
built at validate and apply time from the file as it is then.

What these tests hold, in the order the code refuses:

- propose stores no patch text and writes no patch file, and no artefact it writes holds
  the value;
- the source identity is checked first, and a file that changed refuses `stale_source`
  rather than searching for a nearby line;
- the detector runs again on the span, and a span with no secret is `secret_not_found`
  while a span with two is `multiple_secrets_in_span`;
- the edited file must parse;
- the digest is the digest of the materialised patch, so an approval covers exactly the
  bytes that will be applied;
- an apply that fails puts the tree back, byte for byte and hash for hash;
- and propose, verify and apply work end to end on a real secret - the integration test
  that is the only thing that lets anyone say apply works for `SEC-SECRET`.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from blackbox import governance, linkdigest, storage
from blackbox.repo import intent as intent_mod
from blackbox.repo import render as render_mod
from blackbox.repo.apply import ApplyError, apply_proposal
from blackbox.repo.propose import ProposeError, propose_fix
from blackbox.repo.verify import VerifyError, verify_patch
from blackbox.scan import scan_project

SECRET = "SuperSecret123"


def git(args: list[str], cwd: Path) -> str:
    result = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {result.stderr}")
    return (result.stdout or "").strip()


def seed(
    tmp_path: Path,
    content: str = f"password={SECRET}\n",
    *,
    name: str = "demo",
    filename: str = "config.ini",
) -> dict:
    """A git workspace, a scan, and the SEC-SECRET item the scan found."""

    home = tmp_path / "home"
    db = home / "blackbox.db"
    ws = home / "workspaces" / name
    src = ws / "source"
    src.mkdir(parents=True)
    (src / filename).write_text(content, encoding="utf-8")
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


def approve(ctx: dict, proposal_id: int, digest: str) -> int:
    conn = storage.open_db(ctx["db"])
    try:
        return int(
            governance.record(
                conn,
                project_id=ctx["project_id"],
                action="apply",
                target_type="proposal",
                target_id=proposal_id,
                patch_sha256=digest,
                base_sha=git(["rev-parse", "HEAD"], ctx["src"]),
                approved_by="Nour Omar",
                requested_by="blackbox",
                scope={"item_ids": [ctx["item_id"]]},
                # The approval must name the same generation the proposal's patch digest
                # was made under, or apply refuses approval_digest_alg_mismatch.
                digest_alg=linkdigest.current_alg(),
            )["id"]
        )
    finally:
        conn.close()


def tree_hash(root: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix()
        if rel == ".git" or rel.startswith(".git/"):
            continue
        digest.update(rel.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def artefacts_holding(ctx: dict, value: str) -> list[str]:
    """Every file this run wrote that carries the value, outside the source's own history."""

    found: list[str] = []
    for path in ctx["home"].rglob("*"):
        if not path.is_file():
            continue
        parts = path.relative_to(ctx["home"]).parts
        if ".git" in parts:
            # The commit the fixture made before the run is the source's own history; a
            # build that keeps the value in *new* objects would show up in the applied
            # commit, which is checked separately by `git grep` below.
            continue
        try:
            if value.encode() in path.read_bytes():
                found.append(str(path.relative_to(ctx["home"])))
        except OSError:
            continue
    return found


def test_propose_verify_apply_on_a_real_secret(tmp_path: Path) -> None:
    """Propose, then verify, then apply, on the real functions against a real secret."""

    ctx = seed(tmp_path)

    proposed = propose_fix(name=ctx["name"], item_id=ctx["item_id"], requested_by="blackbox", db=ctx["db"])
    assert proposed["patch_stored"] is False
    assert proposed["patch_path"] == ""

    verified = verify_patch(name=ctx["name"], proposal_id=proposed["proposal_id"], db=ctx["db"])
    assert verified["result"] == "fixed", verified
    assert verified["patch_sha256"] == proposed["sha256"]

    approve(ctx, proposed["proposal_id"], proposed["sha256"])

    applied = apply_proposal(actor="test-applier", 
        name=ctx["name"], proposal_id=proposed["proposal_id"], yes=True, db=ctx["db"]
    )
    assert applied["status"] == "applied"
    assert applied["patch_sha256"] == proposed["sha256"]

    # The value is gone from the file, and the fix is real: a fresh scan of the applied
    # tree finds no SEC-SECRET item at all.
    assert (ctx["src"] / "config.ini").read_text(encoding="utf-8") == (
        "password=REDACTED_SECRET\n"
    )
    assert git(["rev-parse", "HEAD"], ctx["src"]) == applied["apply_commit_sha"]
    assert git(["status", "--porcelain"], ctx["src"]) == ""
    rescanned = tmp_path / "rescan.db"
    scan_project(ctx["src"], project_name="after", db=rescanned)
    conn = storage.open_db(rescanned)
    try:
        remaining = conn.execute(
            "SELECT COUNT(*) FROM update_items WHERE reason_code='SEC-SECRET'"
        ).fetchone()[0]
    finally:
        conn.close()
    assert remaining == 0

    # The applied commit carries no secret; the commit it was made from still does, which
    # is the source's own history and not something this build wrote.
    grep = subprocess.run(
        ["git", "grep", "-n", SECRET, "HEAD"], cwd=str(ctx["src"]), capture_output=True, text=True
    )
    assert grep.returncode == 1, grep.stdout
    base = subprocess.run(
        ["git", "grep", "-n", SECRET, applied["base_sha"]],
        cwd=str(ctx["src"]),
        capture_output=True,
        text=True,
    )
    assert base.returncode == 0, "the fixture's own commit should still hold the value"


def test_no_artefact_this_build_writes_carries_the_secret(tmp_path: Path) -> None:
    ctx = seed(tmp_path)

    proposed = propose_fix(name=ctx["name"], item_id=ctx["item_id"], requested_by="blackbox", db=ctx["db"])
    verify_patch(name=ctx["name"], proposal_id=proposed["proposal_id"], db=ctx["db"])
    approve(ctx, proposed["proposal_id"], proposed["sha256"])
    apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=proposed["proposal_id"], yes=True, db=ctx["db"])

    holding = artefacts_holding(ctx, SECRET)
    assert holding == [], f"the value is in {holding}"

    conn = storage.open_db(ctx["db"])
    try:
        rows = conn.execute(
            "SELECT patch_path, evidence_json, summary, risk_note FROM proposals"
        ).fetchall()
        assert rows, "no proposal was written"
        for row in rows:
            assert str(row["patch_path"] or "") == ""
            assert SECRET not in (row["evidence_json"] or "")
            assert SECRET not in (row["summary"] or "")
        for row in conn.execute("SELECT details_json, summary FROM verifications"):
            assert SECRET not in (row["details_json"] or "")
            assert SECRET not in (row["summary"] or "")
        for row in conn.execute("SELECT detail FROM audit_log"):
            assert SECRET not in (row["detail"] or "")
    finally:
        conn.close()

    assert SECRET.encode() not in Path(ctx["db"]).read_bytes()
    assert SECRET not in proposed["masked_patch"]


def test_a_changed_file_refuses_stale_source(tmp_path: Path) -> None:
    ctx = seed(tmp_path)
    proposed = propose_fix(name=ctx["name"], item_id=ctx["item_id"], requested_by="blackbox", db=ctx["db"])

    # One line above the secret: the line number still points at a value, and the value
    # is still a secret. A tool that searched for a nearby line would edit it happily.
    config = ctx["src"] / "config.ini"
    config.write_text(f"# a comment added after the proposal\npassword={SECRET}\n", encoding="utf-8")
    head_before = git(["rev-parse", "HEAD"], ctx["src"])

    with pytest.raises(VerifyError) as refused:
        verify_patch(name=ctx["name"], proposal_id=proposed["proposal_id"], db=ctx["db"])
    assert "stale_source" in str(refused.value)
    assert "nearby line" in str(refused.value)

    with pytest.raises(ApplyError) as refused_apply:
        apply_proposal(actor="test-applier", 
            name=ctx["name"], proposal_id=proposed["proposal_id"], yes=True, db=ctx["db"]
        )
    assert "stale_source" in str(refused_apply.value)

    assert git(["rev-parse", "HEAD"], ctx["src"]) == head_before
    assert SECRET in config.read_text(encoding="utf-8")


def test_the_detector_refuses_a_span_with_no_secret(tmp_path: Path) -> None:
    """A proposal is a claim about a line, and the claim is checked, not remembered."""

    ctx = seed(tmp_path, content=f"# config\nusername=admin\npassword={SECRET}\n")
    # The ledger says line 3; a stale row says line 2, which holds no secret.
    conn = storage.open_db(ctx["db"])
    try:
        conn.execute("UPDATE update_items SET last_line = 2 WHERE id = ?", (ctx["item_id"],))
        conn.commit()
    finally:
        conn.close()

    with pytest.raises(ProposeError) as refused:
        propose_fix(name=ctx["name"], item_id=ctx["item_id"], requested_by="blackbox", db=ctx["db"])
    assert "secret_not_found" in str(refused.value)


def test_the_detector_refuses_two_secrets_in_one_span(tmp_path: Path) -> None:
    ctx = seed(tmp_path, content="password=abc123 token=xyz789\n")

    with pytest.raises(ProposeError) as refused:
        propose_fix(name=ctx["name"], item_id=ctx["item_id"], requested_by="blackbox", db=ctx["db"])
    assert "multiple_secrets_in_span" in str(refused.value)


def test_a_span_that_stops_being_a_secret_is_refused_at_verify_time(
    tmp_path: Path, monkeypatch
) -> None:
    """The detector that reads the span at verify time is not the one that wrote the row."""

    ctx = seed(tmp_path)
    proposed = propose_fix(name=ctx["name"], item_id=ctx["item_id"], requested_by="blackbox", db=ctx["db"])

    real_find = intent_mod.find_secret_spans
    monkeypatch.setattr(intent_mod, "find_secret_spans", lambda text, **kw: [])

    with pytest.raises(VerifyError) as refused:
        verify_patch(name=ctx["name"], proposal_id=proposed["proposal_id"], db=ctx["db"])
    assert "secret_not_found" in str(refused.value)
    monkeypatch.setattr(intent_mod, "find_secret_spans", real_find)


def test_the_edited_file_must_parse(tmp_path: Path, monkeypatch) -> None:
    ctx = seed(tmp_path, content=f'password = "{SECRET}"\n', filename="app.py")

    def broken_render(language: str, context: str, kind: str) -> str:
        return "return"  # `password = return` is a syntax error, and the parser says so

    monkeypatch.setattr(render_mod, "render", broken_render)

    with pytest.raises(ProposeError) as refused:
        propose_fix(name=ctx["name"], item_id=ctx["item_id"], requested_by="blackbox", db=ctx["db"])
    assert "output_does_not_parse" in str(refused.value)


def test_a_failed_apply_puts_the_tree_back(tmp_path: Path, monkeypatch) -> None:
    ctx = seed(tmp_path)
    proposed = propose_fix(name=ctx["name"], item_id=ctx["item_id"], requested_by="blackbox", db=ctx["db"])
    verify_patch(name=ctx["name"], proposal_id=proposed["proposal_id"], db=ctx["db"])
    approve(ctx, proposed["proposal_id"], proposed["sha256"])

    before_bytes = (ctx["src"] / "config.ini").read_bytes()
    before_hash = tree_hash(ctx["src"])
    head_before = git(["rev-parse", "HEAD"], ctx["src"])

    import blackbox.repo.apply as apply_mod

    real_run = apply_mod._run_git

    def failing_run(args, *, home, cwd, input_text=None):
        if "commit" in args:
            raise apply_mod.GitError("simulated failure after the patch was written")
        return real_run(args, home=home, cwd=cwd, input_text=input_text)

    monkeypatch.setattr(apply_mod, "_run_git", failing_run)

    with pytest.raises(ApplyError) as failed:
        apply_proposal(actor="test-applier", 
            name=ctx["name"], proposal_id=proposed["proposal_id"], yes=True, db=ctx["db"]
        )
    assert "apply_failed_and_the_tree_was_not_restored" not in str(failed.value)

    assert (ctx["src"] / "config.ini").read_bytes() == before_bytes
    assert tree_hash(ctx["src"]) == before_hash
    assert git(["rev-parse", "HEAD"], ctx["src"]) == head_before
    assert git(["branch", "--list", "blackbox/apply/*"], ctx["src"]) == ""


def test_a_masked_view_is_not_a_patch_this_build_will_verify(tmp_path: Path) -> None:
    ctx = seed(tmp_path)
    proposed = propose_fix(name=ctx["name"], item_id=ctx["item_id"], requested_by="blackbox", db=ctx["db"])
    view = tmp_path / "masked.patch"
    view.write_text(proposed["masked_patch"], encoding="utf-8")

    with pytest.raises(VerifyError) as refused:
        verify_patch(
            name=ctx["name"],
            patch_path=view,
            proposal_id=proposed["proposal_id"],
            db=ctx["db"],
        )
    assert "proposal_is_an_intent" in str(refused.value)


def test_the_approval_must_name_the_materialised_patch(tmp_path: Path) -> None:
    ctx = seed(tmp_path)
    proposed = propose_fix(name=ctx["name"], item_id=ctx["item_id"], requested_by="blackbox", db=ctx["db"])
    verify_patch(name=ctx["name"], proposal_id=proposed["proposal_id"], db=ctx["db"])
    approve(ctx, proposed["proposal_id"], "0" * 64)

    with pytest.raises(ApplyError) as refused:
        apply_proposal(actor="test-applier", 
            name=ctx["name"], proposal_id=proposed["proposal_id"], yes=True, db=ctx["db"]
        )
    assert "approval_patch_mismatch" in str(refused.value)
    assert SECRET in (ctx["src"] / "config.ini").read_text(encoding="utf-8")


def test_materialise_is_deterministic(tmp_path: Path) -> None:
    """The same file gives the same patch and the same digest: an approval can be re-checked."""

    ctx = seed(tmp_path)
    first = propose_fix(name=ctx["name"], item_id=ctx["item_id"], requested_by="blackbox", db=ctx["db"])
    conn = storage.open_db(ctx["db"])
    try:
        row = conn.execute(
            "SELECT * FROM proposals WHERE id = ?", (first["proposal_id"],)
        ).fetchone()
        again = intent_mod.from_proposal(conn, proposal=row, source_root=ctx["src"])
    finally:
        conn.close()

    assert again.patch_text == intent_mod.from_proposal(
        storage.open_db(ctx["db"]), proposal=row, source_root=ctx["src"]
    ).patch_text
    assert again.digest == first["sha256"]
    assert SECRET in again.patch_text  # in memory, and that is the point
    assert SECRET not in again.masked_patch


def test_a_rotated_key_refuses_the_intent_by_name(tmp_path: Path) -> None:
    """The identity shares the patch's generation: a rotation voids both, on purpose.

    An approval binds a patch digest made under the old key, so a rotation voids the
    approval too. An intent that outlived its approval would be checkable against a file
    and not applicable, which is a worse state than one that must be proposed again.
    """

    ctx = seed(tmp_path)
    proposed = propose_fix(name=ctx["name"], item_id=ctx["item_id"], requested_by="blackbox", db=ctx["db"])
    verify_patch(name=ctx["name"], proposal_id=proposed["proposal_id"], db=ctx["db"])
    approve(ctx, proposed["proposal_id"], proposed["sha256"])

    linkdigest.rotate()

    with pytest.raises(VerifyError) as refused:
        verify_patch(name=ctx["name"], proposal_id=proposed["proposal_id"], db=ctx["db"])
    assert "digest_key_rotated" in str(refused.value)
    # Not accused of changing: the file is exactly the file the proposal was made against.
    assert "stale_source" not in str(refused.value)

    with pytest.raises(ApplyError) as refused_apply:
        apply_proposal(actor="test-applier", 
            name=ctx["name"], proposal_id=proposed["proposal_id"], yes=True, db=ctx["db"]
        )
    assert "digest_key_rotated" in str(refused_apply.value)
    assert SECRET in (ctx["src"] / "config.ini").read_text(encoding="utf-8")
