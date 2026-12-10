from __future__ import annotations

import argparse
import sys
from pathlib import Path

from blackbox.reports import write_csv, write_html, write_json
from blackbox.scanner import analyse_project
from blackbox.scan import scan_project
from blackbox import storage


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


def _run_legacy(project: Path, out: Path) -> int:
    output = out.resolve()
    output.mkdir(parents=True, exist_ok=True)

    print("BLACKBOX v0.3.0")
    print(f"Analysing: {project.resolve()}")
    print("Safety mode: read-only; imported source will not be executed.")

    report = analyse_project(project)

    write_json(report, output / "report.json")
    write_html(report, output / "report.html")
    write_json(report["dependency_graph"], output / "dependency_graph.json")
    (output / "dependency_graph.mmd").write_text(
        report["dependency_graph_mermaid"],
        encoding="utf-8",
    )
    write_json(report["evidence_index"], output / "evidence_index.json")

    write_csv(
        report["files"],
        output / "files.csv",
        [
            "path",
            "extension",
            "language",
            "category",
            "size_bytes",
            "legacy",
            "binary",
            "maturity",
            "sha256",
        ],
    )

    write_csv(
        report["dependencies"],
        output / "dependencies.csv",
        [
            "source",
            "target",
            "dependency_type",
            "language",
            "confidence",
            "evidence",
        ],
    )

    write_csv(
        report["risks"],
        output / "risks.csv",
        [
            "title",
            "severity",
            "likelihood",
            "confidence",
            "consequence",
            "recommendation",
            "affected_components",
            "evidence",
        ],
    )

    summary = report["summary"]

    print("")
    print("Analysis completed.")
    print(f"Files: {summary['total_files']}")
    print(f"Legacy files: {summary['legacy_files']}")
    print(f"Dependencies: {summary['dependencies']}")
    print(f"Rule candidates: {summary['business_rule_candidates']}")
    print(f"Risks: {summary['risks']}")
    print(f"Graph edges: {summary['graph_edges']}")
    print(f"Evidence items: {summary['evidence_items']}")
    print(f"HTML report: {output / 'report.html'}")
    print(f"JSON report: {output / 'report.json'}")
    print(f"Dependency graph: {output / 'dependency_graph.json'}")
    print(f"Mermaid graph: {output / 'dependency_graph.mmd'}")
    print(f"Evidence index: {output / 'evidence_index.json'}")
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
    print("BLACKBOX v0.3.0")
    print(f"Project: {result['project']}")
    print(f"Scan ID: {result['scan_id']}")
    print(f"Total files: {result['total_files']}")
    print(f"Analysed files: {result['analysed_files']}")
    print(f"Skipped files: {result['skipped_files']}")
    print(f"Removed files: {result['removed_files']}")
    print(f"Dependencies: {result['dependencies']}")
    print(f"Evidence items: {result['evidence_items']}")
    print(f"Status: {result['status']}")
    print(f"Database: {result['db']}")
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


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)

    try:
        if argv and argv[0] == "scan":
            return _run_scan(argv[1:])
        if argv and argv[0] == "scans":
            return _run_scans(argv[1:])

        # Legacy mode (including --help / -h)
        if not argv or argv[0] in {"-h", "--help"}:
            # Show combined help.
            print("BLACKBOX v0.3.0")
            print("")
            print("Legacy mode:")
            print("  blackbox <path> --out <dir>")
            print("")
            print("Scan mode:")
            print("  blackbox scan <path> --project <name> [--resume] [--db <file>] [--checkpoint-every N]")
            print("  blackbox scans list --project <name> [--db <file>]")
            print("  blackbox scans show <scan_id> [--db <file>]")
            return 0

        args = _legacy_parser().parse_args(argv)
        return _run_legacy(args.project, args.out)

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
