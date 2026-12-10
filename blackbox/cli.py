from __future__ import annotations

import argparse
import sys
from pathlib import Path

from blackbox.reports import write_csv, write_html, write_json
from blackbox.scanner import analyse_project

def create_parser() -> argparse.ArgumentParser:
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

def main(argv: list[str] | None = None) -> int:
    args = create_parser().parse_args(argv)

    try:
        output = args.out.resolve()
        output.mkdir(parents=True, exist_ok=True)

        print("BLACKBOX v0.2.0")
        print(f"Analysing: {args.project.resolve()}")
        print("Safety mode: read-only; imported source will not be executed.")

        report = analyse_project(args.project)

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

    except (FileNotFoundError, NotADirectoryError) as exc:
        print(f"Input error: {exc}", file=sys.stderr)
        return 2
    except PermissionError as exc:
        print(f"Permission error: {exc}", file=sys.stderr)
        return 3
    except Exception as exc:
        print(
            f"Analysis failed: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
