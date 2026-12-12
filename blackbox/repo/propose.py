from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from blackbox import storage
from blackbox.repo.workspace import read_meta, resolve_home, validate_name, workspace_dir


class ProposeError(RuntimeError):
    def __init__(self, message: str, *, exit_code: int = 2):
        super().__init__(message)
        self.exit_code = exit_code


def _now_ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sanitize_replacement(line: str) -> str:
    # Conservative: redact value-like assignments / secrets by replacing RHS.
    if "=" in line:
        left = line.split("=", 1)[0]
        return left + "=<REDACTED_SECRET>"
    if ":" in line:
        left = line.split(":", 1)[0]
        return left + ": <REDACTED_SECRET>"
    return "<REDACTED_SECRET>"


def _make_patch(rel_path: str, original: str, updated: str) -> str:
    # Minimal unified diff (single hunk) for full file replacement.
    old_lines = original.splitlines(keepends=True)
    new_lines = updated.splitlines(keepends=True)
    # ensure trailing newline for patch stability
    def norm(lines):
        if not lines:
            return []
        if not lines[-1].endswith("\n"):
            lines = lines[:-1] + [lines[-1] + "\n"]
        return lines
    old_lines = norm(old_lines)
    new_lines = norm(new_lines)
    out = []
    out.append(f"--- a/{rel_path}\n")
    out.append(f"+++ b/{rel_path}\n")
    out.append(f"@@ -1,{len(old_lines)} +1,{len(new_lines)} @@\n")
    for l in old_lines:
        out.append(f"-{l}")
    for l in new_lines:
        out.append(f"+{l}")
    # ensure final newline
    return "".join(out)


def propose_fix(
    *,
    name: str,
    item_id: int,
    out: Path | None = None,
    db: str | Path | None = None,
) -> dict[str, Any]:
    name = validate_name(name)
    home = resolve_home()
    ws = workspace_dir(home, name)
    meta = read_meta(ws)
    source_root = ws / "source"
    if not source_root.exists():
        raise ProposeError(f"Workspace source not found: {source_root}", exit_code=2)

    conn = storage.open_db(db)
    try:
        project = storage.get_project(conn, name)
        if project is None:
            raise ProposeError(f"Project not found in DB: {name}", exit_code=2)
        item = conn.execute("SELECT * FROM update_items WHERE id = ?", (int(item_id),)).fetchone()
        if item is None:
            raise ProposeError(f"Ledger item not found: {item_id}", exit_code=2)
        if int(item["project_id"]) != int(project["id"]):
            raise ProposeError("Ledger item does not belong to this project", exit_code=2)

        file_row = conn.execute("SELECT path FROM files WHERE id = ?", (int(item["file_id"]),)).fetchone()
        if file_row is None:
            raise ProposeError("Ledger item file not found", exit_code=2)
        rel_path = str(file_row["path"])
        # safety: reject bad paths
        if rel_path.startswith("/") or ".." in Path(rel_path).parts or rel_path.startswith(".git/"):
            raise ProposeError("Unsafe item file path", exit_code=2)

        target = (source_root / rel_path).resolve()
        try:
            target.relative_to(source_root.resolve())
        except Exception as exc:
            raise ProposeError("Item file escapes source root", exit_code=2) from exc
        if not target.exists() or not target.is_file():
            raise ProposeError(f"Source file not found: {rel_path}", exit_code=2)

        original = target.read_text(encoding="utf-8", errors="replace")
        lines = original.splitlines()
        line_no = int(item["last_line"]) if item["last_line"] is not None else None
        updated_lines = list(lines)
        if line_no and 1 <= line_no <= len(updated_lines):
            updated_lines[line_no - 1] = _sanitize_replacement(updated_lines[line_no - 1])
        else:
            # fallback: replace first non-empty line containing '=' or ':'
            replaced = False
            for i, l in enumerate(updated_lines):
                if ("=" in l or ":" in l) and l.strip() and not l.strip().startswith("#"):
                    updated_lines[i] = _sanitize_replacement(l)
                    replaced = True
                    break
            if not replaced and updated_lines:
                updated_lines[0] = _sanitize_replacement(updated_lines[0])

        updated = "\n".join(updated_lines) + ("\n" if original.endswith("\n") or not original else "")
        # Build patch; redact secret-bearing old lines in the emitted diff to avoid leaking secrets.
        redacted_original = original
        if str(item["reason_code"]) == "SEC-SECRET" and line_no and 1 <= line_no <= len(lines):
            red_lines = list(lines)
            red_lines[line_no - 1] = _sanitize_replacement(red_lines[line_no - 1])
            redacted_original = "\n".join(red_lines) + ("\n" if original.endswith("\n") or not original else "")
        patch_text = _make_patch(rel_path, redacted_original, updated)
        sha = _sha256_text(patch_text)

        proposals_dir = ws / "proposals"
        proposals_dir.mkdir(parents=True, exist_ok=True)
        patch_path = Path(out) if out else (proposals_dir / f"{item_id}-{_now_ts()}.patch")
        if patch_path.resolve().is_relative_to(source_root.resolve()):
            raise ProposeError("Patch output must not be inside source root", exit_code=2)
        patch_path.parent.mkdir(parents=True, exist_ok=True)
        patch_path.write_text(patch_text, encoding="utf-8")

        conn.execute(
            """
            INSERT INTO proposals(project_id, item_id, scan_id, created_at, status, patch_path, patch_sha256, summary, risk_note, actor)
            VALUES (?, ?, ?, ?, 'proposed', ?, ?, ?, ?, ?)
            """,
            (
                int(project["id"]),
                int(item["id"]),
                int(item["last_seen_scan"]) if item["last_seen_scan"] is not None else None,
                datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                str(patch_path),
                sha,
                f"Template proposal for {item['reason_code']} in {rel_path}",
                "Template-based proposal; verify in sandbox before any apply.",
                "local-user",
            ),
        )
        conn.commit()
        return {"patch_path": str(patch_path), "sha256": sha, "item_id": int(item_id)}
    finally:
        conn.close()
