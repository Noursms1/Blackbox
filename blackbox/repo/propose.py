"""A proposal carries the evidence an approver needs, not a patch alone.

`docs/REMEDIATION_POLICY.md` gives Approve one job: a named person accepts this exact
patch against this exact base. An approval row can name the patch digest and the base, and
that is all it can name by itself - so the proposal it points at has to hold the rest:
which files the patch touches, what the analysis says depends on them, and how the change
would be verified. Without it the approver is being asked to accept a diff.

The evidence is built from the analysis this tool already made, never from a fresh guess:
the dependency rows of the scan the item came from, resolved against the project's own file
list, with the rows that name no file in the project counted rather than dropped. It holds
no excerpt and no secret: the files are named, not quoted.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from blackbox import governance, linkdigest, storage
from blackbox.repo import gitrunner
from blackbox.repo import intent as intent_mod
from blackbox.repo import render as render_mod
from blackbox.repo.sandbox import _parse_patch_paths
from blackbox.repo.workspace import (
    read_meta,
    resolve_home,
    source_kind_of,
    validate_name,
    workspace_dir,
)

EVIDENCE_SCHEMA = "blackbox.proposal.evidence.v1"

#: How a dependency row's target is read as a file. The analysis records what the source
#: named - a module, a path, a header - so the same file can be named in more than one
#: way; the rule is stated in the evidence rather than left to the reader.
DEPENDENT_RULE = (
    "a dependency row's target names this file when it equals its path, its path without "
    "suffix, its dotted path without suffix, its file name, or its file name without "
    "suffix; anything else is counted as naming no file in this project"
)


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


def _with_replacement(line: str, rendered: str) -> str:
    """Keep everything up to and including the separator, put the rendered value after it."""

    for separator in ("=", ":"):
        if separator in line:
            head, tail = line.split(separator, 1)
            spacing = " " if tail.startswith(" ") else ""
            return head + separator + spacing + rendered
    return rendered


def _make_patch(rel_path: str, original: str, updated: str) -> str:
    """A patch is built in one place: `repo/intent.build_patch`."""

    return intent_mod.build_patch(rel_path, original, updated)


def _names_of(rel_path: str) -> set[str]:
    """Every way the analysis may have named this file in a dependency row."""

    path = Path(rel_path)
    names = {rel_path, path.as_posix(), path.name}
    if path.suffix:
        names.add(rel_path[: -len(path.suffix)])
        names.add(path.stem)
        names.add(".".join(path.with_suffix("").parts))
    return {name for name in names if name}


def _edges(
    conn: Any, *, project_id: int, scan_id: int | None, rel_path: str
) -> dict[str, Any]:
    """What depends on this file, and what this file depends on, from one scan's rows."""

    if scan_id is None:
        return {
            "scan_id": None,
            "rule": DEPENDENT_RULE,
            "count": 0,
            "rows": [],
            "uses": {"count": 0, "rows": []},
            "rows_naming_no_file_in_this_project": 0,
            "note": "the item records no scan, so no dependency rows were read",
        }

    rows = conn.execute(
        "SELECT source, target, dependency_type, language, confidence, evidence_file,"
        " evidence_line FROM dependencies WHERE project_id = ? AND scan_id = ?"
        " ORDER BY source, target",
        (int(project_id), int(scan_id)),
    ).fetchall()
    paths = [
        str(row["path"])
        for row in conn.execute(
            "SELECT path FROM files WHERE project_id = ? ORDER BY path", (int(project_id),)
        ).fetchall()
    ]
    index: dict[str, set[str]] = {}
    for path in paths:
        for name in _names_of(path):
            index.setdefault(name, set()).add(path)

    names = _names_of(rel_path)
    dependents = [
        {
            "path": str(row["source"]),
            "names": str(row["target"]),
            "dependency_type": str(row["dependency_type"]),
            "confidence": float(row["confidence"]),
            "evidence": {"file": row["evidence_file"], "line": row["evidence_line"]},
        }
        for row in rows
        if str(row["source"]) != rel_path and str(row["target"]) in names
    ]
    uses = [
        {
            "names": str(row["target"]),
            "resolves_to": sorted(index.get(str(row["target"]), set())),
            "dependency_type": str(row["dependency_type"]),
            "evidence": {"file": row["evidence_file"], "line": row["evidence_line"]},
        }
        for row in rows
        if str(row["source"]) == rel_path
    ]
    unresolved = sum(1 for row in rows if str(row["target"]) not in index)
    return {
        "scan_id": int(scan_id),
        "rule": DEPENDENT_RULE,
        "count": len(dependents),
        "rows": dependents,
        "uses": {"count": len(uses), "rows": uses},
        "rows_naming_no_file_in_this_project": unresolved,
        "note": (
            "a row that names no file in this project is counted, not resolved: an "
            "import of a library or a builtin is not a file in this tree"
        ),
    }


def _evidence(
    *,
    conn: Any,
    project_id: int,
    item: Any,
    rel_path: str,
    patch_text: str,
    patch_path: Path,
    patch_sha256: str,
    name: str,
    source_root: Path,
    meta: dict[str, Any],
    intent: "intent_mod.Intent | None" = None,
    proposal_id: int | None = None,
) -> dict[str, Any]:
    files = []
    for path in dict.fromkeys(_parse_patch_paths(patch_text)):
        files.append(
            {
                "path": path,
                "in_the_source": (source_root / path).is_file(),
                "change": (
                    "one line replaced"
                    if path == rel_path
                    else "touched by this patch and not by the template that produced it"
                ),
            }
        )

    if intent is not None:
        patch_block: dict[str, Any] = {
            "path": "",
            "sha256": patch_sha256,
            "bytes": len(patch_text.encode("utf-8")),
            "stored": False,
            "note": (
                "no patch file: this proposal is an intent, and the patch is materialised "
                "from the file at verify and apply time. The digest names that patch, not "
                "a file, so an approval covers exactly the bytes that will be applied"
            ),
        }
        command = (
            f"blackbox repo verify --name {name} --proposal {proposal_id}"
            if proposal_id is not None
            else f"blackbox repo verify --name {name} --proposal <this proposal>"
        )
    else:
        patch_block = {
            "path": str(patch_path),
            "sha256": patch_sha256,
            "bytes": len(patch_text.encode("utf-8")),
            "stored": True,
        }
        command = (
            f"blackbox repo verify --name {name} --patch {patch_path}"
            f" --item {int(item['id'])}"
        )

    return {
        "schema": EVIDENCE_SCHEMA,
        "item": {
            "id": int(item["id"]),
            "reason_code": str(item["reason_code"]),
            "title": str(item["title"] or ""),
            "shape": str(item["fingerprint"] or ""),
            "file": rel_path,
            "line": item["last_line"],
        },
        "patch": patch_block,
        "materialisation": intent.evidence() if intent is not None else None,
        "base": {
            "commit": str(meta.get("commit_sha") or ""),
            "source_kind": source_kind_of(source_root),
        },
        "replacement": {
            "kind": render_mod.REDACT_PLACEHOLDER,
            "ref": render_mod.PLACEHOLDER,
            "renderer_version": render_mod.RENDERER_VERSION,
        },
        "files": files,
        "dependents": _edges(
            conn,
            project_id=project_id,
            scan_id=item["last_seen_scan"],
            rel_path=rel_path,
        ),
        "verification": {
            "command": command,
            "compares": (
                "baseline.from_tree on the source and on the sandbox, then "
                "delta.compare between them"
            ),
            "expects": {
                "result": "fixed",
                "item": str(item["fingerprint"] or ""),
                "appeared_findings": 0,
            },
            "refuses": "a comparison that cannot be made is refused, and a refusal is not a pass",
            "does_not": (
                "run the project's tests: a green suite is evidence for the approver, "
                "never authority for the tool"
            ),
        },
        "limits": [
            "the patch content is not reviewed by this tool; the file names are the "
            "analysis's, the change itself is the template's",
            "a real line edit is produced for SEC-SECRET items only; every other reason "
            "code produces a template proposal with no code change",
            (
                "a SEC-SECRET proposal stores no patch: the patch is materialised from the "
                "file at verify and apply time, and a file that changed since the proposal "
                "is refused rather than searched for a nearby line"
                if intent is not None
                else "this proposal stores a patch file, and the patch is what is verified"
            ),
        ],
    }


def evidence_for(conn: Any, proposal_id: int) -> dict[str, Any]:
    """The evidence a proposal carries, for an approver or a report to read."""

    row = conn.execute(
        "SELECT id, evidence_json FROM proposals WHERE id = ?", (int(proposal_id),)
    ).fetchone()
    if row is None:
        raise ProposeError(f"Proposal not found: {proposal_id}", exit_code=2)
    try:
        return json.loads(row["evidence_json"] or "{}")
    except ValueError as exc:
        raise ProposeError(
            f"Proposal {proposal_id} carries evidence that is not a document", exit_code=2
        ) from exc


def _base_sha(source_root: Path, *, home: Path) -> str:
    """The commit this proposal is made against, or the empty string when there is none.

    A source that is not a git repository has no base, and a proposal from one can never be
    applied - apply requires a repository. The record keeps the empty string rather than a
    guess, and the apply refuses that binding by name.
    """

    try:
        result = gitrunner.run_git(
            ["-C", str(source_root), "rev-parse", "HEAD"], home=home, cwd=source_root
        )
    except Exception:
        return ""
    return str(result.stdout or "").strip()


def propose_fix(
    *,
    name: str,
    item_id: int,
    requested_by: str,
    out: Path | None = None,
    db: str | Path | None = None,
) -> dict[str, Any]:
    """Write a proposal, and who proposed it, in one transaction.

    `requested_by` has no default on purpose, for the reason `applied_by` has none: the
    separation of duties is between the thing that proposed and the thing that applied, and
    a rule about who may not be the other cannot be checked against a value nobody had to
    supply. It is refused here - before a patch file, a masked view or a row is written - if
    it is empty or a placeholder, so an empty column default can never stand in for a person
    or a process.
    """

    name = validate_name(name)
    home = resolve_home()
    ws = workspace_dir(home, name)
    meta = read_meta(ws)
    source_root = ws / "source"
    if not source_root.exists():
        raise ProposeError(f"Workspace source not found: {source_root}", exit_code=2)
    problem = governance.proposer_problem(requested_by)
    if problem:
        raise ProposeError(
            f"propose refused: {governance.PROPOSER_NOT_AN_IDENTITY} - {problem}", exit_code=2
        )
    proposer = requested_by.strip()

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

        file_row = conn.execute(
            "SELECT path, language FROM files WHERE id = ?", (int(item["file_id"]),)
        ).fetchone()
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

        reason_code = str(item["reason_code"])
        line_no = int(item["last_line"]) if item["last_line"] is not None else None
        language = str(file_row["language"] or "") or "Environment File"
        # The algorithm names the key generation that made the digest, so a rotation later
        # is visible in the row rather than only in a mismatch. One field for this act: the
        # intent's source identity and its patch digest are made here, together, under the
        # same key.
        digest_alg = linkdigest.current_alg()

        if reason_code == "SEC-SECRET":
            # An intent, not a patch. The replacement is a kind; the patch is built from
            # the file at verify and apply time; and nothing written here carries the
            # value - not the proposal, not a patch file, not the evidence.
            try:
                intent = intent_mod.materialise(
                    source_root=source_root,
                    rel_path=rel_path,
                    line=line_no,
                    language=language,
                    kind=render_mod.REDACT_PLACEHOLDER,
                    ref=render_mod.PLACEHOLDER,
                    alg=digest_alg,
                )
            except intent_mod.IntentError as refused:
                raise ProposeError(str(refused), exit_code=refused.exit_code) from refused
            patch_text = intent.patch_text  # in memory only; never written
            patch_path = Path("")
            sha = intent.digest
            source_sha256 = intent.source_sha256
            source_line = intent.line
            masked_patch = intent.masked_patch
            masked_path: Path | None = None
            if out is not None:
                # What `--out` writes for an intent is the masked view: the same change
                # with the value replaced. It is a thing to read, not a patch to apply,
                # and the proposal is what verify and apply read.
                masked_path = Path(out)
                if masked_path.resolve().is_relative_to(source_root.resolve()):
                    raise ProposeError("Patch output must not be inside source root", exit_code=2)
                masked_path.parent.mkdir(parents=True, exist_ok=True)
                masked_path.write_text(masked_patch, encoding="utf-8")
        else:
            intent = None
            masked_patch = ""
            masked_path = None
            source_sha256 = ""
            source_line = None
            original = target.read_text(encoding="utf-8", errors="replace")
            lines = original.splitlines()
            updated_lines = list(lines)
            if line_no and 1 <= line_no <= len(updated_lines):
                # The replacement is a kind from a closed enum, rendered only where a
                # fixture has shown the edit still parses. A cell that is not proved is a
                # refusal: a repair that breaks the file is a second kind of damage.
                target_line = updated_lines[line_no - 1]
                context = render_mod.context_of(target_line)
                try:
                    rendered = render_mod.render(language, context, render_mod.REDACT_PLACEHOLDER)
                except render_mod.ReplacementNotExpressible as refused:
                    raise ProposeError(str(refused), exit_code=2) from refused
                updated_lines[line_no - 1] = _with_replacement(target_line, rendered)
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

            updated = "\n".join(updated_lines) + (
                "\n" if original.endswith("\n") or not original else ""
            )
            patch_text = _make_patch(rel_path, original, updated)
            # Keyed, because a digest over a patch that carries a real secret is an
            # offline guessing oracle for a weak secret.
            sha = linkdigest.digest(patch_text.encode("utf-8"), alg=digest_alg)

            proposals_dir = ws / "proposals"
            proposals_dir.mkdir(parents=True, exist_ok=True)
            patch_path = Path(out) if out else (proposals_dir / f"{item_id}-{_now_ts()}.patch")
            if patch_path.resolve().is_relative_to(source_root.resolve()):
                raise ProposeError("Patch output must not be inside source root", exit_code=2)
            patch_path.parent.mkdir(parents=True, exist_ok=True)
            patch_path.write_text(patch_text, encoding="utf-8")

        # A Path("") is "." when it is printed, and an empty patch_path is how an intent
        # is recognised. The row records the empty string, never a dot.
        stored_path = "" if intent is not None else str(patch_path)

        evidence = _evidence(
            conn=conn,
            project_id=int(project["id"]),
            item=item,
            rel_path=rel_path,
            patch_text=patch_text,
            patch_path=patch_path,
            patch_sha256=sha,
            name=name,
            source_root=source_root,
            meta=meta,
            intent=intent,
            proposal_id=None,
        )

        conn.execute(
            """
            INSERT INTO proposals(project_id, item_id, scan_id, created_at, status, patch_path, patch_sha256, summary, risk_note, actor, evidence_json, renderer_version, replacement_kind, replacement_ref, digest_alg, source_path, source_line, source_sha256)
            VALUES (?, ?, ?, ?, 'proposed', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                int(project["id"]),
                int(item["id"]),
                int(item["last_seen_scan"]) if item["last_seen_scan"] is not None else None,
                datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                stored_path,
                sha,
                (
                    f"Intent proposal for {reason_code} in {rel_path}: line {source_line}"
                    if intent is not None
                    else f"Template proposal for {reason_code} in {rel_path}"
                ),
                (
                    "Intent-only proposal; the patch is materialised from the file at verify"
                    " and apply time and is not stored."
                    if intent is not None
                    else "Template-based proposal; verify in sandbox before any apply."
                ),
                proposer,
                json.dumps(evidence, sort_keys=True, ensure_ascii=False),
                render_mod.RENDERER_VERSION,
                render_mod.REDACT_PLACEHOLDER,
                render_mod.PLACEHOLDER,
                digest_alg,
                rel_path if intent is not None else "",
                source_line,
                source_sha256,
            ),
        )
        proposal_id = int(conn.execute("SELECT last_insert_rowid()").fetchone()[0])
        # Who proposed it, bound to the proposal, the patch digest and the base - written in
        # the same transaction as the proposal row, so a proposal without a proposer cannot
        # be produced by a crash between the two. `record_proposer` commits, and the proposal
        # row is already on this connection, so both land or neither does.
        try:
            governance.record_proposer(
                conn,
                project_id=int(project["id"]),
                proposal_id=proposal_id,
                patch_sha256=sha,
                base_sha=_base_sha(source_root, home=home),
                proposer=proposer,
            )
        except governance.ApprovalRefused as refused:
            raise ProposeError(
                f"propose refused: {refused.reason} - {refused.detail}", exit_code=2
            ) from refused
        if intent is not None:
            # The evidence names the command that verifies it, and that command names this
            # proposal, which did not have an id until the row existed.
            evidence = _evidence(
                conn=conn,
                project_id=int(project["id"]),
                item=item,
                rel_path=rel_path,
                patch_text=patch_text,
                patch_path=patch_path,
                patch_sha256=sha,
                name=name,
                source_root=source_root,
                meta=meta,
                intent=intent,
                proposal_id=proposal_id,
            )
            conn.execute(
                "UPDATE proposals SET evidence_json = ? WHERE id = ?",
                (json.dumps(evidence, sort_keys=True, ensure_ascii=False), proposal_id),
            )
            conn.commit()
        return {
            "patch_path": stored_path,
            "patch_stored": intent is None,
            "masked_patch": masked_patch,
            "masked_path": str(masked_path) if masked_path is not None else "",
            "sha256": sha,
            "source_sha256": source_sha256,
            "item_id": int(item_id),
            "proposal_id": proposal_id,
            "requested_by": proposer,
            "evidence": evidence,
        }
    finally:
        conn.close()
