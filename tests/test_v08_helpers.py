from __future__ import annotations

import hashlib
import os
import subprocess
from pathlib import Path

from blackbox import storage
from blackbox import linkdigest
from blackbox.repo.render import PLACEHOLDER, REDACT_PLACEHOLDER, RENDERER_VERSION


def git(args: list[str], cwd: Path, env: dict | None = None) -> str:
    r = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, env=env)
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {r.stderr}\n{r.stdout}")
    return (r.stdout or "").strip()


def init_git_repo(src: Path) -> None:
    src.mkdir(parents=True, exist_ok=True)
    (src / "config.ini").write_text("password=SuperSecret123\n", encoding="utf-8")
    git(["init", "-b", "master"], src)
    git(["config", "user.email", "t@t.local"], src)
    git(["config", "user.name", "Test"], src)
    git(["add", "-A"], src)
    git(["commit", "-m", "init", "--no-gpg-sign"], src)


def seed_workspace(tmp_path: Path, *, name: str = "demo") -> tuple[Path, Path, Path]:
    """Return (home, db, src)."""
    home = tmp_path / "home"
    db = home / "blackbox.db"
    ws = home / "workspaces" / name
    src = ws / "source"
    init_git_repo(src)
    (ws / "logs").mkdir(parents=True, exist_ok=True)
    (ws / "meta.json").write_text(
        f'{{"name":"{name}","source_type":"git","source_ref":"local","commit_sha":null}}\n',
        encoding="utf-8",
    )
    return home, db, src


def seed_project_and_item(home: Path, db: Path, name: str, src: Path) -> tuple[int, int]:
    from blackbox.scan import scan_project

    scan_project(src, project_name=name, db=db)
    conn = storage.open_db(db)
    try:
        row = conn.execute("SELECT id FROM projects WHERE name=?", (name,)).fetchone()
        project_id = int(row["id"])
        conn.execute(
            "UPDATE projects SET workspace_path=?, source_ref='local', source_type='git' WHERE id=?",
            (str(src.parent.parent), project_id),  # workspace_path = ws
        )
        conn.commit()
        item = conn.execute(
            "SELECT id FROM update_items WHERE project_id=? AND reason_code='SEC-SECRET' ORDER BY id LIMIT 1",
            (project_id,),
        ).fetchone()
        if item is None:
            item = conn.execute("SELECT id FROM update_items WHERE project_id=? ORDER BY id LIMIT 1", (project_id,)).fetchone()
        assert item is not None, "no update_items seeded"
        return project_id, int(item["id"])
    finally:
        conn.close()


def make_patch(text: str) -> str:
    return text


def fixed_patch() -> str:
    return (
        "--- a/config.ini\n"
        "+++ b/config.ini\n"
        "@@ -1 +1 @@\n"
        "-password=SuperSecret123\n"
        "+password=${DB_PASSWORD}\n"
    )


def bad_patch_path_traversal() -> str:
    return (
        "--- a/../evil.txt\n"
        "+++ b/../evil.txt\n"
        "@@ -0,0 +1 @@\n"
        "+pwned\n"
    )


def patch_touching_gitignore() -> str:
    return (
        "--- a/.gitignore\n"
        "+++ b/.gitignore\n"
        "@@ -0,0 +1 @@\n"
        "+secret.txt\n"
    )


def patch_touching_gitattributes() -> str:
    return (
        "--- a/.gitattributes\n"
        "+++ b/.gitattributes\n"
        "@@ -0,0 +1 @@\n"
        "+* filter=lfs\n"
    )


def patch_touching_gitmodules() -> str:
    return (
        "--- a/.gitmodules\n"
        "+++ b/.gitmodules\n"
        "@@ -0,0 +1 @@\n"
        "+[submodule \"x\"]\n"
    )


def patch_touching_dotgit() -> str:
    return (
        "--- a/.git/config\n"
        "+++ b/.git/config\n"
        "@@ -0,0 +1 @@\n"
        "+evil=1\n"
    )


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def insert_proposal(
    conn,
    *,
    project_id: int,
    item_id: int,
    patch_path: Path,
    patch_text: str,
    status: str = "proposed",
    digest_alg: str | None = None,
    proposer: str = "blackbox",
    base_sha: str = "",
) -> int:
    """A proposal row as this build writes one: a keyed digest and a replacement kind.

    The caller must have BLACKBOX_HOME pointing at the test home before calling, because the
    keyed digest reads the key from there.
    """

    # A new row records the key generation that made its digest, so a rotation is visible in
    # the row rather than only in a mismatch (see test_v179).
    digest_alg = digest_alg or linkdigest.current_alg()
    sha = linkdigest.digest(patch_text.encode("utf-8"), alg=digest_alg)
    cur = conn.execute(
        """
        INSERT INTO proposals(project_id, item_id, scan_id, created_at, status, patch_path, patch_sha256, summary, risk_note, actor, renderer_version, replacement_kind, replacement_ref, digest_alg)
        VALUES (?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            project_id, item_id, "2026-01-01T00:00:00Z", status, str(patch_path), sha,
            "test proposal", "test", "tester", RENDERER_VERSION,
            REDACT_PLACEHOLDER, PLACEHOLDER, digest_alg,
        ),
    )
    proposal_id = int(cur.lastrowid)
    # Who proposed it, where the product writes it: the proposal row and its proposer
    # binding land together, and an apply reads the binding rather than a value a caller
    # supplies. `base_sha` is the source's HEAD when the caller knows it.
    from blackbox import governance

    governance.record_proposer(
        conn,
        project_id=project_id,
        proposal_id=proposal_id,
        patch_sha256=sha,
        base_sha=base_sha,
        proposer=proposer,
    )
    conn.commit()
    return proposal_id


def seed_verification_state(conn, *, project_id: int, proposal_id: int | None, item_id: int, result: str) -> int:
    """Seed a verification *state* a refusal test needs. Not a way to create a verification.

    The real writer is `blackbox.repo.verify.verify_patch`, which records the proposal it
    verified and the patch digest; `tests/test_v172_the_verification_names_its_proposal.py`
    walks that path end to end, and every test that starts from a ready apply gets its row
    from there. What is left here is a refusal state - `not_fixed` or `regressed` on an
    otherwise ready proposal - which the real path cannot be made to produce without a
    contrived patch. It refuses `fixed`, so no test can pass on a hand-written fix.
    """

    if result == "fixed":
        raise AssertionError(
            "a fixed verification must come from verify_patch, not from a fixture: see "
            "tests/test_v172_the_verification_names_its_proposal.py"
        )
    cur = conn.execute(
        """
        INSERT INTO verifications(proposal_id, project_id, item_id, scan_id_before, scan_id_after, created_at, result, exit_code, summary, details_json, actor)
        VALUES (?, ?, ?, NULL, NULL, ?, ?, 0, ?, '{}', ?)
        """,
        (proposal_id, project_id, item_id, "2026-01-01T00:00:00Z", result, f"verify {result}", "tester"),
    )
    conn.commit()
    return int(cur.lastrowid)


def seed_ready_apply(tmp_path: Path, *, name: str = "demo", patch_text: str | None = None):
    """Seed git workspace + project + item + proposal + fixed verification. Returns dict."""
    home, db, src = seed_workspace(tmp_path, name=name)
    project_id, item_id = seed_project_and_item(home, db, name, src)
    # The keyed digest reads the key from BLACKBOX_HOME, so it is set before any row is
    # written rather than only around the verify call.
    os.environ["BLACKBOX_HOME"] = str(home)
    patch_text = patch_text or fixed_patch()
    patch_path = tmp_path / "fix.patch"
    patch_path.write_text(patch_text, encoding="utf-8")
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=src, capture_output=True, text=True, check=True
    ).stdout.strip()
    conn = storage.open_db(db)
    try:
        proposal_id = insert_proposal(
            conn,
            project_id=project_id,
            item_id=item_id,
            patch_path=patch_path,
            patch_text=patch_text,
            proposer="blackbox",
            base_sha=head,
        )
    finally:
        conn.close()
    # The fixed verification comes from the real verifier, so every test that starts from a
    # ready apply starts from a row the product wrote and linked.
    from blackbox.repo.verify import verify_patch

    previous_home = os.environ.get("BLACKBOX_HOME")
    os.environ["BLACKBOX_HOME"] = str(home)
    try:
        verified = verify_patch(
            name=name, patch_path=patch_path, proposal_id=proposal_id, db=db
        )
    finally:
        if previous_home is None:
            os.environ.pop("BLACKBOX_HOME", None)
        else:
            os.environ["BLACKBOX_HOME"] = previous_home
    if verified["result"] != "fixed":
        raise AssertionError(
            f"the seeded fix did not verify as fixed: {verified['result']}"
        )
    conn = storage.open_db(db)
    try:
        verification_id = int(
            conn.execute(
                "SELECT id FROM verifications WHERE proposal_id = ? ORDER BY id DESC LIMIT 1",
                (proposal_id,),
            ).fetchone()[0]
        )
        # An apply needs an approval row naming a person, this patch and this base
        # (docs/REMEDIATION_POLICY.md). The seed records one so a test about apply
        # tests apply; a test about the gate records none, or records the wrong one.
        from blackbox import governance

        head = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=src, capture_output=True, text=True, check=True
        ).stdout.strip()
        approval_id = governance.record(
            conn,
            project_id=project_id,
            action="apply",
            target_type="proposal",
            target_id=proposal_id,
            patch_sha256=linkdigest.digest(
                patch_text.encode("utf-8"), alg=linkdigest.current_alg()
            ),
            base_sha=head,
            approved_by="Nour Omar",
            requested_by="blackbox",
            scope={"item_ids": [item_id]},
            digest_alg=linkdigest.current_alg(),
        )["id"]
    finally:
        conn.close()
    return {
        "home": home, "db": db, "src": src, "name": name,
        "project_id": project_id, "item_id": item_id,
        "proposal_id": proposal_id, "verification_id": verification_id,
        "approval_id": approval_id,
        "patch_path": patch_path, "patch_text": patch_text,
    }
