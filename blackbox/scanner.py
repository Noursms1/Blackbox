from __future__ import annotations

import hashlib
import platform
from collections import Counter
from typing import Any
from datetime import datetime, timezone
from pathlib import Path

from blackbox import __version__
from blackbox import limits, memory
from blackbox.adapters import AdapterRegistry, default_registry
from blackbox.compatibility import analyse_compatibility, rule_coverage
from blackbox.detector import analysable_extensions, detect_file
from blackbox.callgraph import build_call_graph
from blackbox.graph import build_dependency_graph, build_evidence_index, graph_to_json, graph_to_mermaid
from blackbox.models import Dependency, Evidence, FileRecord, serialise
from blackbox.ledger.mapping import iter_secret_findings
from blackbox.modernization import create_plan
from blackbox.priorities import rank_compatibility_findings
from blackbox.quality import analyse_quality
from blackbox.redact import redact_text
from blackbox.adapters.html_adapter import describe_page
from blackbox.extension import declared_targets, parse_manifest
from blackbox.sniff import identify
from blackbox.gaps import PIPELINE, adapter_limits, capability_gaps
from blackbox.gate1_rollup import rollup
from blackbox.input_manifest import InputContractError, build_manifest
from blackbox.priorities import rank_all_findings
from blackbox.register import (
    apply_evidence_likelihood,
    build_register,
    evidence_ids,
    owner_facts,
)
from blackbox.probability import build_probability_view
from blackbox.review import criteria_status, finding_review, six_question_check
from blackbox.roadmap import build_roadmap
from blackbox.system import describe_form, parse_project_entry, parse_schema, read_document
from blackbox.vb6 import VB6_CODE_LANGUAGES, build_reference_edges, companion_edges
from blackbox.reader import read_text_budgeted
from blackbox.risks import assess_risks

# The detector names a package specification, a package body and a standalone
# unit apart, because a reader wants to know which one a file is. The call layer
# reads them as one language, because a call does not care which file shape
# declared its callee.
PLSQL_LANGUAGES = frozenset(
    {
        "Oracle PL/SQL Package Specification",
        "Oracle PL/SQL Package Body",
        "Oracle PL/SQL",
    }
)

IGNORED_DIRECTORIES = {
    ".git",
    ".svn",
    ".hg",
    ".idea",
    ".vs",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    "bin",
    "obj",
    "dist",
    "build",
}


UNRECOGNISED_REASONS = {
    ".inc": (
        "the file was read and carries no PHP, C/C++ or Classic ASP marker, "
        "so the include's language could not be determined"
    ),
    ".ctl": (
        "the file was read and carries no DB2 control-card marker, so it could "
        "not be classified"
    ),
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()

    with path.open("rb") as source:
        while block := source.read(1024 * 1024):
            digest.update(block)

    return digest.hexdigest()

def _mark_truncated(value: Any, paths: set[str]) -> None:
    """Mark every finding that names a file whose input was cut short.

    A finding carries `input_truncated` when the file it came from was read
    under a budget and the file was larger than that budget. The mark is put on
    the finding, not on the file record alone, because the reader of a finding
    is the one who would otherwise take it for a reading of the whole file.
    """

    if isinstance(value, dict):
        named = value.get("file")
        if isinstance(named, str) and named in paths:
            value["input_truncated"] = True
        evidence = value.get("evidence")
        if isinstance(evidence, dict):
            cited = evidence.get("file")
            if isinstance(cited, str) and cited in paths:
                value["input_truncated"] = True
        for item in value.values():
            _mark_truncated(item, paths)
    elif isinstance(value, list):
        for item in value:
            _mark_truncated(item, paths)


def _drop_superseded(findings: list[dict]) -> list[dict]:
    """Keep the stronger finding when two name the same line and the same CWE.

    A rule pack matches the shape of a line; the taint analyzer follows the value
    that reaches it. When both report one line for one weakness, the flow is the
    stronger evidence and the pack's row is dropped rather than counted twice.
    The pack still reports wherever the flow does not fire, which is most of the
    time: on the sample in `tests/test_v141_language_rules.py` the pack carries
    the deserialization finding and the taint analyzer carries the SQL one.
    """

    strong = {
        (row.get("line"), (row.get("cwe") or "").upper())
        for row in findings
        if row.get("analysis") == "ast"
    }
    kept: list[dict] = []
    for row in findings:
        if row.get("analysis") == "rule_pack" and (
            row.get("line"),
            (row.get("cwe") or "").upper(),
        ) in strong:
            continue
        kept.append(row)
    return kept


# Why a source has no manifest, in words that do not carry the path of the run.
# A report is shared with a client, so the note a reader sees names the refusal
# and not the directory it happened in; the code is the same code the manifest
# raises, so it can still be looked up.
_INVENTORY_REFUSALS = {
    "unsupported_source_kind": (
        "the source is not the root of a git working tree, so it has no tracked, "
        "ignored or deleted files and no manifest"
    ),
}


def _inventory_inputs(project_path: Path):
    """The manifest this report is computed on, or the reason there is none.

    The report does not decide what is in the tree. `blackbox.input_manifest`
    does, from the tree's own boundary, and `blackbox.gate1_rollup` maps what it
    read onto the six states gate 1 states. Two walks with two rule sets was the
    arrangement this replaces: the numbers a reader saw were the report's own
    count, which could differ from the manifest's and did.

    The parser list is the engine's, not the manifest's default. The manifest
    decides eligibility by extension, so handing it the engine's own list is
    what keeps the two from disagreeing about what a parser is.

    A source the manifest refuses - a bare repository or a git directory - has no
    manifest and therefore no six-state inventory. A plain directory, and a
    subdirectory of a working tree, are not refused: both are read under the
    directory contract and have a manifest of their own. The
    report says which boundary it used rather than passing one off as the other.
    """
    try:
        return (
            build_manifest(project_path, engine={"parsers": analysable_extensions()}),
            "",
        )
    except InputContractError as error:
        reason = _INVENTORY_REFUSALS.get(
            error.code, "refused by the input contract"
        )
        return None, f"{error.code}: {reason}"


def _business_rule_section(candidates: list[Any], budgets: Any, examined: dict[str, int] | None = None) -> dict[str, Any]:
    """The candidates as a sequence of cited decisions, per file.

    A business rule read from a pattern is a candidate, not a fact, and the only
    order the engine can prove between two of them is source order. The section
    therefore groups by file and orders by line, and says in its own words that
    the order is the order they were written in and not a transition anything
    observed - the same discipline the trace section keeps about time.
    """

    bound = limits.value_of("rule_candidates")
    ordered = sorted(
        candidates,
        key=lambda item: (item.evidence.file, item.evidence.line or 0, item.rule_type),
    )
    budgets.observe("rule_candidates", len(ordered))
    total = len(ordered)
    kept = ordered[:bound]
    per_file: dict[str, int] = {}
    for item in ordered:
        per_file[item.evidence.file] = per_file.get(item.evidence.file, 0) + 1
    rows: list[dict[str, Any]] = []
    seen_in_file: dict[str, int] = {}
    for item in kept:
        file = item.evidence.file
        seen_in_file[file] = seen_in_file.get(file, 0) + 1
        rows.append(
            {
                "file": file,
                "line": item.evidence.line,
                "pattern": item.rule_type,
                "description": item.description,
                "excerpt": item.evidence.excerpt,
                "confidence": item.confidence,
                "status": item.status,
                "cited": f"{file}:{item.evidence.line}",
                "rank_in_file": seen_in_file[file],
                "count_in_file": per_file[file],
                "total_in_tree": total,
            }
        )
    by_type: dict[str, int] = {}
    for item in ordered:
        by_type[item.rule_type] = by_type.get(item.rule_type, 0) + 1
    return {
        "candidates": total,
        "shown": len(kept),
        "omitted": max(0, total - len(kept)),
        "truncated": total > len(kept),
        "bound": bound,
        "by_type": by_type,
        "examined": examined or {},
        "files_with_candidates": len(per_file),
        "rows": rows,
        "note": (
            "Each row is a candidate read from a pattern, with the pattern, the "
            "line and its rank in the file and in the tree. These are the first "
            "candidates ordered by file and source, not a representative sample, "
            "and no candidate is a verified business fact."
        ),
    }


def _trace_waterfall(trace: Any) -> dict[str, Any]:
    """The recorded events in order, bounded, or the reason there are none."""

    if trace is None:
        return {
            "available": False,
            "why_not": (
                "no execution trace was supplied, so nothing in this report is an "
                "observation of a run; every statement is static"
            ),
            "rows": [],
            "truncated": False,
        }
    sequence = list(getattr(trace, "sequence", ()) or ())
    records = int(getattr(trace, "records", 0) or 0)
    coverage = getattr(trace, "coverage", None)
    return {
        "available": True,
        "why_not": "",
        "rows": [
            {"index": index, "file": file, "line": line, "state": "OBSERVED_EXECUTION"}
            for index, (file, line) in enumerate(sequence, start=1)
        ],
        "truncated": records > len(sequence),
        "records": records,
        "note": (
            "Order is the order the trace records the events, which is the order "
            "they ran. This format carries no timestamp and no duration, so a bar "
            "here is a position in the sequence and never a length of time."
        ),
        "coverage": coverage.as_dict() if coverage is not None else {},
    }


def _spool_call_layer(call_graph: dict[str, Any], directory: Path) -> Any:
    """Write the call layer's report section and artefact, and shrink what is left.

    The two files are the exact bytes the writer would have produced, so the
    document does not change. What stays in memory is the part the page and the
    report still read: the stats, the unresolved count and reasons, and the node
    and edge fields those need. The detail that only the artefact carried is
    gone from memory at the same moment it is durable on disk.
    """

    from blackbox.callgraph import graph_to_json
    from blackbox.reports import Spooled, spool_section

    section_path = directory / ".call-graph-section.json"
    artefact_path = directory / ".call-graph-artefact.json"
    spool_section(call_graph, section_path, prefix="  ")
    spool_section(graph_to_json(call_graph), artefact_path, prefix="")

    nodes = [
        {"id": node.get("id"), "label": node.get("label"), "path": node.get("path")}
        for node in call_graph.get("nodes") or []
    ]
    edges = [
        {
            "source": edge.get("source"),
            "target": edge.get("target"),
            "caller": edge.get("caller"),
            "file": edge.get("file"),
            "line": edge.get("line"),
        }
        for edge in call_graph.get("edges") or []
    ]
    unresolved = call_graph.get("unresolved") or {}
    view = Spooled(
        section_path,
        artefact_path,
        schema=call_graph.get("schema"),
        method=call_graph.get("method"),
        stats=call_graph.get("stats") or {},
        nodes=nodes,
        edges=edges,
        unresolved={
            "count": unresolved.get("count", 0),
            "by_reason": unresolved.get("by_reason") or {},
            "items": [
                {
                    "caller": item.get("caller"),
                    "callee_name": item.get("callee_name"),
                    "file": item.get("file"),
                    "line": item.get("line"),
                    "reason": item.get("reason"),
                }
                for item in unresolved.get("items") or []
            ],
        },
        unparsed_files=call_graph.get("unparsed_files") or [],
    )
    return view


def analyse_project(
    project_path: Path,
    registry: AdapterRegistry | None = None,
    trace: Any = None,
    include_review: bool = True,
    facts: Any = None,
    input_budget: int | None = None,
    spool_dir: Path | None = None,
    business_rules: bool = False,
    allow_over_budget: set[str] | None = None,
    perspectives: Path | None = None,
) -> dict[str, object]:
    """Analyse a project and return the report.

    `include_review=False` leaves out the three sections that are derived from
    the rest (`finding_review`, `six_question_check`, `criteria_status`). They
    are the largest part of the report after the probability view and they are
    not needed to finish the analysis, so the writer builds them when it needs
    them instead of holding them through the whole scan. Callers that read those
    sections keep the default.
    """
    project_path = project_path.resolve()
    registry = registry or default_registry()

    if not project_path.exists():
        raise FileNotFoundError(f"Project path does not exist: {project_path}")

    if not project_path.is_dir():
        raise NotADirectoryError(f"Project path is not a directory: {project_path}")

    files = []
    dependencies = []
    symbols = []
    rules = []
    compatibility = []
    unreadable = []
    truncated: list[dict[str, object]] = []
    sniffed: dict[str, dict[str, object]] = {}
    analysis_errors = []
    analysed_files = 0
    discovery_only_files = 0
    analysed_languages: Counter[str] = Counter()
    rule_candidates: list[Any] = []
    secrets: list[dict[str, object]] = []
    quality: list[dict[str, object]] = []
    system: dict[str, object] = {
        "entry_point": None,
        "screens": [],
        "data_model": [],
        "documents": [],
    }
    vb6_texts: dict[str, str] = {}
    vb6_languages: dict[str, str] = {}
    # The call layer reads the same redacted text every other analyser reads, so
    # a call site can never carry a credential the rest of the report removed.
    python_texts: dict[str, str] = {}
    ruby_texts: dict[str, str] = {}
    go_texts: dict[str, str] = {}
    java_texts: dict[str, str] = {}
    php_texts: dict[str, str] = {}
    csharp_texts: dict[str, str] = {}
    # A package specification, a package body and a standalone unit are three
    # labels in the detector and one language in the call layer.
    plsql_texts: dict[str, str] = {}
    # Every analysed text, kept only until the probability view has read it, so
    # a statement that spans lines is joined in the language it was written in
    # rather than in VB6 only. Released below: it is the whole source tree.
    analysed_texts: dict[str, str] = {}
    text_languages: dict[str, str] = {}
    unanalysed_languages: Counter[str] = Counter()

    # A trace is evidence about one tree. If it names the tree it was recorded
    # against and that is not this one, it is not evidence about this one, and
    # the run stops rather than applying it.
    declared = ""
    if trace is not None:
        declared = str(((getattr(trace, "run", {}) or {}).get("project") or {}).get("sha256") or "")
    if declared:
        from blackbox.record import project_digest

        actual = project_digest(project_path)
        if actual != declared:
            raise ValueError(
                "the trace was recorded against a different tree: it names "
                f"{declared[:16]}..., this project hashes to {actual[:16]}..."
            )

    # Every go.mod in the tree, so a cross-package Go call can be resolved
    # through the module path rather than guessed from a directory name.
    go_modules: list[Any] = []
    try:
        from blackbox.callgraph_go import parse_go_mod

        for mod_path in sorted(project_path.rglob("go.mod")):
            if any(part in {"vendor", "node_modules", ".git"} for part in mod_path.parts):
                continue
            try:
                module = parse_go_mod(
                    mod_path.read_text(encoding="utf-8", errors="replace"),
                    mod_path.parent.relative_to(project_path).as_posix() or ".",
                )
            except OSError:
                continue
            if module is not None:
                go_modules.append(module)
    except OSError:
        pass

    input_manifest, inventory_note = _inventory_inputs(project_path)
    if input_manifest is not None:
        # One walk, and it is the manifest's. A file outside the boundary is not
        # in the report at all; a tracked file inside a directory the old fixed
        # list skipped is. A deleted tracked file is in the inventory and has no
        # content to catalogue, so it is not in this list.
        catalogue = [
            path
            for path in sorted(input_manifest.final_states)
            if (project_path / path).is_file()
            and not (project_path / path).is_symlink()
        ]
        analysable = {
            path
            for path, state in input_manifest.final_states.items()
            if state == "eligible"
        }
        # A symlink has its own denominator and is not in the six, which is a
        # statement about the equation and not about whether the file is read.
        # A link whose target is a real file inside the boundary is read under
        # its own path, so a tree that links a shared source directory keeps
        # every finding the target has; dropping it would make the report look
        # clean instead of partial.
        symlinks = [entry for entry in input_manifest.entries if entry.kind == "symlink"]
        linked_sources = sorted(
            entry.path
            for entry in symlinks
            if input_manifest.dispositions.get(entry.path) == "content_occurrence"
        )
        catalogue.extend(linked_sources)
        analysable |= set(linked_sources)
    else:
        from blackbox.paths import collect_source_files

        walked, skipped_outside_root = collect_source_files(project_path)
        for skipped in skipped_outside_root:
            unreadable.append({"path": skipped, "error": "skipped_outside_root"})
        catalogue = [path.relative_to(project_path).as_posix() for path in walked]
        analysable = set(catalogue)

    # What the analysis run did with each file it read, in the vocabulary the
    # rollup fills Analysed from. A file it did not settle stays out of this map
    # and is reported as pending, never as analysed.
    analysed_paths: dict[str, str] = {}
    tree_bytes = 0
    tree_lines = 0

    # Every bound this run is held to, and what it observed against each. The
    # registry is stated in `blackbox/limits.py`; this is where the tree's size
    # is measured against it, so a report never has to guess which of its
    # numbers were taken from a sample.
    budgets = limits.Limits()
    allowed_over = set(allow_over_budget or ())
    refusals: list[dict[str, Any]] = []
    stopped_early = False

    def refuse(name: str, observed: int, stage: str, reason: str, at_least: bool = False) -> None:
        """Record a crossed run budget as a refusal, once per budget."""

        if any(item["budget"] == name for item in refusals):
            return
        refusals.append(
            {
                "budget": name,
                "limit": limits.value_of(name),
                "observed": observed,
                "observed_is_at_least": at_least,
                "stage": stage,
                "reason": reason,
            }
        )

    # A run budget is a refusal, by the owner's ruling of 28 December 2026: a tree
    # larger than the bound stops before the analysis, and the report says which
    # bound it crossed rather than describing a tree this engine has not been
    # measured on. `--allow-over-budget` is the recorded override: it names the
    # budgets it permits and the report carries that permission.
    tree_bytes_total = 0
    for relative in catalogue:
        try:
            tree_bytes_total += (project_path / relative).stat().st_size
        except OSError:
            continue
    for name, observed in (("files", len(catalogue)), ("bytes", tree_bytes_total)):
        if budgets.observe(name, observed) and name not in allowed_over:
            refuse(
                name,
                observed,
                "the tree, before it was read",
                limits.BOUNDS[name].consequence,
            )
    if refusals:
        # Stop before the analysis: the tree is not read, so nothing below can
        # describe it as though it had been.
        catalogue = []

    for position, relative in enumerate(catalogue, start=1):
        path = project_path / relative

        try:
            detection = detect_file(path)
            tree_bytes += path.stat().st_size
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
            files.append(record)

            if relative not in analysable:
                # In the tree and not a candidate for a rule: catalogued with
                # what it is, and not read. Which of the six states it is in is
                # the manifest's answer, not this loop's.
                unanalysed_languages[record.language] += 1
                if record.binary or record.language == "Unknown":
                    try:
                        sniffed[relative] = identify(path)
                    except OSError as exc:
                        sniffed[relative] = {
                            "kind": "unreadable",
                            "evidence": redact_text(str(exc)),
                            "text": False,
                        }
                continue

            if record.binary or record.language == "Unknown":
                unanalysed_languages[record.language] += 1
                try:
                    sniffed[relative] = identify(path)
                except OSError as exc:
                    sniffed[relative] = {
                        "kind": "unreadable",
                        "evidence": redact_text(str(exc)),
                        "text": False,
                    }
                continue

            read = read_text_budgeted(path, input_budget)
            text, error = read.text, read.error

            if read.truncated:
                # The file was read, and only in part. Every finding that names
                # it carries `input_truncated`, so no finding implies a whole
                # reading it did not do.
                truncated.append(
                    {
                        "path": relative,
                        "bytes_read": read.bytes_read,
                        "bytes_total": read.bytes_total,
                        "budget": read.budget,
                    }
                )

            if error:
                unreadable.append({"path": relative, "error": redact_text(error)})
                unanalysed_languages[record.language] += 1
                continue

            # Every analyser reads the redacted text, so no excerpt, context,
            # evidence item or review line can carry a credential into any
            # section of the report. The value is found in the original first,
            # so the finding keeps its location and its redacted excerpt.
            tree_lines += text.count("\n") + 1
            secret_rows = [
                {"file": relative, **secret}
                for secret in iter_secret_findings(text, record.language)
            ]
            text = redact_text(text, record.language)

            adapter = registry.resolve(record.language)
            dependencies.extend(
                adapter.extract_dependencies(relative, record.language, text)
            )
            symbols.extend(
                adapter.extract_symbols(relative, record.language, text)
            )
            compatibility.extend(
                analyse_compatibility(relative, record.language, text)
            )
            # The candidates are collected here and nowhere else: they were
            # extracted by the adapters and never carried into a report, so the
            # limitation line promising "candidates, not verified facts" was
            # describing something the report did not show.
            if business_rules:
                rule_candidates.extend(
                    adapter.extract_business_rules(relative, record.language, text)
                )
            if record.maturity == "discovery-only":
                # Counted by label at the end of the walk, not here: a
                # discovery-only binary never reaches this line, and counting
                # the label in two buckets made one number understate the other.
                pass
            else:
                analysed_files += 1
                analysed_paths[relative] = "analysed"
                analysed_languages[record.language] += 1

            secrets.extend(secret_rows)

            quality.extend(analyse_quality(relative, record.language, text))
            # Every adapter that can report a finding for this language, not
            # only the one that speaks for its structure: the taint analyzer and
            # the rule packs answer different questions about the same file.
            adapter_findings: list[dict] = []
            for source in registry.finding_adapters(record.language):
                adapter_findings.extend(
                    source.extract_findings(relative, record.language, text)
                )
            quality.extend(_drop_superseded(adapter_findings))

            if record.language == "Markdown":
                system["documents"].append(read_document(relative, text))
            elif record.language == "SQL":
                system["data_model"].extend(parse_schema(relative, text))
            elif record.language == "Visual Basic 6 Project":
                system["entry_point"] = parse_project_entry(relative, text)
            elif record.language == "Visual Basic 6 Form":
                system["screens"].append(describe_form(relative, text))
            elif record.language == "JSON" and Path(relative).name == "manifest.json":
                manifest = parse_manifest(text)
                if manifest:
                    system["extension"] = {**manifest, "file": relative}
                    targets = declared_targets(manifest)
                    startup = targets[0][0] if targets else ""
                    system["entry_point"] = {
                        "file": relative,
                        "startup": startup,
                        "project_name": manifest["name"],
                        "title": manifest["name"],
                        "version": manifest["version"],
                        "manifest_version": manifest["manifest_version"],
                    }
                    for target, what in targets:
                        dependencies.append(
                            Dependency(
                                source=relative,
                                target=str(target).lstrip("./"),
                                dependency_type="extension-declaration",
                                language="JSON",
                                confidence=0.95,
                                evidence=Evidence(
                                    file=relative,
                                    line=1,
                                    excerpt=what,
                                    method="manifest field",
                                ),
                            )
                        )
            elif record.language == "HTML":
                page = describe_page(relative, text)
                system["screens"].append(
                    {
                        "file": relative,
                        "name": page["title"] or Path(relative).stem,
                        "caption": page["title"],
                        "controls": [
                            field["name"] or field["id"]
                            for form in page["forms"]
                            for field in form["fields"]
                            if field["name"] or field["id"]
                        ],
                        "event_handlers": [
                            asset["target"] for asset in page["assets"]
                        ],
                        "forms": page["forms"],
                        "inline_scripts": page["inline_scripts"],
                    }
                )

            if record.language in VB6_CODE_LANGUAGES or record.language == "Visual Basic 6 Project":
                vb6_texts[relative] = text
                vb6_languages[relative] = record.language

            if record.language == "Python":
                python_texts[relative] = text
            elif record.language == "Ruby":
                ruby_texts[relative] = text
            elif record.language == "Go":
                go_texts[relative] = text
            elif record.language == "Java":
                java_texts[relative] = text
            elif record.language == "PHP":
                php_texts[relative] = text
            elif record.language == "C#":
                csharp_texts[relative] = text
            elif record.language in PLSQL_LANGUAGES:
                plsql_texts[relative] = text
            analysed_texts[relative] = text
            text_languages[relative] = record.language

        except OSError as exc:
            unreadable.append({"path": relative, "error": redact_text(str(exc))})
        except Exception as exc:
            analysis_errors.append(
                {
                    "path": relative,
                    "error_type": type(exc).__name__,
                    "error": redact_text(str(exc)),
                }
            )
        # A run budget that is known only from the work itself is checked as the
        # work produces it, and the run stops at the first file that reaches the bound.
        # The owner's ruling of 28 December 2026 is that the count happens as far
        # as it can and the observation is a minimum: a tree is not read to the
        # end so that the run can discover afterwards that reading it was
        # forbidden. `definitions` counts the definitions the adapters extract
        # per file, `records` the dependency, finding and secret rows they
        # produce; both are rows this run would have reported.
        for name, counted in (
            ("definitions", len(symbols)),
            ("records", len(dependencies) + len(quality) + len(secrets)),
        ):
            # Only a count that reached the bound is recorded here: a run under
            # the bound keeps the numbers its own layers produce, so the limits
            # section is unchanged for every tree that fits.
            if counted < limits.value_of(name):
                continue
            budgets.observe(name, counted)
            if name in allowed_over:
                continue
            refuse(
                name,
                counted,
                f"the read pass, {position} of {len(catalogue)} files",
                limits.BOUNDS[name].consequence,
                at_least=True,
            )
            stopped_early = True
            break
        if stopped_early:
            break
        # The budget is checked at a batch boundary, not on every allocation:
        # the read pass holds one file at a time, so a run that crosses the
        # budget here has crossed it on something other than this loop, and the
        # stage named in the message says which.
        if memory.should_check(position):
            memory.check(f"the read pass, {position} of {len(catalogue)} files")

    if stopped_early:
        # A refused run keeps its refusal and discards its conclusions. Every
        # count below would be a count of the files read before the stop, and a
        # partial count printed as the tree's is the one thing the ruling
        # forbids, so nothing read here is carried into the report.
        files = []
        dependencies = []
        symbols = []
        rules = []
        compatibility = []
        unreadable = []
        truncated = []
        sniffed = {}
        analysis_errors = []
        analysed_files = 0
        analysed_languages = Counter()
        rule_candidates = []
        secrets = []
        quality = []
        system = {
            "entry_point": None,
            "screens": [],
            "data_model": [],
            "documents": [],
        }
        vb6_texts = {}
        vb6_languages = {}
        python_texts = {}
        ruby_texts = {}
        go_texts = {}
        java_texts = {}
        php_texts = {}
        csharp_texts = {}
        plsql_texts = {}
        analysed_texts = {}
        text_languages = {}
        unanalysed_languages = Counter()
        analysed_paths = {}
        tree_bytes = 0
        tree_lines = 0
        catalogue = []

    budgets.observe("bytes", tree_bytes)
    memory.check("the read pass")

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
        dependencies.extend(vb6_edges)

    # A connection string that names a configuration file is evidence only when
    # the file is in the tree. The reference that is not in the tree is recorded
    # as not checked, with its reason, instead of being reported as if read.
    from blackbox.families import connection_string_references

    project_paths = {item.path for item in files}
    references_not_checked: list[dict[str, object]] = []
    for path in sorted(analysed_texts):
        found, missed = connection_string_references(
            path, text_languages.get(path, ""), analysed_texts[path], project_paths
        )
        quality.extend(found)
        references_not_checked.extend(missed)

    # What each file is doing, from its own text, with the line behind each
    # reading. A signal map, not ownership: the report says so where it prints it.
    from blackbox.responsibility import map_project

    # What a VB6 project says its dependencies are, with the source of every
    # field. A tree with no .vbp or .vbg yields no rows, and the report says so.
    from blackbox.vb6_dependencies import build_dependency_identities

    vb6_dependencies = build_dependency_identities(
        {item.path: analysed_texts.get(item.path, "") for item in files}
    )

    responsibility_map = map_project(
        [(path, text_languages.get(path, ""), text) for path, text in analysed_texts.items()]
    )

    risks = assess_risks(
        files=files,
        dependencies=dependencies,
        compatibility=compatibility,
        unreadable=unreadable,
        secrets=secrets,
        quality=quality,
    )

    findings, risk_rows, finding_index = build_register(
        compatibility=compatibility,
        risks=risks,
        system=system,
        dependencies=dependencies,
        texts=vb6_texts,
        # The impact layer reads the whole tree for table use, and reads the
        # owner's answers only for this project.
        tree_texts=analysed_texts,
        facts=facts,
        project=project_path,
    )
    # Identity before ranking: a finding's identity is the shape that produced
    # it, not its line, so it survives the source moving under it. It is put on
    # the register's findings and on every risk row, because both are reported
    # items a reader will look for again.
    from blackbox.identity import assign as assign_identities

    symbol_rows = [
        {"file": symbol.file, "name": symbol.name, "line": symbol.line} for symbol in symbols
    ]

    def identity_rows(items: list[dict[str, Any]], evidence_of) -> list[dict[str, Any]]:
        return [
            {
                "title": item.get("title"),
                "file": evidence_of(item).get("file"),
                "line": evidence_of(item).get("line"),
                "excerpt": evidence_of(item).get("excerpt"),
            }
            for item in items
        ]

    def apply(items: list[dict[str, Any]], rows: list[dict[str, Any]]) -> None:
        for item, row in zip(items, rows):
            item["fingerprint"] = row["fingerprint"]
            item["stable_id"] = row["stable_id"]
            item["identity_collision"] = row["identity_collision"]
            # What the id rests on, said where a reader looks at the item: the
            # status, how many copies share the shape, and the places involved
            # when the content could not separate them.
            item["identity_status"] = row["identity_status"]
            item["identity_occurrences"] = row["identity_occurrences"]
            item["identity_note"] = row["identity_note"]

    finding_rows = identity_rows(findings, lambda item: item.get("evidence") or {})
    assign_identities(finding_rows, symbol_rows)
    apply(findings, finding_rows)

    def first_evidence(item: dict[str, Any]) -> dict[str, Any]:
        evidence = item.get("evidence") or []
        return evidence[0] if evidence else {}

    risk_identity_rows = identity_rows(risk_rows, first_evidence)
    assign_identities(risk_identity_rows, symbol_rows)
    apply(risk_rows, risk_identity_rows)

    # Every evidence item inside a risk row is a reported item too, and the
    # register's finding rows are built from them: each gets its own identity.
    evidence_items: list[dict[str, Any]] = []
    evidence_rows: list[dict[str, Any]] = []
    for risk in risk_rows:
        for item in risk.get("evidence") or []:
            evidence_items.append(item)
            evidence_rows.append(
                {
                    "title": item.get("title") or risk.get("title"),
                    "file": item.get("file"),
                    "line": item.get("line"),
                    "excerpt": item.get("excerpt"),
                }
            )
    assign_identities(evidence_rows, symbol_rows)
    apply(evidence_items, evidence_rows)

    identity_by_evidence: dict[tuple[Any, ...], dict[str, Any]] = {}
    for row, item in zip(evidence_rows, evidence_items):
        identity_by_evidence[(row["file"], row["line"], row["title"])] = item
        identity_by_evidence.setdefault((row["file"], row["line"]), item)
    for row in finding_index:
        source = identity_by_evidence.get(
            (row.get("file"), row.get("line"), row.get("title"))
        ) or identity_by_evidence.get((row.get("file"), row.get("line")))
        if source is None:
            continue
        row["fingerprint"] = source.get("fingerprint")
        row["stable_id"] = source.get("stable_id")
        row["identity_collision"] = source.get("identity_collision")
        row["identity_status"] = source.get("identity_status")
        row["identity_occurrences"] = source.get("identity_occurrences")
        row["identity_note"] = source.get("identity_note")

    # One content can have two locations without becoming two things: a symlink
    # and a byte-identical copy are the same content at a second path, and the
    # manifest already says so in its occurrence map. A finding in the second
    # location is an occurrence of the first, not a new finding. The count below
    # says both numbers, because a baseline that counted the copies as separate
    # findings would compare one thing to itself and call the difference a change.
    primary_location: dict[str, str] = {}
    if input_manifest is not None:
        for paths in input_manifest.occurrences.values():
            if len(paths) < 2:
                continue
            first = sorted(paths)[0]
            for path in paths:
                if path != first:
                    primary_location[path] = first
    occurrence_finding_ids: set[str] = set()
    for row in finding_index:
        primary = primary_location.get(str(row.get("file") or ""))
        row["occurrence_of"] = primary
        if primary:
            occurrence_finding_ids.add(str(row.get("id")))
    for risk in risk_rows:
        cited = [str(item) for item in risk.get("finding_ids") or []]
        risk["occurrence_finding_ids"] = sorted(
            finding_id for finding_id in cited if finding_id in occurrence_finding_ids
        )

    priorities = rank_compatibility_findings(compatibility, files, dependencies)
    excerpts: dict[tuple[str, object], str] = {}
    for risk in risk_rows:
        for item in risk.get("evidence") or []:
            if item.get("file"):
                excerpts.setdefault(
                    (str(item["file"]), item.get("line")),
                    str(item.get("excerpt") or ""),
                )
    for finding in findings:
        evidence = finding.get("evidence") or {}
        if evidence.get("file"):
            excerpts.setdefault(
                (str(evidence["file"]), evidence.get("line")),
                str(evidence.get("excerpt") or ""),
            )

    roadmap = build_roadmap(
        risks=risk_rows,
        compatibility=findings,
        system=system,
        files=files,
    )
    graph = build_dependency_graph(files, dependencies)
    # Two layers, kept apart on purpose: the import graph says which file needs
    # which file, the call layer says which function calls which. Neither is
    # derived from the other, and neither replaces the other in the report.
    memory.check("the call layer")
    call_graph = build_call_graph(
        python_texts,
        ruby_texts,
        go_texts,
        go_modules,
        java_texts,
        php_texts,
        csharp_texts,
        plsql_texts,
    )

    # The call layer is the largest single object a run holds, and its bytes are
    # needed once. They are produced here, while it is complete, and the layer is
    # reduced to the fields the two passes below and the page still read - so the
    # data-file layer, the guard layer, the probability view and the report build
    # all run beside a summary of the call layer instead of beside all of it.
    budgets.observe("definitions", int((call_graph.get("stats") or {}).get("definitions") or 0))
    # The count above is the confirmation of the read pass's, and it is the call
    # layer's own number: the read pass counts a definition row per definition,
    # the layer counts one node per name, so the read pass is the larger count
    # and trips first. If a tree ever reached this line over the bound with no
    # refusal recorded, the run is refused here rather than presented whole.
    if (
        budgets.reached.get("definitions")
        and "definitions" not in allowed_over
        and not any(item["budget"] == "definitions" for item in refusals)
    ):
        refuse(
            "definitions",
            budgets.observed.get("definitions", limits.value_of("definitions")),
            "the call layer",
            limits.BOUNDS["definitions"].consequence,
        )
    if spool_dir is not None:
        call_graph = _spool_call_layer(call_graph, Path(spool_dir))
        memory.check("the call layer, after it was written and released")
    # The data files of the tree and the keys the code reads from them, built
    # from the same text every other analyser read, before the tree is released.
    from blackbox.datafiles import analyse_data_files

    data_file_keys = analyse_data_files(analysed_texts, text_languages, call_graph)
    memory.check("the data-file layer")

    # Which code paths a guard actually covers, reading both install shapes: a
    # call the call layer can follow, and a bootstrap written to a startup path.
    from blackbox.guardcoverage import analyse_guard_coverage

    guard_coverage = analyse_guard_coverage(analysed_texts, text_languages, call_graph)
    memory.check("the guard-coverage layer")
    if any(row.get("entry_points_truncated") for row in guard_coverage.get("rows") or []):
        budgets.touch("entry_paths_per_install")
    if any(int(item.get("entry_points_truncated") or 0) for item in data_file_keys.get("reads") or []):
        budgets.touch("entry_points_per_read")
    evidence_index = build_evidence_index(graph)
    evidence_index.update(evidence_ids(finding_index, risk_rows))

    probability_view = build_probability_view(
        findings=finding_index,
        risks=risk_rows,
        priorities=priorities,
        files=files,
        dependencies=dependencies,
        system=system,
        excerpts=excerpts,
        texts=analysed_texts,
        trace=trace,
    )
    # The source tree is not kept past the estimate: nothing below reads it, and
    # holding every analysed file alive for the length of the report is how a
    # large tree turns into a memory problem.
    analysed_texts = {}

    apply_evidence_likelihood(risk_rows, probability_view)
    report_priorities = rank_all_findings(
        findings=finding_index,
        probability_view=probability_view,
        risks=risk_rows,
        files=files,
    )
    # One order everywhere: the findings table, the risk register and the
    # priority list all follow the same ranking, so a reader never has to work
    # out why an item is third in one table and seventh in another.
    order = {
        str(item["id"]): int(item["rank"])
        for item in report_priorities["items"]
    }
    finding_index.sort(key=lambda item: order.get(str(item["id"]), 10**6))

    budgets.observe("records", len(dependencies) + len(finding_index))
    # Same confirmation as `definitions` above: the read pass counted these rows
    # before they were deduplicated into findings, so it trips first, and a tree
    # that reached this line over the bound is refused here instead.
    if (
        budgets.reached.get("records")
        and "records" not in allowed_over
        and not any(item["budget"] == "records" for item in refusals)
    ):
        refuse(
            "records",
            budgets.observed.get("records", limits.value_of("records")),
            "the register",
            limits.BOUNDS["records"].consequence,
        )
    dependency_graph_json = graph_to_json(graph)
    dependency_graph_mermaid = graph_to_mermaid(graph)

    language_counts = Counter(item.language for item in files)
    maturity_counts = Counter(item.maturity for item in files)

    # One count per label, whatever the bytes: a discovery-only language is
    # counted and not analysed whether its files are text or binary, and the
    # analysed total never includes it.
    discovery_only_by_label = dict(
        Counter(
            item.language for item in files if item.maturity == "discovery-only"
        ).most_common()
    )
    discovery_only_files = sum(discovery_only_by_label.values())

    # The inventory the report prints is the rollup's, computed once, from the
    # manifest and this run's outcomes. Every number below that describes what
    # was read comes from here; nothing downstream counts the tree again.
    inventory = (
        rollup(input_manifest, analysis=analysed_paths)
        if input_manifest is not None
        else None
    )
    if inventory is not None:
        files_total = inventory.subject_denominator
        files_analysed = inventory.states["Analysed"]
        six_state = {
            "states": dict(inventory.states),
            "denominator": inventory.subject_denominator,
            # The rollup's own per-file answer, so a reader can check any single
            # file's state and reason instead of trusting a total.
            "by_path": dict(inventory.by_path),
            "reasons": dict(inventory.reasons),
            "pending": inventory.pending,
            "pending_count": inventory.pending_count,
            "pending_paths": inventory.pending_paths,
            "equation_complete": inventory.equation_complete,
        }
        input_contract = {
            "boundary": "manifest",
            "source_kind": input_manifest.source_kind,
            # The contract version, from the constant that defines it rather than a
            # second copy of the string here: a scanner that typed its own version could
            # disagree with the rules that produced the hashes beside it.
            "schema_version": input_manifest.schema_version,
            "head": input_manifest.head,
            "subject_hash": input_manifest.subject_hash,
            "mode_source": input_manifest.mode_source,
            "snapshot_state_hash": input_manifest.snapshot_state_hash,
            "scope_hash": input_manifest.scope_hash,
            "analyser_digest": input_manifest.analyser_digest,
            "note": "",
        }
        symlink_rows = {
            "in_tree": len(symlinks),
            "analysed": len([path for path in linked_sources if path in analysed_paths]),
            "refused": [
                {
                    "path": entry.path,
                    "reason": input_manifest.refusal_reasons.get(entry.path, ""),
                }
                for entry in symlinks
                if entry.path not in linked_sources
            ],
            "note": (
                "A symlink is not one of the six states: it has its own "
                "denominator. A link to a file inside the boundary is read under "
                "its own path, so the same content can carry findings under two "
                "paths; a link refused here was not read, and its reason is named."
            ),
        }
        # A submodule is outside the six for the same reason a symlink is, and
        # its contents are not walked: a claim does not cross a submodule
        # boundary. It is named rather than left out, so a reader can tell an
        # empty directory from one the engine did not open.
        submodule_rows = [
            {
                "path": entry.path,
                "state": input_manifest.dispositions.get(entry.path, ""),
                "reason": input_manifest.refusal_reasons.get(
                    entry.path, "contents_not_read_across_submodule_boundary"
                ),
                "read": False,
            }
            for entry in input_manifest.entries
            if entry.kind == "gitlink"
        ]
    else:
        files_total = len(files)
        files_analysed = analysed_files
        six_state = None
        symlink_rows = None
        submodule_rows = None
        input_contract = {
            "boundary": "directory_walk",
            "note": inventory_note,
        }

    report = {
        "product": {
            "name": "BLACKBOX",
            "version": __version__,
            "owner": "Nour Samir Mohamed El-Sayed Omar",
            "mode": "read-only static analysis",
        },
        "analysis": {
            "project_path": str(project_path),
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "host_platform": platform.platform(),
            "source_execution_performed": False,
            "execution_trace": trace.as_dict() if trace else None,
        },
        "summary": {
            "total_files": len(files),
            "legacy_files": sum(1 for item in files if item.legacy),
            "binary_files": sum(1 for item in files if item.binary),
            "unknown_files": sum(
                1 for item in files if item.language == "Unknown"
            ),
            "dependencies": len(dependencies),
            "symbols": len(symbols),
            "compatibility_findings": len(compatibility),
            "risks": len(risks),
            "unreadable_files": len(unreadable),
            "truncated_files": len(truncated),
            "analysis_errors": len(analysis_errors),
            "graph_nodes": graph["stats"]["node_count"],
            "graph_edges": graph["stats"]["edge_count"],
            "graph_imports": graph["stats"]["import_count"],
            "graph_edges_ambiguous": graph["stats"]["ambiguous_edges"],
            "call_nodes": call_graph["stats"]["definitions"],
            "call_edges": call_graph["stats"]["resolved_edges"],
            "unresolved_calls": call_graph["stats"]["unresolved_calls"],
            "evidence_items": evidence_index["evidence_count"],
            "priority_items": priorities["scored_findings"],
            # A finding at a second location of the same content is counted
            # apart from a finding: 4 rows over 2 copies of one file are one
            # finding and 3 occurrences, not 4 findings.
            "findings_distinct": len(finding_index) - len(occurrence_finding_ids),
            "finding_occurrences": len(occurrence_finding_ids),
            "risk_occurrence_findings": sum(
                len(risk.get("occurrence_finding_ids") or []) for risk in risk_rows
            ),
            "top_priority_file": (
                priorities["files"][0]["file"] if priorities["files"] else None
            ),
            "languages": dict(language_counts.most_common()),
            "adapter_maturity": dict(maturity_counts.most_common()),
        },
        "files": serialise(files),
        "dependencies": serialise(dependencies),
        "symbols": serialise(symbols),
        "compatibility": findings,
        "findings": finding_index,
        "risks": risk_rows,
        "owner_facts_needed": owner_facts(risk_rows),
        "priorities": report_priorities,
        "priorities_by_score": priorities,
        "probability": probability_view,
        "system": system,
        "roadmap": roadmap,
        "actions": roadmap["actions"],
        "dependency_graph": dependency_graph_json,
        "dependency_graph_mermaid": dependency_graph_mermaid,
        "call_graph": call_graph,
        # Which data files this tree holds, the keys each defines, the code that
        # reads each one, and the entry point that reaches that code.
        "data_file_keys": data_file_keys,
        # Every install function in the tree, the paths that install it, the
        # process each request path crosses, and covered / not covered / unknown
        # with the reason.
        "guard_coverage": guard_coverage,
        "evidence_index": evidence_index,
        "modernization": create_plan(files),
        "unreadable_files": unreadable,
        # References to configuration files this tree does not contain: named,
        # with the reason they were not read.
        "references_not_checked": references_not_checked,
        # Roles each file shows, with the line and signal for each. Not ownership.
        "responsibility_map": responsibility_map,
        # VB6 dependencies with the source of every field. installation and
        # runtime_reachability are NOT_PROVEN on every row.
        "vb6_dependencies": vb6_dependencies,
        # Files read only in part, with how much of each was read. A finding
        # from one of these carries `input_truncated`.
        "truncated_files": truncated,
        "analysis_errors": analysis_errors,
        "limits": budgets.section(),
        **(
            {
                "verdict": "cannot_determine",
                "refused": refusals,
                "override": (
                    {"budgets": sorted(allowed_over), "basis": "explicit permission for this run"}
                    if allowed_over
                    else None
                ),
            }
            if refusals
            else (
                {
                    "override": {
                        "budgets": sorted(allowed_over),
                        "basis": "explicit permission for this run",
                    }
                }
                if allowed_over
                else {}
            )
        ),
        **(
            {
                "business_rules": _business_rule_section(
                    rule_candidates,
                    budgets,
                    {"files": len(catalogue), "lines": tree_lines},
                )
            }
            if business_rules
            else {}
        ),
        # The trace in the order it was recorded, so a reader can see what ran
        # before what. It is a sequence and not a duration: this format records
        # events, not timings, and the section says so where it is read.
        "trace_waterfall": _trace_waterfall(trace),
        "coverage": {
            "files_total": files_total,
            "files_analysed": files_analysed,
            "files_discovery_only": discovery_only_files,
            "files_discovery_only_by_label": discovery_only_by_label,
            # Which labels were counted and not analysed, with their counts. A
            # bare total leaves the reader to guess whether a language they care
            # about is inside it; this names them, and says where they sit.
            "discovery_only_by_language": dict(
                Counter(
                    item.language
                    for item in files
                    if item.maturity == "discovery-only"
                ).most_common()
            ),
            "discovery_only_note": (
                "Counted and not analysed: these files were read, identified "
                "and counted, and they sit outside the analysed total above. "
                "Nothing was checked in them, so a zero for one of these "
                "languages is a statement about the tool, not about the code."
            ),
            "files_not_analysed": files_total - files_analysed - discovery_only_files,
            "unknown_format": sum(1 for item in files if item.language == "Unknown"),
            "coverage_percent": round(
                100.0 * files_analysed / files_total, 1
            ) if files_total else 0.0,
            # The six states gate 1 states, with the denominator they close on
            # and the files this run did not settle. Null when the source has no
            # manifest - a bare repository or a git directory - because such a
            # source has no six-state inventory and
            # inventing one would be the second count this block replaced. A plain
            # directory now has a manifest of its own and is not this branch.
            "six_state": six_state,
            # Which boundary the numbers above came from, and the identity of the
            # tree when it was a working tree. A reader can check the number
            # against the tree it names instead of taking it on trust.
            "input_contract": input_contract,
            "not_analysed_by_extension": dict(
                Counter(
                    (Path(item.path).suffix.lower() or "(no extension)")
                    for item in files
                    if item.language == "Unknown"
                ).most_common()
            ),
            # Why each unrecognised extension stayed unrecognised. A count on its
            # own tells the reader a file was skipped; the reason tells them
            # whether anything could have read it.
            "not_analysed_reasons": {
                extension: UNRECOGNISED_REASONS.get(
                    extension,
                    "no analyser is registered for this extension",
                )
                for extension in {
                    (Path(item.path).suffix.lower() or "(no extension)")
                    for item in files
                    if item.language == "Unknown"
                }
            },
            "unreadable": len(unreadable),
            "truncated": len(truncated),
            "analysis_errors": len(analysis_errors),
            "compatibility_rules": rule_coverage(
                analysed_languages,
                unanalysed_languages,
            ),
            "checks_run": [
                "language and file inventory",
                "symbols and dependency extraction where an adapter exists",
                "compatibility signatures",
                "risk assessment over the above",
            ],
            "checks_not_run": [
                "behavioural equivalence, no runtime was executed",
                "accuracy measurement, no ground-truth corpus exists",
            ],
        },
        "limitations": [
            f"Language support in v{__version__} is primarily heuristic (L1) via adapters.",
            "Binary Oracle Forms, Reports and FoxPro artefacts require authorised exports for deep analysis.",
            "Business-rule findings are candidates, not verified business facts.",
            "Dependencies extracted by regular expressions may contain false positives or omissions.",
            "No behavioural equivalence claim is made.",
            "No source code was executed or modified.",
        ],
    }

    if symlink_rows is not None:
        # Outside the six and named rather than dropped: a symlink and a
        # submodule each have their own denominator, and a source with no
        # manifest has neither to speak of.
        report["coverage"]["symlinks"] = symlink_rows
        report["coverage"]["submodules_not_read"] = submodule_rows

    report["capability_gaps"] = capability_gaps(
        project=str(project_path),
        files=files,
        sniffed=sniffed,
        coverage=report["coverage"],
    )
    report["adapter_limits"] = adapter_limits(files, analysed_languages, registry)
    report["pipeline"] = [
        {"stage": stage, "status": status, "what_it_produces": produces}
        for stage, status, produces in PIPELINE
    ]
    report["sniffed_unknowns"] = [
        {"path": path, **identity} for path, identity in sorted(sniffed.items())
    ]
    # Every counter in the summary is the length of the collection the report
    # body renders, computed here from those collections so the two cannot
    # disagree. A reader who trusts the summary and a reader who scrolls must
    # see the same numbers.
    report["summary"].update(
        {
            "total_files": len(report["files"]),
            "legacy_files": sum(1 for item in report["files"] if item["legacy"]),
            "binary_files": sum(1 for item in report["files"] if item["binary"]),
            "unknown_files": sum(
                1 for item in report["files"] if item["language"] == "Unknown"
            ),
            "dependencies": len(report["dependencies"]),
            "symbols": len(report["symbols"]),
            "compatibility_findings": len(report["compatibility"]),
            "risks": len(report["risks"]),
            "unreadable_files": len(report["unreadable_files"]),
            "analysis_errors": len(report["analysis_errors"]),
            "graph_edges": len(report["dependency_graph"]["edges"]),
            "graph_imports": report["dependency_graph"]["stats"]["import_count"],
            "graph_edges_ambiguous": report["dependency_graph"]["stats"]["ambiguous_edges"],
            "evidence_items": len(report["evidence_index"]["items"]),
            "priority_items": len(report["priorities"]["items"]),
            "top_priority_file": (
                report["priorities"]["files"][0]["file"]
                if report["priorities"]["files"]
                else None
            ),
        }
    )
    report["summary_check"] = {
        "dependencies": [len(report["dependencies"]), "dependencies"],
        "symbols": [len(report["symbols"]), "symbols"],
        "compatibility_findings": [len(report["compatibility"]), "compatibility"],
        "risks": [len(report["risks"]), "risks"],
        "graph_edges": [
            len(report["dependency_graph"]["edges"]),
            "dependency_graph.edges",
        ],
        "graph_imports": [
            report["dependency_graph"]["stats"]["import_count"],
            "dependency_graph.stats.import_count",
        ],
        "graph_edges_ambiguous": [
            report["dependency_graph"]["stats"]["ambiguous_edges"],
            "dependency_graph.stats.ambiguous_edges",
        ],
        "evidence_items": [
            len(report["evidence_index"]["items"]),
            "evidence_index.items",
        ],
        "priority_items": [len(report["priorities"]["items"]), "priorities.items"],
    }
    if truncated:
        _mark_truncated(report, {str(row["path"]) for row in truncated})
    # The provenance block is built from the finished numbers: the manifest hash
    # is over the files this run listed, and every number in the summary gets a
    # row that references the one entry naming what produced it. It is built
    # before the derived sections so those stay the last three keys of the
    # document, which is the order the streamed writer also produces. A report
    # whose numbers do not resolve is refused here rather than shipped.
    from blackbox.provenance import attach as attach_provenance

    attach_provenance(report, project_path)
    if include_review:
        report["finding_review"] = finding_review(report)
        report["six_question_check"] = six_question_check(report)
        report["criteria_status"] = criteria_status(report)
    if perspectives is not None:
        # The records are loaded and the section is built last, after every number
        # the section cites is settled. A record that does not validate raises
        # before a section is built, and the caller refuses the run with the field
        # named: a perspective the engine half-understands would ask questions in
        # a shape nobody wrote, and an answer to a question nobody asked is worse
        # than no answer.
        from blackbox.perspective import load as load_perspectives
        from blackbox.perspective import review as perspective_review

        report["perspective_review"] = perspective_review(
            report, load_perspectives(perspectives)
        )
    return report
