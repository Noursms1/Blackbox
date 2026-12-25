from __future__ import annotations

import getpass
import os
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from blackbox.adapters import default_registry
from blackbox.compatibility import analyse_compatibility
from blackbox.detector import detect_file
from blackbox.graph import build_dependency_graph
from blackbox.identity import SHAPE_SCHEME, method_of
from blackbox.fileoutcome import (
    ANALYSED,
    DISCOVERY_ONLY,
    NOT_ANALYSED,
    REASON_ANALYSIS_ERROR,
    READ_AS_TEXT,
    REASON_BINARY,
    REASON_OVER_BUDGET,
    REASON_UNKNOWN_LANGUAGE,
    REASON_UNREADABLE,
    FileOutcome,
)
from blackbox.ledger import identity as ledger_identity
from blackbox.ledger.fingerprint import compute_fingerprint, legacy_identity_key
from blackbox.ledger.mapping import (
    is_config_file,
    is_sec_inject_rule,
    iter_secret_findings,
    map_compatibility_finding,
    redact_secret,
)
from blackbox.ledger.reasons import ReasonCode, get_reason_def
from blackbox.ledger.state import UpdateStatus, can_auto_reopen
from blackbox.models import FileRecord, serialise
from blackbox.reader import read_text
from blackbox.symbols import extract_symbols

#: The largest text the text rules read. A file over it was read by nothing, so its
#: record says so rather than leaving the reason empty.
TEXT_BUDGET_BYTES = 1024 * 1024
from blackbox.scoring import (
    centrality_for as _centrality_for,
    exposure_for as _exposure_for,
    priority_score as _priority,
)
from blackbox.scanner import IGNORED_DIRECTORIES, sha256_file
from blackbox.vb6 import VB6_CODE_LANGUAGES, build_reference_edges, companion_edges
from blackbox.paths import Walk, walk_source_files

Clock = Callable[[], str]


@dataclass
class Finding:
    file_path: str
    reason_code: ReasonCode
    title: str
    severity: int
    confidence: float
    line: int | None
    excerpt: str
    evidence_id: str | None = None
    # Written by `blackbox.ledger.identity.assign` before the finding reaches the
    # database. They are the row's identity, not a hint: see that module for why
    # the place is in the id only when the content could not separate two items.
    fingerprint: str | None = None
    identity_shape: str | None = None
    identity_status: str = "unique"
    identity_occurrences: int = 1
    # The nearest definition at or above the line, which the shape already uses.
    # It is kept here too because a delta groups an edit by the place it happened
    # in, and a shape alone cannot say which definition that was.
    method: str = ""


def default_actor() -> str:
    for value in (os.environ.get("BLACKBOX_ACTOR"),):
        if value and value.strip():
            return value.strip()
    try:
        name = getpass.getuser()
        if name:
            return name
    except Exception:
        pass
    return "unknown"


def resolve_actor(explicit_actor: str | None = None) -> str:
    if explicit_actor and explicit_actor.strip():
        return explicit_actor.strip()
    return default_actor()


def _walk(project_path: Path) -> Walk:
    return walk_source_files(project_path)


def _line_at(text: str, line_no: int) -> str:
    lines = text.splitlines()
    if 1 <= line_no <= len(lines):
        return " ".join(lines[line_no - 1].strip().split())[:180]
    return ""


@dataclass
class Collection:
    """One collection pass, including what it could not read.

    The findings are what the ledger reconciles; ``outcomes`` is what a later
    comparison needs, because a finding that is absent from a file nobody read
    is not a fixed finding. The two travel together so a caller cannot take one
    and leave the other behind.
    """

    findings: list[Finding]
    file_meta: dict[str, dict[str, Any]]
    in_degree: dict[str, int]
    unmapped: int
    outcomes: dict[str, FileOutcome]
    # The directories the walk did not enter, with the rule that stopped it. A
    # comparison needs them to tell a file that was removed from a file that
    # moved into a directory nothing looked at.
    pruned: list[dict[str, str]] = field(default_factory=list)


def collect_with_outcomes(project_path: Path) -> Collection:
    """Collect every finding, and record what the pass did with every file."""
    registry = default_registry()
    walk = _walk(project_path)
    paths = walk.files
    files: list[FileRecord] = []
    findings: list[Finding] = []
    outcomes: dict[str, FileOutcome] = {}
    unmapped = 0
    file_meta: dict[str, dict[str, Any]] = {}
    all_deps: list[Any] = []
    # The nearest definition above a finding is part of its identity, so the
    # symbols of every text file are read once, here, where the text already is.
    symbols: list[dict[str, Any]] = []
    vb6_texts: dict[str, str] = {}
    vb6_languages: dict[str, str] = {}

    # First pass: collect file metadata and per-file findings.
    for path in paths:
        relative = path.relative_to(project_path).as_posix()
        try:
            detection = detect_file(path)
            record = FileRecord(
                path=relative,
                extension=str(detection["extension"]),
                language=str(detection["language"]),
                category=str(detection["category"]),
                size_bytes=path.stat().st_size,
                legacy=bool(detection["legacy"]),
                binary=bool(detection["binary"]),
                maturity=str(detection["maturity"]),
                sha256=sha256_file(path),
            )
        except OSError as exc:
            # A file that cannot be opened cannot be hashed either, and the pass
            # used to stop here. It is recorded as unreadable and the run goes
            # on: one unreadable file is not a tree that cannot be analysed, and
            # its findings must not be resolved on the strength of it.
            outcomes[relative] = FileOutcome(
                path=relative,
                outcome=NOT_ANALYSED,
                reason=REASON_UNREADABLE,
                note=f"{type(exc).__name__}: {exc}"[:200],
            )
            continue
        files.append(record)
        outcome = FileOutcome(
            path=relative,
            sha256=record.sha256,
            size_bytes=record.size_bytes,
            language=record.language,
            maturity=record.maturity,
        )
        outcomes[relative] = outcome
        file_meta[relative] = {
            "path": relative,
            "language": record.language,
            "category": record.category,
            "legacy": record.legacy,
            "binary": record.binary,
            "sha256": record.sha256,
            "size_bytes": record.size_bytes,
        }

        # BIN-OPAQUE: one per legacy binary file.
        if record.binary and record.legacy:
            findings.append(
                Finding(
                    file_path=relative,
                    reason_code=ReasonCode.BIN_OPAQUE,
                    title=get_reason_def(ReasonCode.BIN_OPAQUE).title,
                    severity=get_reason_def(ReasonCode.BIN_OPAQUE).default_severity,
                    confidence=1.0,
                    line=None,
                    excerpt=f"Binary legacy artifact: {relative}",
                )
            )

        # LFS pointer => BIN-OPAQUE (not downloaded / opaque)
        try:
            with path.open("rb") as _f:
                _head = _f.read(200)
            if _head.startswith(b"version https://git-lfs.github.com/spec/v1"):
                findings.append(
                    Finding(
                        file_path=relative,
                        reason_code=ReasonCode.BIN_OPAQUE,
                        title="Git LFS pointer (not imported)",
                        severity=get_reason_def(ReasonCode.BIN_OPAQUE).default_severity,
                        confidence=1.0,
                        line=None,
                        excerpt=f"LFS pointer: {relative}",
                    )
                )
        except Exception:
            pass

        if record.binary:
            outcome.outcome = NOT_ANALYSED
            outcome.reason = REASON_BINARY
            continue

        text, error = read_text(path)
        if error is not None or text is None:
            # A file the reader could not open is recorded as such. Dropping it
            # silently is what let a reconcile resolve every finding it held.
            outcome.outcome = NOT_ANALYSED
            outcome.reason = REASON_UNREADABLE
            continue
        before = len(findings)
        # The budget the text rules work within, computed once: the secret scan reads
        # any text inside it, and a file outside it was read by nothing.
        within_text_budget = (
            len(text.encode("utf-8", errors="replace")) <= TEXT_BUDGET_BYTES
        )
        try:

            for symbol in extract_symbols(relative, record.language, text):
                symbols.append({"file": relative, "name": symbol.name, "line": symbol.line})

            # SEC-SECRET in text files (precheck + v0.4 mapping; same pattern).
            if within_text_budget:
                for sec in iter_secret_findings(text):
                    findings.append(
                        Finding(
                            file_path=relative,
                            reason_code=ReasonCode.SEC_SECRET,
                            title=get_reason_def(ReasonCode.SEC_SECRET).title,
                            severity=get_reason_def(ReasonCode.SEC_SECRET).default_severity,
                            confidence=1.0,
                            line=sec["line"],
                            excerpt=sec["excerpt"],  # already redacted
                        )
                    )

            if record.language == "Unknown":
                # No language analyser knows this file, so nothing here speaks for the
                # shapes a language rule would produce - that is the reason, and it is
                # recorded. But the text rules did read it, and the secret scan reads
                # any text inside the budget whatever the detector called the file. The
                # record therefore says both: the language nothing analysed, and the
                # text that was read whole. Before this, the branch `continue`d before
                # assigning anything, so every such file was left not_analysed with an
                # empty reason and `read_whole` false for a file the tool had read.
                outcome.outcome = NOT_ANALYSED
                outcome.reason = (
                    REASON_UNKNOWN_LANGUAGE if within_text_budget else REASON_OVER_BUDGET
                )
                outcome.read_as = READ_AS_TEXT if within_text_budget else ""
                outcome.findings = len(findings) - before
                continue

            # Compatibility findings -> mapped reason codes.
            for comp in analyse_compatibility(relative, record.language, text):
                c = serialise(comp)
                reason = map_compatibility_finding(c)
                if reason is None:
                    unmapped += 1
                    continue
                findings.append(
                    Finding(
                        file_path=relative,
                        reason_code=reason,
                        title=str(c["title"]),
                        severity=get_reason_def(reason).default_severity,
                        confidence=float(c.get("confidence", 0.82)),
                        line=(c.get("evidence") or {}).get("line"),
                        excerpt=str((c.get("evidence") or {}).get("excerpt", "")),
                    )
                )

            if record.language in VB6_CODE_LANGUAGES or record.language == "Visual Basic 6 Project":
                vb6_texts[relative] = text
                vb6_languages[relative] = record.language

            adapter = registry.resolve(record.language)
            deps = adapter.extract_dependencies(relative, record.language, text)
            all_deps.extend(deps)

            rules = adapter.extract_business_rules(relative, record.language, text)
            for rule in rules:
                r = serialise(rule)
                if is_sec_inject_rule(r):
                    excerpt = str((r.get("evidence") or {}).get("excerpt", ""))
                    findings.append(
                        Finding(
                            file_path=relative,
                            reason_code=ReasonCode.SEC_INJECT,
                            title=get_reason_def(ReasonCode.SEC_INJECT).title,
                            severity=get_reason_def(ReasonCode.SEC_INJECT).default_severity,
                            confidence=float(r.get("confidence", 0.55)),
                            line=(r.get("evidence") or {}).get("line"),
                            excerpt=redact_secret(excerpt),
                        )
                    )
                else:
                    # rule findings are not mapped to ledger reason codes in v0.4
                    unmapped += 1

            # Adapter findings, through the one entry point every consumer
            # reads. The row carries reason_code for the ledger and title,
            # severity and labels for the report; a row without a reason code is
            # a report finding, not a ledger one, and is skipped here.
            for sf in adapter.extract_findings(relative, record.language, text):
                code = str(sf.get("reason_code") or "")
                if not code:
                    continue
                try:
                    rc = ReasonCode(code)
                except ValueError:
                    continue
                # Generic secret scanner already covers SEC-SECRET for text files.
                if rc == ReasonCode.SEC_SECRET:
                    continue
                findings.append(
                    Finding(
                        file_path=relative,
                        reason_code=rc,
                        title=get_reason_def(rc).title,
                        severity=get_reason_def(rc).default_severity,
                        confidence=float(sf.get("confidence", 0.8)),
                        line=sf.get("line"),
                        excerpt=redact_secret(str(sf.get("excerpt", ""))),
                    )
                )

        except Exception as exc:  # noqa: BLE001 - one bad file must not stop the run
            # The file was read and the analysis did not finish. What it
            # produced before the failure is kept and the file is marked
            # partial, so a comparison cannot read its silence as a fix.
            outcome.partial = True
            outcome.reason = REASON_ANALYSIS_ERROR
            outcome.note = f"{type(exc).__name__}: {exc}"[:200]
        if outcome.partial:
            outcome.outcome = ANALYSED
        elif not outcome.reason:
            outcome.outcome = (
                DISCOVERY_ONLY if record.maturity == "discovery-only" else ANALYSED
            )
        outcome.findings = len(findings) - before

    # Graph / centrality / cycles.
    if vb6_texts:
        project_paths = [record.path for record in files]
        vb6_edges = build_reference_edges(vb6_texts, vb6_languages)
        for vb6_path in sorted(vb6_texts):
            vb6_edges.extend(
                companion_edges(
                    vb6_path,
                    vb6_languages[vb6_path],
                    vb6_texts[vb6_path],
                    project_paths,
                )
            )
        vb6_edges.sort(
            key=lambda edge: (
                edge.source,
                edge.target,
                edge.dependency_type,
                edge.evidence.line or 0,
            )
        )
        all_deps.extend(vb6_edges)

    graph = build_dependency_graph(files, all_deps)
    in_degree: dict[str, int] = {f.path: 0 for f in files}
    for edge in graph["edges"]:
        # edge source/target are node keys like file:... / ext:...
        # An import that matches more than one file contributes one edge per
        # candidate, and each candidate is counted: the import may be the one that
        # depends on it. Dropping those edges would hide a real coupling, and
        # collapsing them to one file would pick a copy the graph cannot know.
        target_key = str(edge.get("target", ""))
        if target_key.startswith("file:"):
            target_path = target_key[len("file:") :]
            if target_path in in_degree:
                in_degree[target_path] = in_degree.get(target_path, 0) + 1

    # ARCH-COUPLING cycles
    for cycle_paths in _detect_cycles(graph):
        canonical = sorted(cycle_paths)
        anchor = canonical[0]
        excerpt = " -> ".join(cycle_paths + [cycle_paths[0]])
        findings.append(
            Finding(
                file_path=anchor,
                reason_code=ReasonCode.ARCH_COUPLING,
                title=get_reason_def(ReasonCode.ARCH_COUPLING).title,
                severity=get_reason_def(ReasonCode.ARCH_COUPLING).default_severity,
                confidence=1.0,
                line=None,
                excerpt=excerpt,
            )
        )

    # The identity is settled here, once, for the whole project: a shape that
    # occurs once in the tree is its own id, and a shape that occurs more than
    # once gets one id per copy, carrying the place and saying so. The rule is
    # `blackbox.identity`, the same one the report uses.
    ledger_identity.assign(findings, symbols)
    ledger_identity.unique_or_raise(findings)
    for finding in findings:
        finding.method = method_of(
            {"file": finding.file_path, "line": finding.line}, symbols
        )

    return Collection(
        findings=findings,
        file_meta=file_meta,
        in_degree=in_degree,
        unmapped=unmapped,
        outcomes=outcomes,
        pruned=[entry.as_dict() for entry in walk.pruned],
    )


def _collect_findings_for_project(
    project_path: Path,
) -> tuple[list[Finding], dict[str, dict[str, Any]], dict[str, int], int]:
    """Return (findings, file_meta_by_path, in_degree_by_path, unmapped_count).

    Kept as the four-tuple the existing callers read, so the contract does not
    move under them; anything that needs the per-file outcomes asks
    ``collect_with_outcomes`` directly.
    """

    collection = collect_with_outcomes(project_path)
    return (
        collection.findings,
        collection.file_meta,
        collection.in_degree,
        collection.unmapped,
    )


def _detect_cycles(graph: dict[str, Any]) -> list[list[str]]:
    """Detect simple cycles in directed dependency graph; return file path cycles."""
    adj: dict[str, list[str]] = {}
    for node in graph.get("nodes", []):
        if node.get("kind") == "file":
            adj[str(node["id"])] = []
    for edge in graph.get("edges", []):
        src = str(edge.get("source"))
        tgt = str(edge.get("target"))
        if src in adj and tgt in adj:
            adj.setdefault(src, []).append(tgt)

    # Deterministic traversal.
    for k in adj:
        adj[k] = sorted(set(adj[k]))

    WHITE, GRAY, BLACK = 0, 1, 2
    color: dict[str, int] = {k: WHITE for k in adj}
    stack: list[str] = []
    pos: dict[str, int] = {}
    cycles: list[list[str]] = []
    seen: set[tuple[str, ...]] = set()

    def dfs(u: str) -> None:
        color[u] = GRAY
        pos[u] = len(stack)
        stack.append(u)
        for v in adj.get(u, []):
            if color.get(v, WHITE) == WHITE:
                dfs(v)
            elif color.get(v) == GRAY:
                cycle_nodes = stack[pos[v] :]
                # normalize for dedupe: rotate so smallest node first, keep direction
                if cycle_nodes:
                    norm = _normalize_cycle(cycle_nodes)
                    if norm not in seen:
                        seen.add(norm)
                        cycles.append([n[len("file:") :] if n.startswith("file:") else n for n in cycle_nodes])
        stack.pop()
        color[u] = BLACK

    for node in sorted(adj.keys()):
        if color[node] == WHITE:
            dfs(node)
    return cycles


def _normalize_cycle(nodes: list[str]) -> tuple[str, ...]:
    # Rotate to smallest element for stable dedupe (direction preserved).
    if not nodes:
        return tuple()
    m = min(range(len(nodes)), key=lambda i: nodes[i])
    rotated = nodes[m:] + nodes[:m]
    return tuple(rotated)


def _get_file_id(conn: sqlite3.Connection, project_id: int, path: str) -> int | None:
    row = conn.execute(
        "SELECT id FROM files WHERE project_id = ? AND path = ?",
        (project_id, path),
    ).fetchone()
    return int(row["id"]) if row else None


def _insert_audit(
    conn: sqlite3.Connection,
    *,
    at: str,
    actor: str,
    action: str,
    target_type: str,
    target_id: int | None,
    from_value: str | None,
    to_value: str | None,
    detail: str | None,
    scan_id: int | None,
) -> None:
    conn.execute(
        """
        INSERT INTO audit_log(at, actor, action, target_type, target_id, from_value, to_value, detail, scan_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (at, actor, action, target_type, target_id, from_value, to_value, detail, scan_id),
    )


def _rekey_legacy_items(
    conn: sqlite3.Connection,
    *,
    project_id: int,
    desired: dict[str, dict[str, Any]],
    existing: dict[str, Any],
    now: str,
    actor: str,
    scan_id: int,
) -> int:
    """Give rows written by the previous identity rule the identity they now have.

    The previous rule keyed an item on its reason code, its path and its excerpt,
    so a file that moved produced a new item and a closed one. Reading those rows
    under the new rule without this step would do the same thing once more, at
    scale: every row would close as resolved and every finding would open beside
    it, and the first scan after an upgrade would report a fix nobody made and a
    defect nobody introduced.

    Each legacy row is therefore matched once on the three facts it was keyed by,
    given the new identity, and keeps its status, owner and notes. A legacy row
    that matches nothing is left alone: that finding really is gone, and it is
    closed by the ordinary path. Where two legacy rows are indistinguishable by
    those facts - the old key had no line in it, so two copies in one file looked
    alike - each new finding claims one of them and the pairing between them is
    arbitrary, which the audit entry states rather than hides.
    """

    legacy_rows = conn.execute(
        """
        SELECT ui.*, f.path AS path FROM update_items ui
        JOIN files f ON f.id = ui.file_id
        WHERE ui.project_id = ? AND ui.identity_scheme = 'legacy'
        ORDER BY ui.id
        """,
        (project_id,),
    ).fetchall()
    if not legacy_rows:
        return 0

    by_key: dict[tuple[str, str, str], list[sqlite3.Row]] = {}
    for row in legacy_rows:
        key = legacy_identity_key(
            str(row["path"]), str(row["reason_code"]), str(row["last_excerpt"] or "")
        )
        by_key.setdefault(key, []).append(row)

    rekeyed = 0
    for fingerprint, item in desired.items():
        if fingerprint in existing:
            continue
        finding = item["finding"]
        key = legacy_identity_key(
            finding.file_path, finding.reason_code.value, finding.excerpt
        )
        candidates = by_key.get(key)
        if not candidates:
            continue
        row = candidates.pop(0)
        old_fingerprint = str(row["fingerprint"])
        conn.execute(
            """
            UPDATE update_items SET
                fingerprint = ?, identity_scheme = ?, identity_shape = ?,
                identity_status = ?, identity_occurrences = ?
            WHERE id = ?
            """,
            (
                fingerprint,
                SHAPE_SCHEME,
                finding.identity_shape,
                finding.identity_status,
                finding.identity_occurrences,
                int(row["id"]),
            ),
        )
        existing.pop(old_fingerprint, None)
        upgraded = dict(row)
        upgraded["fingerprint"] = fingerprint
        upgraded["identity_scheme"] = SHAPE_SCHEME
        existing[fingerprint] = upgraded
        rekeyed += 1

    if rekeyed:
        _insert_audit(
            conn,
            at=now,
            actor=actor,
            action="identity_rekeyed",
            target_type="project",
            target_id=project_id,
            from_value="legacy",
            to_value=SHAPE_SCHEME,
            detail=(
                f"{rekeyed} update items re-keyed to the shape identity; status, owner and "
                "notes kept. Where two items looked alike under the old key (reason code, "
                "path, excerpt - no line), which one took which new id is arbitrary."
            ),
            scan_id=scan_id,
        )
    return rekeyed


def _fetch_existing_items(conn: sqlite3.Connection, project_id: int) -> dict[str, sqlite3.Row]:
    rows = conn.execute(
        "SELECT * FROM update_items WHERE project_id = ?",
        (project_id,),
    ).fetchall()
    return {str(r["fingerprint"]): r for r in rows}


def _file_changed_this_scan(conn: sqlite3.Connection, project_id: int, path: str, scan_id: int) -> bool:
    row = conn.execute(
        "SELECT last_analyzed_scan_id FROM files WHERE project_id = ? AND path = ?",
        (project_id, path),
    ).fetchone()
    if not row:
        return False
    return int(row["last_analyzed_scan_id"] or 0) == scan_id


def reconcile_ledger(
    conn: sqlite3.Connection,
    *,
    project_id: int,
    project_path: Path,
    scan_id: int,
    actor: str = "scan",
    clock: Clock | None = None,
    fail_after_first_write: bool = False,
) -> dict[str, int]:
    """Reconcile update_items/audit_log atomically for a completed core scan.

    Must be called inside orchestration that controls the transaction.
    This function does NOT commit/rollback.
    """
    clock = clock or (lambda: __import__("blackbox.storage", fromlist=["utc_now"]).utc_now())
    now = clock()

    collection = collect_with_outcomes(project_path)
    findings = collection.findings
    file_meta = collection.file_meta
    in_degree = collection.in_degree
    unmapped = collection.unmapped

    # The identity is already settled, in _collect_findings_for_project. One
    # finding, one key: a shape that occurs more than once carries its place, so
    # two findings never share a row and neither can overwrite the other.
    desired: dict[str, dict[str, Any]] = {}
    for finding in findings:
        fp = str(
            finding.fingerprint
            or compute_fingerprint(finding.reason_code.value, finding.file_path, finding.excerpt)
        )
        desired[fp] = {
            "finding": finding,
            "fingerprint": fp,
        }

    existing = _fetch_existing_items(conn, project_id)

    counters = {
        "ledger_new": 0,
        "ledger_reopened": 0,
        "ledger_recheck": 0,
        "ledger_resolved": 0,
        "ledger_removed": 0,
        "ledger_rekeyed": 0,
        "identity_ambiguous": sum(1 for finding in findings if finding.identity_status != "unique"),
        "unmapped_findings": unmapped,
        # What this pass could not read, said out loud. Without these two the
        # ledger resolves the findings of a file it never opened and reports the
        # same counters as a clean run.
        "ledger_unreadable": sum(
            1 for outcome in collection.outcomes.values() if outcome.reason == REASON_UNREADABLE
        ),
        "ledger_partial": sum(1 for outcome in collection.outcomes.values() if outcome.partial),
    }
    # Rows written by the previous identity rule are re-keyed before anything is
    # read as new or resolved, so an upgrade is not a false delta.
    counters["ledger_rekeyed"] = _rekey_legacy_items(
        conn,
        project_id=project_id,
        desired=desired,
        existing=existing,
        now=now,
        actor=actor,
        scan_id=scan_id,
    )
    seen_now = set(desired.keys())

    writes = 0

    # Upsert seen items.
    for fp, item in desired.items():
        finding: Finding = item["finding"]
        file_id = _get_file_id(conn, project_id, finding.file_path)
        if file_id is None:
            # Should not happen after core scan, but skip safely.
            counters["unmapped_findings"] += 1
            continue
        meta = file_meta.get(finding.file_path, {})
        exposure = _exposure_for(str(meta.get("language", "")), str(meta.get("category", "")))
        centrality = _centrality_for(finding.file_path, in_degree)
        priority = _priority(finding.severity, exposure, centrality, finding.confidence)
        excerpt = redact_secret(finding.excerpt)

        if fp in existing:
            row = existing[fp]
            old_status = str(row["status"])
            new_status = old_status
            action = "seen"
            detail = None

            if old_status in {UpdateStatus.CLOSED.value, UpdateStatus.FILE_REMOVED.value}:
                new_status = UpdateStatus.DETECTED.value
                action = "reopened"
                counters["ledger_reopened"] += 1
            elif old_status == UpdateStatus.MERGED.value:
                # Seen again after merge: treat as reopened for review.
                new_status = UpdateStatus.DETECTED.value
                action = "reopened"
                counters["ledger_reopened"] += 1
            elif _file_changed_this_scan(conn, project_id, finding.file_path, scan_id):
                # Active item seen but source file changed in this scan.
                if old_status not in {UpdateStatus.CLOSED.value, UpdateStatus.FILE_REMOVED.value}:
                    if old_status != UpdateStatus.NEEDS_RECHECK.value:
                        new_status = UpdateStatus.NEEDS_RECHECK.value
                        action = "auto_recheck"
                        counters["ledger_recheck"] += 1
                        detail = "file content changed (sha256 changed) but item fingerprint still present"
                    else:
                        action = "seen_recheck"
                else:
                    action = "seen"
            else:
                # unchanged scan / unchanged file; just update last_seen_scan
                action = "seen"

            conn.execute(
                """
                UPDATE update_items SET
                    file_id = ?, title = ?, severity = ?, exposure = ?, centrality = ?,
                    confidence = ?, priority_score = ?, status = ?, last_seen_scan = ?,
                    last_line = ?, last_excerpt = ?, evidence_id = ?, updated_at = ?,
                    identity_scheme = ?, identity_shape = ?, identity_status = ?,
                    identity_occurrences = ?
                WHERE id = ?
                """,
                (
                    file_id,
                    finding.title,
                    finding.severity,
                    exposure,
                    centrality,
                    finding.confidence,
                    priority,
                    new_status,
                    scan_id,
                    finding.line,
                    excerpt,
                    finding.evidence_id,
                    now,
                    SHAPE_SCHEME,
                    finding.identity_shape,
                    finding.identity_status,
                    finding.identity_occurrences,
                    int(row["id"]),
                ),
            )
            writes += 1

            if action in {"reopened", "auto_recheck"}:
                _insert_audit(
                    conn,
                    at=now,
                    actor=actor,
                    action=action,
                    target_type="update_item",
                    target_id=int(row["id"]),
                    from_value=old_status,
                    to_value=new_status,
                    detail=detail,
                    scan_id=scan_id,
                )
                writes += 1

        else:
            conn.execute(
                """
                INSERT INTO update_items(
                    project_id, file_id, fingerprint, reason_code, title,
                    severity, exposure, centrality, confidence, priority_score,
                    status, owner, decision_note, first_seen_scan, last_seen_scan,
                    last_line, last_excerpt, evidence_id, created_at, updated_at,
                    identity_scheme, identity_shape, identity_status, identity_occurrences
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'DETECTED', NULL, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    project_id,
                    file_id,
                    fp,
                    finding.reason_code.value,
                    finding.title,
                    finding.severity,
                    exposure,
                    centrality,
                    finding.confidence,
                    priority,
                    scan_id,
                    scan_id,
                    finding.line,
                    excerpt,
                    finding.evidence_id,
                    now,
                    now,
                    SHAPE_SCHEME,
                    finding.identity_shape,
                    finding.identity_status,
                    finding.identity_occurrences,
                ),
            )
            item_id = int(conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
            _insert_audit(
                conn,
                at=now,
                actor=actor,
                action="detected",
                target_type="update_item",
                target_id=item_id,
                from_value=None,
                to_value=UpdateStatus.DETECTED.value,
                detail=None,
                scan_id=scan_id,
            )
            counters["ledger_new"] += 1
            writes += 2

        if fail_after_first_write and writes >= 2:
            raise RuntimeError("Injected ledger reconciliation failure after first write")

    # Handle disappeared items.
    active_file_rows = conn.execute(
        "SELECT path, status FROM files WHERE project_id = ?",
        (project_id,),
    ).fetchall()
    file_status = {str(r["path"]): str(r["status"]) for r in active_file_rows}

    for fp, row in existing.items():
        if fp in seen_now:
            continue
        old_status = str(row["status"])
        if old_status in {UpdateStatus.CLOSED.value, UpdateStatus.FILE_REMOVED.value}:
            continue
        # Find file path for this item.
        frow = conn.execute("SELECT path, status FROM files WHERE id = ?", (int(row["file_id"]),)).fetchone()
        fpath = str(frow["path"]) if frow else ""
        fstatus = str(frow["status"]) if frow else file_status.get(fpath, "removed")

        if fstatus == "removed":
            new_status = UpdateStatus.FILE_REMOVED.value
            action = "auto_file_removed"
            counters["ledger_removed"] += 1
            detail = "source file removed"
        elif old_status == UpdateStatus.MERGED.value:
            new_status = UpdateStatus.CLOSED.value
            action = "auto_closed"
            counters["ledger_resolved"] += 1
            detail = "pattern no longer present after merge"
        else:
            new_status = UpdateStatus.RESOLVED_EXTERNALLY.value
            action = "auto_resolved_externally"
            counters["ledger_resolved"] += 1
            detail = "pattern no longer present"

        conn.execute(
            """
            UPDATE update_items SET status = ?, last_seen_scan = ?, updated_at = ?
            WHERE id = ?
            """,
            (new_status, scan_id, now, int(row["id"])),
        )
        _insert_audit(
            conn,
            at=now,
            actor=actor,
            action=action,
            target_type="update_item",
            target_id=int(row["id"]),
            from_value=old_status,
            to_value=new_status,
            detail=detail,
            scan_id=scan_id,
        )
        if fail_after_first_write and writes >= 1:
            # This path is unlikely for first-write injection but keep safe.
            pass

    return counters



def reconcile_scan_ledger(
    conn: sqlite3.Connection,
    *,
    project_id: int,
    project_path: Path,
    scan_id: int,
    actor: str = "scan",
    clock: Clock | None = None,
    fail_after_first_write: bool = False,
) -> dict[str, int]:
    """Atomic ledger reconciliation transaction (option 2).

    Commits/rolls back only the ledger reconciliation scope.
    """
    try:
        conn.execute("BEGIN IMMEDIATE")
        counters = reconcile_ledger(
            conn,
            project_id=project_id,
            project_path=project_path,
            scan_id=scan_id,
            actor=actor,
            clock=clock,
            fail_after_first_write=fail_after_first_write,
        )
        conn.execute(
            "UPDATE scans SET ledger_status = ?, ledger_error = NULL WHERE id = ?",
            ("completed", scan_id),
        )
        conn.commit()
        return counters
    except Exception as exc:
        try:
            conn.rollback()
        except Exception:
            pass
        # Record failure in a separate short transaction (core scan data remains).
        try:
            conn.execute("BEGIN IMMEDIATE")
            msg = f"ledger reconciliation failed: {type(exc).__name__}"
            conn.execute(
                "UPDATE scans SET ledger_status = ?, ledger_error = ? WHERE id = ?",
                ("failed", msg[:200], scan_id),
            )
            conn.commit()
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
        raise

