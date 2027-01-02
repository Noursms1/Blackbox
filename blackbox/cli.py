from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from blackbox import __version__
from blackbox import memory
from blackbox.reports import write_bundle
from blackbox.scanner import analyse_project
from blackbox.scan import scan_project
from blackbox import storage
from blackbox.compatibility import coverage_summary
from blackbox.ledger import store as ledger_store
from blackbox.ledger.export import export_csv, export_json, export_sarif
from blackbox.ledger.state import TransitionError
from blackbox import linkdigest
from blackbox.repo.apply import ApplyError, apply_proposal, rollback_proposal
from blackbox.repo.gitrunner import GitError
from blackbox.repo.propose import ProposeError, propose_fix
from blackbox.repo.verify import VerifyError, verify_patch
from blackbox.repo.workspace import WorkspaceError
from blackbox.repo import service as repo_service
from blackbox.trace import TraceFormatError, load_trace


def _add_db_arg(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--db",
        type=Path,
        default=None,
        help="SQLite database path (default: $BLACKBOX_HOME/blackbox.db or ~/.blackbox/blackbox.db).",
    )


def _legacy_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="blackbox",
        description=(
            "BLACKBOX Legacy System Intelligence and "
            "Modernization Engineering Platform"
        ),
    )
    parser.add_argument(
        "project",
        type=Path,
        help="Path to the source project to analyse.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("blackbox-output"),
        help="Report directory. Default: blackbox-output",
    )
    parser.add_argument(
        "--unlabeled",
        action="store_true",
        help=(
            "Write an internal report with no numbers: values carry [REDACTED] and the "
            "report declares the unlabeled scheme. A client report needs --engagement "
            "instead; one of the two is required."
        ),
    )
    parser.add_argument(
        "--engagement",
        default=None,
        help=(
            "The client engagement this report belongs to. Each distinct secret then "
            "carries an ordinal - [REDACTED-1], [REDACTED-2] - assigned once per "
            "engagement and kept in the evidence register, so the same value keeps its "
            "number across runs and the client can see it repeated. Numbers are not "
            "comparable across engagements. Without this flag values carry [REDACTED] "
            "and no number is invented."
        ),
    )
    parser.add_argument(
        "--trace",
        type=Path,
        default=None,
        help=(
            "Optional execution trace (run log, access log or profiler trace) in "
            "the blackbox-trace v1 format. It turns observed execution into "
            "evidence; without it every estimate stays static."
        ),
    )
    parser.add_argument(
        "--allow-over-budget",
        default="",
        help=(
            "Comma-separated run budgets this run is permitted to exceed: files, "
            "bytes, definitions, records. The report records the permission."
        ),
    )
    parser.add_argument(
        "--business-rules",
        action="store_true",
        help=(
            "Include business-rule candidates as a workflow, one column per file, "
            "each with its citation. Off by default: the owner removed these rows "
            "once for being keyword hits with no rule content, and this form is "
            "the case for bringing them back, not a decision to."
        ),
    )
    parser.add_argument(
        "--facts",
        type=Path,
        default=None,
        help=(
            "Owner-facts store to read answers from (default: "
            "$BLACKBOX_HOME/owner_facts.json or ~/.blackbox/owner_facts.json when "
            "it exists). Answers are matched to this project only."
        ),
    )
    return parser


def _scan_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="blackbox scan")
    parser.add_argument("path", type=Path, help="Path to the source project to analyse.")
    parser.add_argument("--project", required=True, help="Project name.")
    parser.add_argument("--resume", action="store_true", help="Resume the last incomplete scan.")
    parser.add_argument(
        "--checkpoint-every",
        type=int,
        default=100,
        help="Save a checkpoint every N files (default: 100).",
    )
    _add_db_arg(parser)
    return parser


def _scans_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="blackbox scans")
    sub = parser.add_subparsers(dest="scans_command")

    scans_list = sub.add_parser("list", help="List scans for a project.")
    scans_list.add_argument("--project", required=True, help="Project name.")
    _add_db_arg(scans_list)

    scans_show = sub.add_parser("show", help="Show one scan by ID.")
    scans_show.add_argument("scan_id", type=int, help="Scan ID.")
    _add_db_arg(scans_show)
    return parser


def _run_legacy(
    project: Path,
    out: Path,
    trace_path: Path | None = None,
    facts_path: Path | None = None,
    business_rules: bool = False,
    allow_over_budget: set[str] | None = None,
    engagement: str | None = None,
    unlabeled: bool = False,
) -> int:
    from blackbox.ownerfacts import OwnerFacts, default_path
    from blackbox.redaction_marks import engagement_marks

    # A client report is written for an engagement or not at all. The unnumbered report is
    # still available, but only by asking for it: an absent flag used to mean "no numbers",
    # which produced a report that looked complete and could never be compared with the
    # next one.
    if engagement and unlabeled:
        raise ValueError(
            "report_engagement_and_unlabeled: this run names an engagement and asks for an"
            " unlabeled report; a report is one or the other, so choose"
        )
    if not engagement and not unlabeled:
        raise ValueError(
            "report_needs_engagement: a client report is written for an engagement, so"
            " each hidden value carries a number that can be read back later. Pass"
            " --engagement <name> (create it once with `blackbox engagement create`), or"
            " --unlabeled for an internal report that declares it carries no numbers"
        )

    output = out.resolve()
    output.mkdir(parents=True, exist_ok=True)

    print(f"BLACKBOX v{__version__}")
    print(f"Analysing: {project.resolve()}")
    print("Safety mode: read-only; imported source will not be executed.")

    # The store is read only when it is named or already exists, and it is
    # matched to this project by identity: an answer given for another system is
    # never applied here. Which store was read is printed, so a report never
    # depends on ambient state without saying so.
    store_path = facts_path if facts_path is not None else default_path()
    facts = OwnerFacts(store_path) if store_path.exists() else None
    if facts is not None:
        recorded = len(facts.entries(project))
        print(f"Owner facts: {store_path} ({recorded} answer(s) for this project)")

    trace = None
    if trace_path is not None:
        try:
            trace = load_trace(trace_path)
        except TraceFormatError as error:
            print(f"Trace refused: {error}", file=sys.stderr)
            print("No report was written: a trace is either read whole or not at all.")
            return 2
        print(
            f"Execution trace: {trace_path} ({trace.records} record(s), "
            f"{len(trace.hits)} file(s))"
        )

    # The register is open across the analysis and the write, because the marks are
    # assigned where the values are first seen - in the findings, as they are read - and
    # the report must print the number the register gave, not a second one. A run that
    # names no engagement gets no register and prints the plain marker.
    marks_summary: dict[str, object] | None = None
    with engagement_marks(engagement) as marks:
        report = analyse_project(
            project,
            trace=trace,
            include_review=False,
            facts=facts,
            spool_dir=output,
            business_rules=business_rules,
            allow_over_budget=allow_over_budget,
        )

        # The report is the last large object a run holds, and the writer builds the
        # page and the CSV views from it. Both are inside the budget check, so a
        # tree whose report does not fit is refused with this stage named instead of
        # being killed while a file is half written.
        memory.check("the report, before it is written")
        write_bundle(report, output, marks=marks, unlabeled=unlabeled)
        memory.check("the report, after it is written")
        if marks is not None:
            marks_summary = {
                "engagement": marks.engagement,
                "marks": len(marks),
                "alg": marks.alg,
            }
    summary = report["summary"]

    print("")
    print("Analysis completed.")
    print(f"Files: {summary['total_files']}")
    print(f"Legacy files: {summary['legacy_files']}")
    print(f"Dependencies: {summary['dependencies']}")
    print(f"Compatibility findings: {summary['compatibility_findings']}")
    print(f"Risks: {summary['risks']}")
    coverage = report.get("coverage") or {}
    if coverage:
        print(
            f"Coverage: {coverage.get('files_analysed', 0)} of {coverage.get('files_total', 0)} "
            f"files analysed, {coverage.get('files_not_analysed', 0)} not analysed"
        )
        rule_counts = coverage_summary(coverage.get("compatibility_rules"))
        print(
            "Compatibility rule coverage: "
            f"{rule_counts['targeted_files']} files in targeted languages, "
            f"{rule_counts['limited_files']} with limited rules, "
            f"{rule_counts['uncovered_files']} not analysed"
        )
        priorities = report.get("priorities") or {}
        top_files = priorities.get("files") or []
        if top_files:
            print(
                f"Priority list: {priorities.get('scored_findings', 0)} ranked findings, "
                f"top file: {top_files[0]['file']} (score {top_files[0]['score']})"
            )
        if summary["compatibility_findings"] == 0:
            print(
                "Zero compatibility findings means no rule matched, "
                "not that the code is compatible."
            )
    print(f"Graph edges: {summary['graph_edges']}")
    if summary.get("call_edges") is not None:
        print(
            f"Call edges: {summary['call_edges']} resolved, "
            f"{summary['unresolved_calls']} unresolved"
        )
    print(f"Evidence items: {summary['evidence_items']}")
    if marks_summary is not None:
        print(
            "Redaction marks: "
            f"[{marks_summary['engagement']}] {marks_summary['marks']} distinct value(s), "
            f"[REDACTED-n] per engagement ({marks_summary['alg']})"
        )
    print(f"HTML report: {output / 'report.html'}")
    print(f"JSON report: {output / 'report.json'}")
    print(f"Dependency graph: {output / 'dependency_graph.json'}")
    if (output / "call_graph.json").exists():
        print(f"Call graph: {output / 'call_graph.json'}")
    print(f"Mermaid graph: {output / 'dependency_graph.mmd'}")
    print(f"Evidence index: {output / 'evidence_index.json'}")
    return 0


def _answer_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="blackbox answer")
    parser.add_argument("report", type=Path, help="A report.json this engine wrote.")
    parser.add_argument("--out", type=Path, default=None, help="Where to write the answer IR.")
    return parser


def _run_answer(argv: list[str]) -> int:
    """Gate 9's answer: emitted by the engine, checked before it is written."""

    from blackbox.answer import AnswerWithoutEvidence, build_answer

    args = _answer_parser().parse_args(argv)
    document = json.loads(args.report.read_text(encoding="utf-8"))
    try:
        answer = build_answer(document)
    except AnswerWithoutEvidence as exc:
        print(f"Answer refused: {exc}", file=sys.stderr)
        print("No answer was written: an answer without evidence is a defect.", file=sys.stderr)
        return 2
    out = args.out or args.report.with_name("answer.json")
    out.write_text(json.dumps(answer, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Answer: {answer['answered']} of {len(answer['panels'])} questions answered, "
          f"{len(answer['sources'])} numbered sources")
    print(f"Written: {out}")
    return 0


def _run_engagement(argv: list[str]) -> int:
    """Open an engagement: the one explicit step that creates one.

    A report never creates an engagement. A mistyped name on the report path is refused
    there, before a mark or a report, instead of opening a second sequence beside the real
    one - and the sequence is what a client's next report is read against.
    """

    from blackbox.redaction_marks import create_engagement

    parser = argparse.ArgumentParser(prog="blackbox engagement")
    sub = parser.add_subparsers(dest="engagement_command", required=True)
    create = sub.add_parser(
        "create", help="Open an engagement: its own name, its own key, its own numbering."
    )
    create.add_argument("name", help="The engagement's name, as the client engagement is called.")
    _add_db_arg(create)
    args = parser.parse_args(argv)

    if args.engagement_command != "create":
        return 2
    result = create_engagement(args.name, db=args.db)
    print(f"Engagement: {result['engagement']}")
    print(f"State: {'created' if result['created'] else 'already open'}")
    print(f"Marks: {result['marks']}")
    print(f"Key: {result['key_path']} ({result['algorithm']})")
    return 0


def _run_scan(argv: list[str]) -> int:
    args = _scan_parser().parse_args(argv)
    result = scan_project(
        args.path,
        project_name=args.project,
        db=args.db,
        resume=args.resume,
        checkpoint_every=args.checkpoint_every,
    )
    print(f"BLACKBOX v{__version__}")
    print(f"Project: {result['project']}")
    print(f"Scan ID: {result['scan_id']}")
    print(f"Total files: {result['total_files']}")
    print(f"Analysed files: {result['analysed_files']}")
    print(f"Skipped files: {result['skipped_files']}")
    print(f"Removed files: {result['removed_files']}")
    print(f"Dependencies: {result['dependencies']}")
    print(f"Evidence items: {result['evidence_items']}")
    print(f"Status: {result['status']}")
    # v0.4 ledger counters (additive)
    if 'ledger_status' in result:
        print(f"Ledger status: {result['ledger_status']}")
        print(f"Ledger new: {result.get('ledger_new', 0)}")
        print(f"Ledger reopened: {result.get('ledger_reopened', 0)}")
        print(f"Ledger recheck: {result.get('ledger_recheck', 0)}")
        print(f"Ledger resolved: {result.get('ledger_resolved', 0)}")
        print(f"Ledger removed: {result.get('ledger_removed', 0)}")
        if result.get('ledger_rekeyed'):
            print(f"Ledger re-keyed: {result.get('ledger_rekeyed')}")
        print(f"Unmapped findings: {result.get('unmapped_findings', 0)}")
        if result.get('ledger_error'):
            print(f"Ledger error: {result['ledger_error']}")
    print(f"Database: {result['db']}")
    if result.get('ledger_status') == 'failed':
        return 1
    return 0


def _run_scans(argv: list[str]) -> int:
    args = _scans_parser().parse_args(argv)
    if args.scans_command == "list":
        conn = storage.open_db(args.db)
        try:
            rows = storage.list_scans(conn, args.project)
        finally:
            conn.close()
        if not rows:
            print(f"No scans found for project: {args.project}")
            return 0
        print(f"Scans for project: {args.project}")
        for row in rows:
            print(
                f"- #{row['id']} status={row['status']} total={row['total_files']} "
                f"analysed={row['analysed_files']} skipped={row['skipped_files']} "
                f"removed={row['removed_files']} deps={row['dependencies_count']} "
                f"evidence={row['evidence_count']} started={row['started_at']}"
            )
        return 0

    if args.scans_command == "show":
        conn = storage.open_db(args.db)
        try:
            row = storage.show_scan(conn, args.scan_id)
        finally:
            conn.close()
        if not row:
            print(f"Scan not found: {args.scan_id}", file=sys.stderr)
            return 2
        print(f"Scan ID: {row['id']}")
        print(f"Project: {row['project_name']}")
        print(f"Status: {row['status']}")
        print(f"Root path: {row['root_path']}")
        print(f"Started: {row['started_at']}")
        print(f"Finished: {row['finished_at']}")
        print(f"Total files: {row['total_files']}")
        print(f"Analysed files: {row['analysed_files']}")
        print(f"Skipped files: {row['skipped_files']}")
        print(f"Removed files: {row['removed_files']}")
        print(f"Dependencies: {row['dependencies_count']}")
        print(f"Evidence items: {row['evidence_count']}")
        print(f"Checkpoint every: {row['checkpoint_every']}")
        if row.get("checkpoint"):
            cp = row["checkpoint"]
            print(
                f"Checkpoint: next_index={cp['next_index']} "
                f"analysed={cp['analysed_files']} skipped={cp['skipped_files']} at={cp['updated_at']}"
            )
        return 0

    _scans_parser().print_help()
    return 2


def _ledger_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="blackbox ledger")
    sub = parser.add_subparsers(dest="ledger_command")

    p_list = sub.add_parser("list", help="List update items for a project.")
    p_list.add_argument("--project", required=True)
    p_list.add_argument("--status")
    p_list.add_argument("--reason")
    p_list.add_argument("--min-priority", type=float)
    p_list.add_argument("--owner")
    p_list.add_argument("--format", choices=["table", "json"], default="table")
    _add_db_arg(p_list)

    p_show = sub.add_parser("show", help="Show one update item.")
    p_show.add_argument("id", type=int)
    _add_db_arg(p_show)

    p_set = sub.add_parser("set", help="Set status/owner for an update item.")
    p_set.add_argument("id", type=int)
    p_set.add_argument("--status", required=True)
    p_set.add_argument("--owner")
    p_set.add_argument("--note")
    p_set.add_argument("--actor")
    _add_db_arg(p_set)

    p_drift = sub.add_parser("drift", help="Show drift between two scans.")
    p_drift.add_argument("--project", required=True)
    p_drift.add_argument("--since-scan", type=int, required=True)
    p_drift.add_argument("--until-scan", type=int)
    p_drift.add_argument("--format", choices=["table", "json"], default="table")
    _add_db_arg(p_drift)

    p_export = sub.add_parser("export", help="Export update items.")
    p_export.add_argument("--project", required=True)
    p_export.add_argument("--format", choices=["csv", "json", "sarif"], required=True)
    p_export.add_argument("--out", type=Path, required=True)
    _add_db_arg(p_export)

    return parser


def _print_items_table(items: list[dict[str, Any]]) -> None:
    if not items:
        print("No update items found.")
        return
    for item in items:
        owner = item.get("owner") or "-"
        print(
            f"- #{item['id']} [{item['status']}] p={item['priority_score']} "
            f"{item['reason_code']} {item['path']} (owner={owner})"
        )


def _run_ledger(argv: list[str]) -> int:
    args = _ledger_parser().parse_args(argv)
    cmd = args.ledger_command
    if not cmd:
        _ledger_parser().print_help()
        return 2

    conn = storage.open_db(getattr(args, "db", None))
    try:
        if cmd == "list":
            statuses = [s.strip() for s in args.status.split(",") if s.strip()] if args.status else None
            reasons = [s.strip() for s in args.reason.split(",") if s.strip()] if args.reason else None
            try:
                items = ledger_store.list_items(
                    conn,
                    project_name=args.project,
                    statuses=statuses,
                    reasons=reasons,
                    min_priority=args.min_priority,
                    owner=args.owner,
                )
            except KeyError:
                print(f"Project not found: {args.project}", file=sys.stderr)
                return 2
            if args.format == "json":
                import json
                print(json.dumps(items, ensure_ascii=False, indent=2, default=str))
            else:
                print(f"Update items for project: {args.project}")
                _print_items_table(items)
            return 0

        if cmd == "show":
            row = ledger_store.get_item(conn, args.id)
            if not row:
                print(f"Update item not found: {args.id}", file=sys.stderr)
                return 2
            item = dict(row)
            for key in [
                "id", "project_name", "path", "reason_code", "title", "severity",
                "exposure", "centrality", "confidence", "priority_score", "status",
                "owner", "decision_note", "first_seen_scan", "last_seen_scan",
                "last_line", "last_excerpt", "fingerprint", "created_at", "updated_at",
            ]:
                print(f"{key}: {item.get(key)}")
            return 0

        if cmd == "set":
            try:
                result = ledger_store.set_item_status(
                    conn,
                    item_id=args.id,
                    to_status=args.status,
                    owner=args.owner,
                    note=args.note,
                    actor_explicit=args.actor,
                    now=storage.utc_now(),
                )
            except KeyError:
                print(f"Update item not found: {args.id}", file=sys.stderr)
                return 2
            except TransitionError as exc:
                print(str(exc), file=sys.stderr)
                return exc.code
            print(f"Update item #{result['id']}: {result['from_status']} -> {result['to_status']}")
            print(f"Actor: {result['actor']}")
            if result.get("owner"):
                print(f"Owner: {result['owner']}")
            return 0

        if cmd == "drift":
            try:
                result = ledger_store.drift_items(
                    conn,
                    project_name=args.project,
                    since_scan=args.since_scan,
                    until_scan=args.until_scan,
                )
            except KeyError:
                print(f"Project not found: {args.project}", file=sys.stderr)
                return 2
            except LookupError as exc:
                print(f"Scan not found: {exc}", file=sys.stderr)
                return 2
            if args.format == "json":
                import json
                print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
            else:
                print(f"Drift for project: {result['project']}")
                print(f"Since scan: {result['since_scan']}")
                print(f"Until scan: {result['until_scan']}")
                print(f"New: {len(result['new'])}")
                print(f"Reopened: {len(result['reopened'])}")
                print(f"Needs recheck: {len(result['recheck'])}")
                print(f"Resolved: {len(result['resolved'])}")
                print(f"Removed: {len(result['removed'])}")
                print(f"Unchanged: {result['unchanged_count']}")
            return 0

        if cmd == "export":
            try:
                items = ledger_store.list_items(conn, project_name=args.project)
            except KeyError:
                print(f"Project not found: {args.project}", file=sys.stderr)
                return 2
            out = args.out.resolve()
            filters = {"project": args.project}
            if args.format == "csv":
                export_csv(items, project=args.project, out=out)
            elif args.format == "json":
                export_json(items, project=args.project, out=out, exported_at=storage.utc_now(), filters=filters)
            elif args.format == "sarif":
                export_sarif(items, project=args.project, out=out)
            else:
                print(f"Unsupported format: {args.format}", file=sys.stderr)
                return 2
            print(f"Exported {args.format.upper()} ledger: {out}")
            return 0

        _ledger_parser().print_help()
        return 2
    finally:
        conn.close()


def _run_repo(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="blackbox repo")
    sub = parser.add_subparsers(dest="repo_command")

    add = sub.add_parser("add", help="Add a repository workspace.")
    add.add_argument("name")
    add.add_argument("source")
    add.add_argument("--allow-local", action="store_true")
    add.add_argument("--authorized-by")
    add.add_argument("--ref")
    add.add_argument("--depth", type=int, default=1)
    _add_db_arg(add)

    ls = sub.add_parser("list", help="List repository workspaces.")
    _add_db_arg(ls)

    show = sub.add_parser("show", help="Show repository workspace.")
    show.add_argument("name")
    _add_db_arg(show)

    scan = sub.add_parser("scan", help="Scan a repository workspace.")
    scan.add_argument("name")
    scan.add_argument("--resume", action="store_true")
    scan.add_argument("--checkpoint-every", type=int, default=100)
    _add_db_arg(scan)

    sync = sub.add_parser("sync", help="Sync a git repository workspace.")
    sync.add_argument("name")
    sync.add_argument("--allow-local", action="store_true")
    _add_db_arg(sync)

    rm = sub.add_parser("remove", help="Remove a repository workspace.")
    rm.add_argument("name")
    rm.add_argument("--purge", action="store_true")
    rm.add_argument("--yes", action="store_true")
    _add_db_arg(rm)

    apply_p = sub.add_parser("apply", help="Apply a stored proposal to workspace source.")
    apply_p.add_argument("name")
    apply_p.add_argument("--proposal", type=int, required=True, help="Proposal ID to apply.")
    apply_p.add_argument("--item", type=int, default=None, help="Ledger item ID (defaults to proposal item).")
    apply_p.add_argument("--yes", action="store_true", help="Non-interactive confirmation (required if not a TTY).")
    apply_p.add_argument("--verify-timeout", type=int, default=600, help="Sandbox re-verify timeout in seconds (default: 600).")
    apply_p.add_argument("--applied-by", required=True, help="The identity applying this change. Required, and it may not be the proposer: the separation of duties is checked against it.")
    _add_db_arg(apply_p)

    rollback_p = sub.add_parser("rollback", help="Rollback an applied proposal on its apply branch.")
    rollback_p.add_argument("name")
    rollback_p.add_argument("--rollback", type=int, required=True, dest="rollback_id", help="Applied proposal ID to rollback.")
    rollback_p.add_argument("--yes", action="store_true", help="Non-interactive confirmation (required if not a TTY).")
    _add_db_arg(rollback_p)

    propose_p = sub.add_parser("propose", help="Propose a fix for a ledger item (writes patch outside source).")
    propose_p.add_argument("name")
    propose_p.add_argument("--item", type=int, required=True, help="Ledger item ID to propose a fix for.")
    propose_p.add_argument("--out", type=Path, default=None, help="Patch output path (default: workspace proposals dir).")
    _add_db_arg(propose_p)

    verify_p = sub.add_parser("verify", help="Verify a patch in a sandbox (read-only).")
    verify_p.add_argument("name")
    verify_p.add_argument("--patch", type=Path, default=None, help="Patch file to verify. Omit it with --proposal: an intent is materialised from the file it names.")
    verify_p.add_argument("--item", type=int, default=None, help="Ledger item ID to verify against.")
    verify_p.add_argument("--proposal", type=int, default=None, help="Proposal ID this patch belongs to; the verification is recorded against it.")
    _add_db_arg(verify_p)

    key_p = sub.add_parser("key", help="The link key: its generation, or rotate it.")
    key_p.add_argument("--rotate", action="store_true", help="Retire the current key and create the next one. Every row made under the retired key refuses by name.")
    key_p.add_argument("--yes", action="store_true", help="Non-interactive confirmation for --rotate.")
    _add_db_arg(key_p)

    args = parser.parse_args(argv)
    cmd = args.repo_command
    try:
        if cmd == "add":
            res = repo_service.add_repo(
                name=args.name,
                source=args.source,
                allow_local=args.allow_local,
                authorized_by=args.authorized_by,
                ref=args.ref,
                depth=args.depth,
                db=args.db,
            )
            print(f"Added repository: {res['name']}")
            print(f"Workspace: {res['workspace']}")
            print(f"Source: {res['source_ref']}")
            print(f"Commit: {res.get('commit_sha') or '-'}")
            print(f"License: {res.get('license_detected') or 'unknown'}")
            counts = res.get('precheck_counts', {})
            if counts:
                summary = ", ".join(f"{k}={v}" for k, v in sorted(counts.items()))
                print(f"Prechecks: {summary}")
            else:
                print("Prechecks: none")
            if res.get('read_only_warning'):
                print(f"Warning: {res['read_only_warning']}")
            return 0

        if cmd == "key":
            if not args.rotate:
                try:
                    print(f"algorithm: {linkdigest.current_alg(create=False)}")
                except linkdigest.LinkKeyMissing as missing:
                    print(str(missing))
                    return 2
                print(f"key file: {linkdigest.key_path()}")
                return 0
            if not args.yes and not sys.stdin.isatty():
                print("Refusing to rotate the link key without --yes in non-interactive mode")
                return 2
            res = linkdigest.rotate()
            print(f"retired: {res['retired']}")
            print(f"current: {res['current']}")
            print(f"retired key kept at: {res['retired_path']}")
            print("Verifications made under the retired key refuse by name from now on.")
            return 0

        if cmd == "list":
            rows = repo_service.list_repos(db=args.db)
            if not rows:
                print("No repositories.")
                return 0
            print(f"{'NAME':<20} {'TYPE':<8} {'LAST_COMMIT':<14} {'LAST_SCAN':<10} STATUS")
            for r in rows:
                status = 'removed' if r.get('removed_at') else 'active'
                commit = (r.get('last_commit') or '-')[:12]
                scan_id = str(r.get('last_scan_id') or '-')
                print(f"{r['name']:<20} {str(r.get('source_type') or '-'):<8} {commit:<14} {scan_id:<10} {status}")
            return 0

        if cmd == "show":
            res = repo_service.show_repo(args.name, db=args.db)
            meta = res.get('meta') or {}
            snap = res.get('last_snapshot') or {}
            scan = res.get('last_scan') or {}
            name = res['name']
            source = meta.get('source_ref') or (res.get('project') or {}).get('source_ref') or '-'
            commit = meta.get('commit_sha') or snap.get('commit_sha') or '-'
            license_detected = meta.get('license_detected') or (res.get('project') or {}).get('license_detected') or 'unknown'
            print(f"Name: {name}")
            print(f"Source: {source}")
            print(f"Commit: {commit}")
            print(f"License: {license_detected}")
            print(f"Last scan: {scan.get('id') or '-'}")
            counts = {}
            for f in res.get('precheck_findings', []):
                k = f['kind']
                counts[k] = counts.get(k, 0) + 1
            summary = ", ".join(f"{k}={v}" for k, v in sorted(counts.items())) if counts else 'none'
            print(f"Prechecks: {summary}")
            return 0

        if cmd == "scan":
            res = repo_service.scan_repo(args.name, db=args.db, resume=args.resume, checkpoint_every=args.checkpoint_every)
            print(f"Scan completed: {res['project']}")
            print(f"Scan ID: {res['scan_id']}")
            print(f"Commit: {res.get('commit_sha') or '-'}")
            print(f"Files: {res['total_files']}")
            print(f"Analysed: {res['analysed_files']}")
            print(f"Skipped: {res['skipped_files']}")
            print(f"Removed files: {res.get('removed_files', 0)}")
            print(f"Status: {res.get('status', 'completed')}")
            print(f"Ledger status: {res.get('ledger_status', '-')}")
            print(f"Ledger new: {res.get('ledger_new', 0)}")
            print(f"Ledger reopened: {res.get('ledger_reopened', 0)}")
            print(f"Ledger recheck: {res.get('ledger_recheck', 0)}")
            print(f"Ledger resolved: {res.get('ledger_resolved', 0)}")
            print(f"Ledger removed: {res.get('ledger_removed', 0)}")
            print(f"Unmapped findings: {res.get('unmapped_findings', 0)}")
            if res.get('ledger_error'):
                print(f"Ledger error: {res['ledger_error']}")
            return 1 if res.get('ledger_status') == 'failed' else 0

        if cmd == "sync":
            res = repo_service.sync_repo(args.name, db=args.db, allow_local=args.allow_local)
            if res.get('status') == 'up_to_date':
                print(res.get('message') or f"Up to date at {res.get('commit_sha')}")
                return 0
            if res.get('status') == 'unsupported':
                print(res.get('message', 'Sync not supported for this source type.'))
                return 2
            print(f"Synced: {res['name']}")
            print(f"From: {res['from']}")
            print(f"To: {res['to']}")
            print(f"Scan ID: {res.get('scan_id')}")
            print(f"Ledger new: {res.get('ledger_new', 0)}")
            print(f"Ledger reopened: {res.get('ledger_reopened', 0)}")
            print(f"Ledger recheck: {res.get('ledger_recheck', 0)}")
            print(f"Ledger resolved: {res.get('ledger_resolved', 0)}")
            print(f"Ledger removed: {res.get('ledger_removed', 0)}")
            return 0

        if cmd == "remove":
            # confirm for --purge unless --yes
            if args.purge and not args.yes:
                answer = input(f"Purge workspace for '{args.name}'? This deletes workspace files only (DB kept). [y/N]: ")
                if answer.strip().lower() not in {"y", "yes"}:
                    print("Aborted.")
                    return 2
            res = repo_service.remove_repo(args.name, db=args.db, purge=args.purge, yes=True if args.purge else args.yes)
            print(f"Removed: {res['name']}")
            print(f"Workspace purged: {'yes' if res.get('purged') else 'no'}")
            return 0

        if cmd == "apply":
            try:
                res = apply_proposal(
                    actor=args.applied_by,
                    name=args.name,
                    proposal_id=args.proposal,
                    item_id=args.item,
                    yes=args.yes,
                    db=args.db,
                    verify_timeout=args.verify_timeout,
                )
            except ApplyError as exc:
                print(str(exc), file=sys.stderr)
                return exc.exit_code
            print(f"Applied proposal #{res['proposal_id']} item #{res['item_id']} for project {args.name}.")
            print(f"Branch: {res['branch']}")
            print(f"Base SHA: {res['base_sha']}")
            print(f"Commit: {res['apply_commit_sha']}")
            print(f"Patch SHA-256: {res['patch_sha256']}")
            print(f"Status: {res['status']}")
            print(f"applied_id: {res['applied_id']}")
            print("NOTE: base branch unchanged; merge the apply branch manually when ready.")
            return 0

        if cmd == "rollback":
            try:
                res = rollback_proposal(
                    name=args.name,
                    applied_id=args.rollback_id,
                    yes=args.yes,
                    db=args.db,
                )
            except ApplyError as exc:
                print(str(exc), file=sys.stderr)
                return exc.exit_code
            print(f"Rolled back applied proposal #{res['applied_id']}.")
            print(f"Branch: {res['branch']}")
            print(f"Base SHA: {res['base_sha']}")
            print(f"Status: {res['status']}")
            print("NOTE: base branch unchanged; apply commit removed from apply branch.")
            return 0

        if cmd == "propose":
            try:
                res = propose_fix(
                    name=args.name,
                    item_id=args.item,
                    out=args.out,
                    db=args.db,
                )
            except ProposeError as exc:
                print(str(exc), file=sys.stderr)
                return exc.exit_code
            if res.get("patch_stored", True):
                print(f"Patch: {res['patch_path']}")
            else:
                print(
                    "Patch: not stored - this proposal is an intent, and the patch is"
                    " materialised from the file at verify and apply time"
                )
                if res.get("masked_path"):
                    print(f"Masked view: {res['masked_path']} (to read, not to apply)")
            print(f"SHA-256: {res['sha256']}")
            print(f"Item: {res['item_id']}")
            print(f"Proposal: {res['proposal_id']}")
            evidence = res["evidence"]
            print("Files: " + ", ".join(f["path"] for f in evidence["files"]))
            dependents = evidence["dependents"]
            print(
                f"Dependents: {dependents['count']}"
                f" ({dependents['rows_naming_no_file_in_this_project']} rows name no file"
                " in this project)"
            )
            print(f"Verify with: {evidence['verification']['command']}")
            return 0

        if cmd == "verify":
            try:
                res = verify_patch(
                    name=args.name,
                    patch_path=args.patch,
                    against_item_id=args.item,
                    proposal_id=getattr(args, "proposal", None),
                    db=args.db,
                )
            except VerifyError as exc:
                print(str(exc), file=sys.stderr)
                return exc.exit_code
            result = res.get("result", "not_fixed")
            print(f"Result: {result}")
            if res.get("proposal_id") is not None:
                print(f"Proposal: {res['proposal_id']}")
            refusal = res.get("refusal")
            if refusal:
                print(f"Refusal: {refusal['reason']} - {refusal['message']}")
            if res.get("delta_id"):
                print(f"Delta: {res['delta_id']}")
            print(f"New findings: {len(res.get('new_findings', []))}")
            print(f"Removed findings: {len(res.get('removed_findings', []))}")
            if result == "fixed":
                return 0
            if result == "regressed":
                return 3
            if result == "refused":
                # A comparison that could not be made is not "not fixed": it is its own
                # outcome, and it is not a pass.
                return int(res.get("exit_code") or 4)
            return 2

        parser.print_help()
        return 2
    except WorkspaceError as exc:
        print(str(exc), file=sys.stderr)
        return exc.exit_code
    except GitError as exc:
        print(str(exc), file=sys.stderr)
        return exc.exit_code
    except ApplyError as exc:
        print(str(exc), file=sys.stderr)
        return exc.exit_code
    except KeyError as exc:
        print(f"Not found: {exc}", file=sys.stderr)
        return 2


def _run_record(argv: list[str]) -> int:
    """Run a Python project under the line tracer and write a v2 trace.

    The run happens here, in this process: the recorder is for a project the user
    has decided to execute, and the report's read-only mode is untouched because
    recording is a separate command.
    """
    from blackbox.record import record

    parser = argparse.ArgumentParser(prog="blackbox record")
    parser.add_argument("--project", type=Path, required=True, help="The project root the trace is recorded against.")
    parser.add_argument("--out", type=Path, required=True, help="Where to write the trace.")
    parser.add_argument("--max-events", type=int, default=200000, help="Cap on recorded line events.")
    parser.add_argument("--entry-point", default="", help="What the run starts from, recorded in the trace.")
    parser.add_argument("script", type=Path, help="The Python script to run.")
    parser.add_argument("script_args", nargs="*", help="Arguments passed to the script.")
    args = parser.parse_args(argv)

    summary = record(
        args.project,
        args.script,
        args.out,
        argv=args.script_args,
        max_events=args.max_events,
        entry_point=args.entry_point,
    )
    print(f"Trace: {summary['path']}")
    print(
        f"Recorded {summary['events']} line event(s) across "
        f"{summary['files_watched']} file(s); coverage complete: {summary['complete']}"
    )
    print(f"Project sha256: {summary['project_sha256']}")
    return 0


def _run_compare(argv: list[str]) -> int:
    """Diff two reports of the same project, and fail on an unexplained movement."""
    from blackbox.compare import compare_files

    parser = argparse.ArgumentParser(prog="blackbox compare")
    parser.add_argument("before", type=Path, help="The report before the change.")
    parser.add_argument("after", type=Path, help="The report after the change.")
    parser.add_argument("--out", type=Path, default=None, help="Where to write the JSON diff.")
    args = parser.parse_args(argv)

    result = compare_files(args.before, args.after)
    findings = result["findings"]
    print(
        f"Findings: {findings['before']} -> {findings['after']} "
        f"({len(findings['added'])} added, {len(findings['removed'])} removed, "
        f"{len(findings['changed'])} changed)"
    )
    for row in findings["changed"]:
        marker = "explained" if row["evidence_changed"] else "UNEXPLAINED"
        print(f"  [{marker}] {row['file']}:{row['line']} {row['summary']} - {row['reason']}")
    for row in result["risks"]["changed"]:
        marker = "explained" if row["evidence_changed"] else "UNEXPLAINED"
        print(f"  [{marker}] risk {row['key']} {row['summary']} - {row['reason']}")
    gate = result["gate"]
    print(
        f"Gate: {'passed' if gate['passed'] else 'FAILED'} "
        f"({gate['explained']} explained, {gate['unexplained']} unexplained)"
    )
    if args.out:
        args.out.write_text(
            json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print(f"Comparison: {args.out}")
    return 0 if gate["passed"] else 1


def _run_calibrate(argv: list[str]) -> int:
    """Score the estimates against what a trace observed, and say what that is worth.

    One project with one trace, or a manifest of pairs. Nothing is adjusted and
    nothing is smoothed: the number that comes out is the number the model
    earned on the evidence supplied.
    """
    from blackbox.calibration import calibrate, calibrate_corpus, load_manifest
    from blackbox.ownerfacts import OwnerFacts

    parser = argparse.ArgumentParser(prog="blackbox calibrate")
    parser.add_argument("project", type=Path, nargs="?", help="Project to analyse.")
    parser.add_argument("--trace", type=Path, help="A blackbox-trace v1 file recorded from a run.")
    parser.add_argument("--manifest", type=Path, help="A corpus manifest of project/trace pairs.")
    parser.add_argument("--out", type=Path, default=None, help="Where to write the JSON document.")
    parser.add_argument("--facts", type=Path, default=None, help="Owner-facts store to read.")

    args = parser.parse_args(argv)
    facts = OwnerFacts(args.facts) if args.facts else None

    if args.manifest:
        manifest = load_manifest(args.manifest)
        document = calibrate_corpus(manifest["pairs"], corpus_kind=manifest["kind"])
    elif args.project and args.trace:
        document = {
            "schema": "blackbox.calibration.v1",
            "corpus_kind": "single pair",
            "pairs": 1,
            "results": [calibrate(args.project, args.trace, facts=facts)],
        }
        result = document["results"][0]
        document.update(
            {
                "findings": result["findings"],
                "scored": result["scored"],
                "observed": result["observed"],
                "base_rate": result["base_rate"],
                "brier": result["brier"],
                "brier_at_base_rate": result["brier_at_base_rate"],
                "skill": result["skill"],
                "bands": result["bands"],
            }
        )
    else:
        print(
            "Give a project and --trace, or a --manifest of pairs.",
            file=sys.stderr,
        )
        return 2

    print(f"Calibration corpus: {document['corpus_kind']} ({document['pairs']} pair(s))")
    print(
        f"Scored findings: {document['scored']} of {document['findings']}, "
        f"{document['observed']} observed"
    )
    print(
        f"Brier: {document['brier']} against {document['brier_at_base_rate']} at the "
        f"base rate (skill {document['skill']})"
    )
    for state, count in (document.get("not_scored_by_state") or {}).items():
        print(
            f"  not scored, {state}: {count} finding(s). Absence of an event is not "
            "evidence that the code did not run."
        )
    for band in document["bands"]:
        if band["findings"]:
            print(
                f"  {band['band']}: {band['findings']} finding(s), "
                f"predicted {band['mean_predicted']}, observed {band['observed_rate']}"
            )
    if document["corpus_kind"] == "synthetic":
        print(
            "These traces were written to exercise the harness, not recorded from a "
            "real run: the numbers measure the harness, not the model's calibration."
        )
    if args.out:
        args.out.write_text(
            json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print(f"Calibration: {args.out}")
    return 0


def _run_facts(argv: list[str]) -> int:
    """Record, list, forget and copy the facts only the owner can answer.

    An answer is stored with the project it belongs to, where it came from and
    when. Copying one to another project is a separate act that has to be asked
    for, because an answer given for one system is not an answer for another.
    """
    from blackbox.ownerfacts import FACT_CATALOGUE, OwnerFacts, OwnerFactError

    parser = argparse.ArgumentParser(prog="blackbox facts")
    parser.add_argument(
        "--store",
        type=Path,
        default=None,
        help="Owner-facts store (default: $BLACKBOX_HOME/owner_facts.json or ~/.blackbox/owner_facts.json).",
    )
    sub = parser.add_subparsers(dest="facts_command", required=True)

    record = sub.add_parser("record", help="Record one answer for one project.")
    record.add_argument("--project", type=Path, required=True)
    record.add_argument("--fact", required=True, choices=sorted(FACT_CATALOGUE))
    record.add_argument("--subject", default="", help="The screen or table the answer is about, if any.")
    record.add_argument("--value", required=True)
    record.add_argument("--source", required=True, help="Where the answer came from and who gave it.")

    listing = sub.add_parser("list", help="List the answers recorded for a project.")
    listing.add_argument("--project", type=Path, required=True)

    forget = sub.add_parser("forget", help="Remove one answer.")
    forget.add_argument("--project", type=Path, required=True)
    forget.add_argument("--fact", required=True, choices=sorted(FACT_CATALOGUE))
    forget.add_argument("--subject", default="")

    copy = sub.add_parser("copy", help="Carry an answer to another project, with explicit approval.")
    copy.add_argument("--from", dest="source_project", type=Path, required=True)
    copy.add_argument("--to", dest="target_project", type=Path, required=True)
    copy.add_argument("--fact", required=True, choices=sorted(FACT_CATALOGUE))
    copy.add_argument("--subject", default="")
    copy.add_argument("--confirm", action="store_true", help="Required: state that the answer applies to the other project.")

    args = parser.parse_args(argv)
    store = OwnerFacts(args.store)

    try:
        if args.facts_command == "record":
            answer = store.record(
                args.project, args.fact, args.value, args.source, args.subject
            )
            print(f"Recorded {answer.fact} for {answer.project_path}: {answer.value}")
            return 0
        if args.facts_command == "list":
            entries = store.entries(args.project)
            if not entries:
                print(f"No answers recorded for {args.project.resolve()}")
                return 0
            for answer in entries:
                subject = f" [{answer.subject}]" if answer.subject else ""
                print(
                    f"{answer.fact}{subject} = {answer.value} "
                    f"(source: {answer.source}; {answer.recorded_at})"
                )
            return 0
        if args.facts_command == "forget":
            removed = store.forget(args.project, args.fact, args.subject)
            print("Removed" if removed else "Nothing recorded for that fact")
            return 0 if removed else 1
        if args.facts_command == "copy":
            answer = store.copy(
                args.source_project,
                args.target_project,
                args.fact,
                args.subject,
                confirm=args.confirm,
            )
            print(f"Copied {answer.fact} to {answer.project_path}")
            return 0
    except OwnerFactError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 2


def _run_export(argv: list[str]) -> int:
    """Phase 0: the versioned export, the SBOM and the read-only MCP surface.

    Each reads a report the engine already wrote. None of them analyses
    anything, and none of them can change a result.
    """
    import json as _json

    parser = argparse.ArgumentParser(prog="blackbox export")
    sub = parser.add_subparsers(dest="export_command", required=True)

    versioned = sub.add_parser("json", help="Write the versioned export of a report.")
    versioned.add_argument("--report", type=Path, required=True, help="Path to report.json.")
    versioned.add_argument("--out", type=Path, required=True, help="Where to write the export.")
    versioned.add_argument("--input-label", default="", help="What was analysed, recorded in the export.")
    versioned.add_argument("--mode", default="compact", choices=["compact", "self-contained"], help="compact references the report's occurrence table; self-contained embeds it.")

    sbom = sub.add_parser("sbom", help="Write a CycloneDX SBOM from the dependency inventory.")
    sbom.add_argument("--report", type=Path, required=True, help="Path to report.json.")
    sbom.add_argument("--out", type=Path, required=True, help="Where to write the SBOM.")
    sbom.add_argument("--created-at", default="", help="Snapshot timestamp recorded in the SBOM.")

    advisories = sub.add_parser("advisories", help="Map a package inventory to an offline advisory snapshot.")
    advisories.add_argument("--manifest", type=Path, action="append", default=[], help="A manifest to read packages from (package.json, requirements.txt). Repeatable.")
    advisories.add_argument("--inventory", type=Path, default=None, help="A JSON inventory: {packages: [{name, version, ecosystem}]}.")
    advisories.add_argument("--db", type=Path, required=True, help="The advisory snapshot to match against.")
    advisories.add_argument("--out", type=Path, required=True, help="Where to write the mapping.")

    mcp = sub.add_parser("mcp", help="Serve an export read-only over MCP on stdio.")
    mcp.add_argument("--export", type=Path, required=True, help="Path to the versioned export.")

    args = parser.parse_args(argv)

    if args.export_command == "json":
        from blackbox.export import write_export

        report = _json.loads(args.report.read_text(encoding="utf-8"))
        path = write_export(report, args.out, input_label=args.input_label, mode=args.mode)
        print(f"Export: {path}")
        return 0

    if args.export_command == "sbom":
        from blackbox.sbom import write_sbom

        report = _json.loads(args.report.read_text(encoding="utf-8"))
        path = write_sbom(report, args.out, created_at=args.created_at)
        print(f"SBOM: {path}")
        return 0

    if args.export_command == "advisories":
        from blackbox.advisories import load_advisories, map_inventory, read_manifest

        inventory: list[dict] = []
        for manifest in args.manifest:
            inventory.extend(read_manifest(manifest))
        if args.inventory:
            payload = _json.loads(args.inventory.read_text(encoding="utf-8"))
            inventory.extend(payload.get("packages") or [])
        snapshot = load_advisories(args.db)
        mapping = map_inventory(inventory, snapshot)
        with args.out.open("w", encoding="utf-8") as stream:
            _json.dump(mapping, stream, indent=2, ensure_ascii=False)
        print(
            f"Advisories: {mapping['summary']['matched']} matched, "
            f"{mapping['summary']['unresolved']} unresolved, "
            f"{mapping['summary']['no_advisory']} with no advisory -> {args.out}"
        )
        return 0

    from blackbox.mcp import serve

    serve(args.export)
    return 0


def _run_android(argv: list[str]) -> int:
    """What a decompiled Android tree shows: intent reads and stores/sinks, side by side."""

    import json as _json

    from blackbox.android_sources import AndroidSourcesError, scan_archive, scan_tree

    parser = argparse.ArgumentParser(
        prog="blackbox android",
        description=(
            "Read decompiled Java source and report, per class and per line, the calls that "
            "take a value out of an Intent and the calls that store or send a value. The join "
            "between the two lists is a dataflow question this layer does not answer."
        ),
    )
    parser.add_argument("path", type=Path, help="A directory of .java files, or a .zip of them.")
    parser.add_argument("--json", action="store_true", help="Print the whole report as JSON.")
    parser.add_argument("--class", dest="klass", help="Only classes whose name contains this.")
    parser.add_argument("--limit", type=int, default=None, help="Read at most this many files.")
    args = parser.parse_args(argv)

    target = args.path.resolve()
    try:
        report = scan_archive(target) if target.suffix.lower() == ".zip" else scan_tree(target, limit=args.limit)
    except AndroidSourcesError as exc:
        print(f"Input error: {exc}", file=sys.stderr)
        return 2
    if args.klass:
        report.classes = {k: v for k, v in report.classes.items() if args.klass.lower() in k.lower()}
    if args.json:
        print(_json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
        return 0
    summary = report.summary()
    print(f"{report.tree}")
    print(f"{summary['files_read']} files read, {summary['files_not_read']} not read")
    print(
        f"{summary['classes']} classes, {summary['intent_reads']} intent reads, {summary['uri_reads']} uri reads, "
        f"{summary['stores']} stores, {summary['sinks']} sinks"
    )
    for report_class in report.classes.values():
        if not (report_class.intent_reads or report_class.uri_reads or report_class.stores or report_class.sinks):
            continue
        print(f"\n  {report_class.klass}  ({report_class.file})")
        for row in report_class.intent_reads:
            key = f" key={row.key!r}" if row.key else ""
            print(f"    read   {row.api}{key}  line {row.line}")
        for row in report_class.uri_reads:
            key = f" key={row.key!r}" if row.key else ""
            print(f"    uri    {row.api}{key}  line {row.line}")
        for row in report_class.stores:
            key = f" key={row.key!r}" if row.key else ""
            print(f"    store  {row.api}{key}  {row.kind}  line {row.line}")
        for row in report_class.sinks:
            print(f"    sink   {row.api}  {row.kind}  line {row.line}")
    print("\nThe join between a read and a store or sink is a dataflow question this layer does not answer.")
    return 0


def _run_manifest(argv: list[str]) -> int:
    """The exported surface of an Android build, read from its manifest."""

    import json as _json

    from blackbox.android_manifest import ManifestError, read_apk, read_manifest

    parser = argparse.ArgumentParser(
        prog="blackbox manifest",
        description=(
            "Read an Android manifest, or an APK, into the component model: every "
            "component, whether it is exported and why, its permission, and the "
            "intent filters with the URIs that reach it."
        ),
    )
    parser.add_argument("path", type=Path, help="An .apk, an AndroidManifest.xml, or a decompiled tree.")
    parser.add_argument("--json", action="store_true", help="Print the whole model as JSON.")
    parser.add_argument(
        "--exported-only",
        action="store_true",
        help="Print only the components reachable from outside the app.",
    )
    args = parser.parse_args(argv)

    target = args.path.resolve()
    try:
        if target.is_dir():
            candidate = target / "AndroidManifest.xml"
            if not candidate.is_file():
                print(f"Input error: {target} holds no AndroidManifest.xml.", file=sys.stderr)
                return 2
            manifest = read_manifest(candidate.read_bytes(), source=str(candidate))
        elif target.suffix.lower() == ".apk":
            manifest = read_apk(target)
        elif target.is_file():
            manifest = read_manifest(target.read_bytes(), source=str(target))
        else:
            print(f"Input error: {target} does not exist.", file=sys.stderr)
            return 2
    except ManifestError as exc:
        print(f"Input error: {exc}", file=sys.stderr)
        return 2

    components = manifest.exported() if args.exported_only else manifest.components
    if args.json:
        model = manifest.to_dict()
        if args.exported_only:
            model["components"] = [c.to_dict() for c in components]
        print(_json.dumps(model, indent=2, ensure_ascii=False))
        return 0

    print(f"{manifest.package}  versionCode={manifest.version_code}  versionName={manifest.version_name}")
    print(f"minSdk={manifest.min_sdk}  targetSdk={manifest.target_sdk}  read from {manifest.source}")
    print(
        f"{len(manifest.components)} components, {len(manifest.exported())} exported "
        f"(activity {len(manifest.by_kind('activity'))}, service {len(manifest.by_kind('service'))}, "
        f"receiver {len(manifest.by_kind('receiver'))}, provider {len(manifest.by_kind('provider'))})"
    )
    for component in components:
        state = "EXPORTED" if component.exported else "not exported"
        print("")
        print(f"  {component.kind}  {component.name}")
        print(f"    {state}  ({component.exported_source})")
        if component.permission:
            print(f"    permission: {component.permission}")
        if component.read_permission or component.write_permission:
            print(
                f"    read: {component.read_permission or '-'}  write: {component.write_permission or '-'}"
            )
        if component.authorities:
            print(f"    authorities: {', '.join(component.authorities)}")
        if component.grant_uri_permissions:
            print("    grantUriPermissions: true")
        for index, intent_filter in enumerate(component.intent_filters, start=1):
            print(f"    filter {index}: actions={intent_filter.actions} categories={intent_filter.categories}")
            if intent_filter.auto_verify:
                print("      autoVerify: true")
            for pattern in intent_filter.uri_patterns():
                uri = f"{pattern.get('scheme', '')}://{pattern.get('host', '')}"
                if pattern.get("port"):
                    uri += f":{pattern['port']}"
                for key in ("path", "pathPrefix", "pathPattern"):
                    if key in pattern:
                        uri += f"  {key}={pattern[key]}"
                print(f"      {uri}")
            if intent_filter.mime_types:
                print(f"      mimeTypes={intent_filter.mime_types}")
    return 0


def _run_keys(argv: list[str]) -> int:
    """Which data files a tree holds, which keys they define, and what reads them."""

    import json as _json

    from blackbox.datafiles import analyse_data_files
    from blackbox.detector import detect_file
    from blackbox.paths import collect_source_files
    from blackbox.reader import read_text

    parser = argparse.ArgumentParser(
        prog="blackbox keys",
        description="Report the data files of a tree, their keys, and the code that reads them.",
    )
    parser.add_argument("path", type=Path, help="Path to the project to read.")
    parser.add_argument("--file", dest="data_file", help="Only this data file.")
    parser.add_argument("--json", action="store_true", help="Print the section as JSON.")
    args = parser.parse_args(argv)

    root = args.path.resolve()
    if not root.is_dir():
        print(f"Input error: {root} is not a directory.", file=sys.stderr)
        return 2

    paths, _skipped = collect_source_files(root)
    texts: dict[str, str] = {}
    languages: dict[str, str] = {}
    for path in paths:
        detection = detect_file(path)
        language = str(detection["language"])
        suffix = path.suffix.lower()
        if language != "Python" and suffix not in (".json", ".yaml", ".yml", ".toml"):
            continue
        relative = path.relative_to(root).as_posix()
        text, error = read_text(path)
        if error:
            continue
        texts[relative] = text
        languages[relative] = language

    section = analyse_data_files(texts, languages, None)
    if args.data_file:
        wanted = args.data_file
        section["files"] = [row for row in section["files"] if row["path"] == wanted]
        section["readers"] = [row for row in section["readers"] if row["data_file"] == wanted]
        section["unread"] = [row for row in section["unread"] if row["data_file"] == wanted]

    if args.json:
        print(_json.dumps(section, indent=2, default=str))
        return 0

    stats = section["stats"]
    print(f"Data files: {stats['data_files']}")
    print(f"Keys defined: {stats['keys']}")
    print(f"Keys read: {stats['keys_read']}")
    print(f"Reader functions: {stats['reader_functions']}")
    print(f"Key reads attached to a file: {stats['key_reads']}")
    print(f"Key reads whose document could not be traced: {stats['key_reads_unattached']}")
    causes = stats.get("key_reads_unattached_by_cause") or {}
    if causes:
        print("Untraced key reads by cause:")
        for cause, count in causes.items():
            print(f"  {count} {cause}")
    print(
        "Key reads whose missing-or-wrong consequence is stated: "
        f"{stats.get('dependence_known', 0)}; left unknown: "
        f"{stats.get('dependence_unknown', 0)}"
    )
    print("")
    for row in section["readers"]:
        entries = ", ".join(item["entry_point"] for item in row["entry_points"]) or "none resolved"
        opens = ", ".join(f"line {item['line']} ({item['loader']})" for item in row["opens"]) or "keys only"
        print(row["data_file"])
        print(f"  read by {row['function']} at {row['file']} [{opens}]")
        for key in row["keys"]:
            print(f"    key {key['key']!r} at line {key['line']} (from {key['binding']})")
            dependence = key.get("dependence") or {}
            if dependence:
                absent = dependence.get("absent_value", "unknown")
                consumer = dependence.get("consumer", "unknown")
                line = dependence.get("line") or ""
                where = f" at line {line}" if line else ""
                then = dependence.get("then") or ""
                tail = f", then {then}" if then else ""
                print(
                    f"      missing or wrong: absent gives {absent}; "
                    f"{consumer}{where}{tail}; {dependence.get('on_absent', 'unknown')}"
                )
        print(f"  entry points: {entries}")
    if not section["readers"]:
        print("No code in this tree reads a data file's keys.")
    return 0


def _run_consume(argv: list[str]) -> int:
    """Whether a recorded value is ever read, and by whom."""

    import json as _json

    from blackbox.consumption import analyse_consumption
    from blackbox.detector import detect_file
    from blackbox.paths import collect_source_files
    from blackbox.reader import read_text

    parser = argparse.ArgumentParser(
        prog="blackbox consume",
        description="Report where a mapping key is written and every read that traces to a writer.",
    )
    parser.add_argument("path", type=Path, help="Path to the project to read.")
    parser.add_argument("--key", required=True, help="The mapping key to follow.")
    parser.add_argument(
        "--producer",
        action="append",
        default=[],
        help="Only functions whose result carries the key. Repeatable.",
    )
    parser.add_argument("--json", action="store_true", help="Print the section as JSON.")
    args = parser.parse_args(argv)

    root = args.path.resolve()
    if not root.is_dir():
        print(f"Input error: {root} is not a directory.", file=sys.stderr)
        return 2

    paths, _skipped = collect_source_files(root)
    texts: dict[str, str] = {}
    languages: dict[str, str] = {}
    for path in paths:
        if str(detect_file(path)["language"]) != "Python":
            continue
        text, error = read_text(path)
        if error:
            continue
        texts[path.relative_to(root).as_posix()] = text
        languages[path.relative_to(root).as_posix()] = "Python"

    section = analyse_consumption(texts, languages, args.key, tuple(args.producer))
    if args.json:
        print(_json.dumps(section, indent=2, default=str))
        return 0
    stats = section["stats"]
    print(f"Key: {section['key']}")
    print(f"Verdict: {section['verdict']}")
    print(f"Writers: {stats['producers']} in {stats['producer_functions']} functions")
    print(f"Readers traced to a writer: {stats['traced_readers']}")
    print(f"  outside tests: {stats['readers_outside_tests']}")
    print(f"  in tests: {stats['readers_in_tests']}")
    print("")
    for row in section["producers"]:
        print(f"WRITES  {row['file']}:{row['line']} {row['function']}")
    for row in section["readers"]:
        print(f"READS   {row['file']}:{row['line']} {row['function']} ({row['reads']})")
    if section["readers_in_tests"]:
        print("Reads in tests (not the run path):")
        for row in section["readers_in_tests"]:
            print(f"  {row['file']}:{row['line']}")
    return 0


def _run_refusals(argv: list[str]) -> int:
    """Which refusals a run records, and whether each names the party that refused."""

    import json as _json

    from blackbox.detector import detect_file
    from blackbox.paths import collect_source_files
    from blackbox.reader import read_text
    from blackbox.refusals import analyse_refusals

    parser = argparse.ArgumentParser(
        prog="blackbox refusals",
        description="Report the refusal sentences of a tree and the party each names.",
    )
    parser.add_argument("path", type=Path, help="Path to the project to read.")
    parser.add_argument(
        "--guard-module",
        action="append",
        default=[],
        help="A module that stands for the application's own guard. Repeatable.",
    )
    parser.add_argument(
        "--scope-module",
        action="append",
        default=[],
        help="A module that stands for the program's scope check. Repeatable.",
    )
    parser.add_argument("--json", action="store_true", help="Print the section as JSON.")
    args = parser.parse_args(argv)

    root = args.path.resolve()
    if not root.is_dir():
        print(f"Input error: {root} is not a directory.", file=sys.stderr)
        return 2

    paths, _skipped = collect_source_files(root)
    texts: dict[str, str] = {}
    languages: dict[str, str] = {}
    for path in paths:
        if str(detect_file(path)["language"]) != "Python":
            continue
        text, error = read_text(path)
        if error:
            continue
        texts[path.relative_to(root).as_posix()] = text
        languages[path.relative_to(root).as_posix()] = "Python"

    section = analyse_refusals(
        texts,
        languages,
        guard_modules=tuple(args.guard_module),
        scope_modules=tuple(args.scope_module),
    )
    if args.json:
        print(_json.dumps(section, indent=2, default=str))
        return 0
    stats = section["stats"]
    print(f"Refusal sentences: {stats['sentences']} ({stats['distinct_sentences']} distinct)")
    print(f"  counted as refusals: {stats.get('counted_refusals', stats['sentences'])}")
    print(f"  not counted: {stats.get('not_counted', 0)} (a tool script's own string, a test "
          "fixture, or an argument validation)")
    print(f"Name a party: {stats['naming_a_party']}")
    print(f"Name no party: {stats['not_naming_a_party']}")
    if 'counted_naming_a_party' in stats:
        print(f"  of the refusals: {stats['counted_naming_a_party']} name a party, "
              f"{stats['counted_not_naming_a_party']} name none")
    print(f"Attributed by their module: {stats['attributed_by_module']}")
    print(f"Emitted by more than one module: {stats['sentences_emitted_by_more_than_one_module']}")
    print(f"Party supplied by the raiser: {stats.get('party_supplied_by_the_raiser', 0)}")
    print("")
    for row in section["rows"]:
        if row["party"] == "not stated by the module":
            continue
        print(f"{row['party']:26} {row['file']}:{row['line']}")
        print(f"  {row['sentence']}")
        print(f"  names a party: {row['names_a_party']} {row['party_words']}")
    shared = section["shared_sentences"]
    if shared:
        print("")
        print("The same sentence from more than one module:")
        for sentence, modules in shared.items():
            print(f"  {sentence[:80]!r} <- {', '.join(modules)}")
    return 0


def _run_routes(argv: list[str]) -> int:
    """Which routes start a tool with the scope they authorised."""

    import json as _json

    from blackbox.callgraph import build_call_graph
    from blackbox.detector import detect_file
    from blackbox.guardcoverage import analyse_guard_coverage
    from blackbox.paths import collect_source_files
    from blackbox.reader import read_text
    from blackbox.routes import analyse_route_scope

    parser = argparse.ArgumentParser(
        prog="blackbox routes",
        description="Report which routes start a tool with the scope they authorised.",
    )
    parser.add_argument("path", type=Path, help="Path to the project to read.")
    parser.add_argument("--install", help="The guard install function, as a dotted name.")
    parser.add_argument("--scope", default="scope_hosts", help="The scope argument's name.")
    parser.add_argument("--json", action="store_true", help="Print the section as JSON.")
    args = parser.parse_args(argv)

    root = args.path.resolve()
    if not root.is_dir():
        print(f"Input error: {root} is not a directory.", file=sys.stderr)
        return 2

    paths, _skipped = collect_source_files(root)
    texts: dict[str, str] = {}
    languages: dict[str, str] = {}
    for path in paths:
        if str(detect_file(path)["language"]) != "Python":
            continue
        text, error = read_text(path)
        if error:
            continue
        texts[path.relative_to(root).as_posix()] = text
        languages[path.relative_to(root).as_posix()] = "Python"

    graph = build_call_graph(texts, languages)
    guard = analyse_guard_coverage(texts, languages, graph, args.install)
    spawns = [
        item
        for row in guard.get("installs") or []
        for item in row.get("process_boundaries") or []
    ]
    section = analyse_route_scope(texts, languages, graph, spawns, args.scope)
    if args.json:
        print(_json.dumps(section, indent=2, default=str))
        return 0
    stats = section["stats"]
    print(f"Call sites that start a tool: {stats['start_sites']}")
    print(f"Pass the scope: {stats['covered']}")
    print(f"Start without it: {stats['unscoped']}")
    print(f"Unknown: {stats['unknown']}")
    print(f"Routes that reach a start: {stats['routes_reaching_a_start']}")
    print("")
    for row in section["start_sites"]:
        routes = ", ".join(path[0] for path in row["routes"]) or "no route resolved"
        print(f"{row['verdict'].upper():10} {row['site']} {row['caller']}")
        print(f"  {row['reason']}")
        print(f"  routes: {routes}")
    return 0


def _run_guard(argv: list[str]) -> int:
    """Which code paths a guard covers, and which are outside its reach."""

    import json as _json

    from blackbox.callgraph import build_call_graph
    from blackbox.detector import detect_file
    from blackbox.guardcoverage import analyse_guard_coverage
    from blackbox.paths import collect_source_files
    from blackbox.reader import read_text

    parser = argparse.ArgumentParser(
        prog="blackbox guard",
        description="Report which code paths a guard is installed on, and which are not.",
    )
    parser.add_argument("path", type=Path, help="Path to the project to read.")
    parser.add_argument("--install", help="The install function, as a dotted name.")
    parser.add_argument("--json", action="store_true", help="Print the section as JSON.")
    args = parser.parse_args(argv)

    root = args.path.resolve()
    if not root.is_dir():
        print(f"Input error: {root} is not a directory.", file=sys.stderr)
        return 2

    paths, _skipped = collect_source_files(root)
    texts: dict[str, str] = {}
    languages: dict[str, str] = {}
    for path in paths:
        if str(detect_file(path)["language"]) != "Python":
            continue
        text, error = read_text(path)
        if error:
            continue
        relative = path.relative_to(root).as_posix()
        texts[relative] = text
        languages[relative] = "Python"

    graph = build_call_graph(texts)
    section = analyse_guard_coverage(texts, languages, graph, install=args.install)

    if args.json:
        print(_json.dumps(section, indent=2, default=str))
        return 0

    stats = section["stats"]
    print(f"Install functions: {stats['install_functions']}")
    print(f"Direct callers: {stats['direct_callers']}")
    print(f"Bootstraps found: {stats['bootstraps']}")
    print(f"Process boundaries: {stats['process_boundaries']}")
    print(f"Covered: {stats['covered']}  Not covered: {stats['not_covered']}  Unknown: {stats['unknown']}")
    print("")
    for row in section["rows"]:
        print(f"{row['verdict'].upper():12} {row['path']:14} {row['site']}")
        print(f"    {row['reason']}")
        for path in row["entry_points"][:2]:
            print(f"    reached from {' -> '.join(path)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)

    try:
        if argv and argv[0] == "answer":
            return _run_answer(argv[1:])
        if argv and argv[0] == "engagement":
            return _run_engagement(argv[1:])
        if argv and argv[0] == "scan":
            return _run_scan(argv[1:])
        if argv and argv[0] == "scans":
            return _run_scans(argv[1:])
        if argv and argv[0] == "ledger":
            return _run_ledger(argv[1:])
        if argv and argv[0] == "repo":
            return _run_repo(argv[1:])
        if argv and argv[0] == "export":
            return _run_export(argv[1:])

        # Legacy mode (including --help / -h)
        if not argv or argv[0] in {"-h", "--help"}:
            # Show combined help.
            print(f"BLACKBOX v{__version__}")
            print("")
            print("Legacy mode:")
            print("  blackbox <path> --out <dir> (--engagement <name> | --unlabeled) [--trace <file>]")
            print("  blackbox engagement create <name> [--db <file>]")
            print("")
            print("Scan mode:")
            print("  blackbox answer <report.json> [--out answer.json]")
            print("  blackbox scan <path> --project <name> [--resume] [--db <file>] [--checkpoint-every N]")
            print("  blackbox scans list --project <name> [--db <file>]")
            print("  blackbox scans show <scan_id> [--db <file>]")
            print("")
            print("Ledger mode:")
            print("  blackbox ledger list --project <name> [--status A,B] [--min-priority N] [--format table|json] [--db <file>]")
            print("  blackbox ledger show <id> [--db <file>]")
            print("  blackbox ledger set <id> --status <STATUS> [--owner <name>] [--note \"...\"] [--actor <name>] [--db <file>]")
            print("  blackbox ledger drift --project <name> --since-scan <id> [--until-scan <id>] [--db <file>]")
            print("  blackbox ledger export --project <name> --format csv|json|sarif --out <file> [--db <file>]")
            print("")
            print("Record a run:")
            print("  blackbox record --project <path> --out <trace> <script.py> [args...]")
            print("")
            print("Compare:")
            print("  blackbox compare <before.json> <after.json> [--out <file>]")
            print("")
            print("Calibration:")
            print("  blackbox calibrate <path> --trace <file> [--out <file>]")
            print("  blackbox calibrate --manifest <file> [--out <file>]")
            print("")
            print("Guard coverage:")
            print("  blackbox guard <path> [--install <dotted name>] [--json]")
            print("")
            print("Decompiled Android source:")
            print("  blackbox android <dir|zip> [--class <substr>] [--limit N] [--json]")
            print("")
            print("Android build surface:")
            print("  blackbox manifest <apk|AndroidManifest.xml|tree> [--exported-only] [--json]")
            print("")
            print("Data files and their keys:")
            print("  blackbox keys <path> [--file <data file>] [--json]")
            print("")
            print("Owner facts:")
            print("  blackbox facts record --project <path> --fact <name> [--subject <screen|table>] --value <v> --source <where>")
            print("  blackbox facts list --project <path>")
            print("  blackbox facts copy --from <path> --to <path> --fact <name> [--subject <s>] --confirm")
            print("")
            print("Repo mode:")
            print("  blackbox repo add <name> <source> [--allow-local] [--db <file>]")
            print("  blackbox repo list [--db <file>]")
            print("  blackbox repo show <name> [--db <file>]")
            print("  blackbox repo scan <name> [--resume] [--db <file>]")
            print("  blackbox repo sync <name> [--db <file>]")
            print("  blackbox repo remove <name> [--purge] [--yes] [--db <file>]")
            print("  blackbox repo apply <name> --proposal <id> [--item <id>] [--yes] [--verify-timeout N] [--db <file>]")
            print("  blackbox repo rollback <name> --rollback <id> [--yes] [--db <file>]")
            return 0

        if argv and argv[0] == "guard":
            return _run_guard(argv[1:])
        if argv and argv[0] == "consume":
            return _run_consume(argv[1:])
        if argv and argv[0] == "refusals":
            return _run_refusals(argv[1:])
        if argv and argv[0] == "routes":
            return _run_routes(argv[1:])
        if argv and argv[0] == "keys":
            return _run_keys(argv[1:])
        if argv and argv[0] == "manifest":
            return _run_manifest(argv[1:])
        if argv and argv[0] == "android":
            return _run_android(argv[1:])
        if argv and argv[0] == "facts":
            return _run_facts(argv[1:])
        if argv and argv[0] == "calibrate":
            return _run_calibrate(argv[1:])
        if argv and argv[0] == "compare":
            return _run_compare(argv[1:])
        if argv and argv[0] == "record":
            return _run_record(argv[1:])

        args = _legacy_parser().parse_args(argv)
        return _run_legacy(
            args.project,
            args.out,
            getattr(args, "trace", None),
            getattr(args, "facts", None),
            bool(getattr(args, "business_rules", False)),
            {
                part.strip()
                for part in str(getattr(args, "allow_over_budget", "") or "").split(",")
                if part.strip()
            },
            getattr(args, "engagement", None),
            bool(getattr(args, "unlabeled", False)),
        )

    except (FileNotFoundError, NotADirectoryError, ValueError, RuntimeError) as exc:
        print(f"Input error: {exc}", file=sys.stderr)
        return 2
    except PermissionError as exc:
        print(f"Permission error: {exc}", file=sys.stderr)
        return 3
    except SystemExit as exc:
        # argparse uses SystemExit; propagate code.
        code = exc.code
        return int(code) if isinstance(code, int) else 2
    except Exception as exc:
        print(
            f"Analysis failed: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
