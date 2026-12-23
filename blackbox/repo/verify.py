from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from blackbox import storage
from blackbox.redact import redact_text
from blackbox.ledger.fingerprint import compute_fingerprint
from blackbox.ledger.mapping import redact_secret
from blackbox.repo.sandbox import Sandbox, SandboxError
from blackbox.repo.workspace import read_meta, resolve_home, validate_name, workspace_dir


class VerifyError(RuntimeError):
    def __init__(self, message: str, *, exit_code: int = 2):
        super().__init__(message)
        self.exit_code = exit_code


def _hash_tree(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted([x for x in root.rglob("*") if x.is_file()]):
        rel = p.relative_to(root).as_posix()
        # ignore .git in hash? source shouldn't have it; sandbox does.
        if rel == ".git" or rel.startswith(".git/"):
            continue
        h.update(rel.encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def _collect_fingerprints(project_path: Path) -> tuple[set[str], dict[str, dict[str, Any]]]:
    from blackbox.ledger.engine import _collect_findings_for_project
    findings, _file_meta, _in_degree, _unmapped = _collect_findings_for_project(project_path)
    fps: set[str] = set()
    details: dict[str, dict[str, Any]] = {}
    for f in findings:
        # The ledger's own identity: the shape the finding is, not where it sat.
        fp = str(
            f.fingerprint
            or compute_fingerprint(f.reason_code.value, f.file_path, f.excerpt)
        )
        fps.add(fp)
        details[fp] = {
            "reason_code": f.reason_code.value,
            "file_path": f.file_path,
            "line": f.line,
            "title": f.title,
            "excerpt": redact_secret(f.excerpt or ""),
        }
    return fps, details


def _run_verify_scan(sandbox_path: Path, *, project_name: str = "sandbox") -> tuple[set[str], dict[str, dict[str, Any]]]:
    # Hook point for tests/timeouts. Must be called by verify_patch.
    return _collect_fingerprints(sandbox_path)


def verify_patch(
    *,
    name: str,
    patch_path: Path,
    against_item_id: int | None = None,
    db: str | Path | None = None,
) -> dict[str, Any]:
    name = validate_name(name)
    home = resolve_home()
    ws = workspace_dir(home, name)
    source_root = ws / "source"
    if not source_root.exists():
        raise VerifyError(f"Workspace source not found: {source_root}", exit_code=2)

    patch_path = Path(patch_path)
    if not patch_path.exists() or not patch_path.is_file():
        raise VerifyError(f"Patch not found: {patch_path}", exit_code=2)

    conn = storage.open_db(db)
    try:
        project = storage.get_project(conn, name)
        if project is None:
            raise VerifyError(f"Project not found in DB: {name}", exit_code=2)

        target_fp = None
        target_item = None
        if against_item_id is not None:
            item = conn.execute("SELECT * FROM update_items WHERE id = ?", (int(against_item_id),)).fetchone()
            if item is None:
                raise VerifyError(f"Ledger item not found: {against_item_id}", exit_code=2)
            if int(item["project_id"]) != int(project["id"]):
                raise VerifyError("Ledger item does not belong to this project", exit_code=2)
            target_item = dict(item)
            target_fp = str(item["fingerprint"])

        before_hash = _hash_tree(source_root)
        before_fps, before_details = _collect_fingerprints(source_root)

        try:
            with Sandbox(source_root, home=home) as sb:
                sb.apply_patch(patch_path)
                try:
                    after_fps, after_details = _run_verify_scan(sb.path, project_name=name)  # type: ignore[arg-type]
                except TimeoutError as exc:
                    raise VerifyError("Verification timed out", exit_code=5) from exc
        except SandboxError as exc:
            raise VerifyError(str(exc), exit_code=exc.exit_code) from exc

        after_hash = _hash_tree(source_root)
        if after_hash != before_hash:
            raise VerifyError("Source changed during verify (forbidden)", exit_code=1)

        new_fps = sorted(after_fps - before_fps)
        removed_fps = sorted(before_fps - after_fps)
        new_findings = [after_details[fp] for fp in new_fps if fp in after_details]
        removed_findings = [before_details[fp] for fp in removed_fps if fp in before_details]

        target_gone = (target_fp not in after_fps) if target_fp else (len(removed_fps) > 0)
        target_still_present = (target_fp in after_fps) if target_fp else False

        if new_fps:
            result = "regressed"
        elif target_fp and target_still_present:
            result = "not_fixed"
        elif target_fp and target_gone:
            result = "fixed"
        elif removed_fps and not new_fps:
            result = "fixed"
        else:
            result = "not_fixed"

        summary = f"verify {result}: new={len(new_fps)} removed={len(removed_fps)}"
        conn.execute(
            """
            INSERT INTO verifications(project_id, item_id, scan_id_before, scan_id_after, created_at, result, exit_code, summary, details_json, actor)
            VALUES (?, ?, ?, NULL, ?, ?, 0, ?, ?, ?)
            """,
            (
                int(project["id"]),
                int(against_item_id) if against_item_id is not None else None,
                None,
                storage.utc_now(),
                result,
                summary,
                redact_text(
                    json.dumps(
                        {"new_findings": new_findings, "removed_findings": removed_findings},
                        ensure_ascii=False,
                    )
                ),
                "local-user",
            ),
        )
        conn.commit()

        return {
            "result": result,
            "new_findings": new_findings,
            "removed_findings": removed_findings,
            "summary": summary,
        }
    finally:
        conn.close()
