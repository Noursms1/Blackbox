"""Measure a call layer on a real tree, and say what it measured.

The corpus description is computed from the files that were read, not written by
hand: a report that names directories it did not select is worse than no report.
Per-file counts are emitted so the totals can be recomputed by summing rather
than read off the summary, and `call_sites` is populated as the count the file
actually carries, not left at zero.

    python scripts/measure_call_graph.py /path/to/ruby/tree --out measurement.json
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from blackbox.callgraph import build_call_graph  # noqa: E402
from blackbox.reader import read_text_budgeted  # noqa: E402


EXTENSIONS = {
    "ruby": ("*.rb",),
    "go": ("*.go",),
    "csharp": ("*.cs",),
    # PL/SQL is two extensions because a package is two files: a specification
    # and a body. They are one language and one denominator.
    "plsql": ("*.pkb", "*.pks"),
    # SQL*Plus scripts are a separate population on purpose: a `.sql` script is
    # input to SQL*Plus, not a PL/SQL unit, and it parses at a different rate.
    # Blending the two would hide that behind one share.
    "plsql-scripts": ("*.sql",),
}


def _read(root: Path, language: str) -> dict[str, str]:
    """The same text the product analyses, read the same way.

    The decode chain is `blackbox.reader`'s, not `utf-8` with replacement: a
    PL/SQL file written in cp1252 that fails to parse because the reader
    mangled its bytes is a reader defect, not a grammar gap, and measuring it as
    a grammar gap would be a false claim about the grammar.
    """

    texts: dict[str, str] = {}
    for pattern in EXTENSIONS[language]:
        for path in sorted(root.rglob(pattern)):
            texts[path.relative_to(root).as_posix()] = read_text_budgeted(path).text
    return texts


def _patterns(language: str) -> str:
    return " ".join(EXTENSIONS[language])


def measure(root: Path, language: str = "ruby") -> dict:
    texts = _read(root, language)
    if language in {"plsql", "plsql-scripts"}:
        graph = build_call_graph({}, plsql_texts=texts)
    elif language == "csharp":
        graph = build_call_graph({}, csharp_texts=texts)
    elif language == "go":
        from blackbox.callgraph_go import parse_go_mod

        modules = []
        for mod_path in sorted(root.rglob("go.mod")):
            if any(part in {"vendor", "node_modules", ".git"} for part in mod_path.parts):
                continue
            module = parse_go_mod(
                mod_path.read_text(encoding="utf-8", errors="replace"),
                mod_path.parent.relative_to(root).as_posix() or ".",
            )
            if module is not None:
                modules.append(module)
        graph = build_call_graph({}, {}, texts, modules)
    else:
        graph = build_call_graph({}, texts)

    per_file: dict[str, dict] = {}
    for path in texts:
        per_file[path] = {"definitions": 0, "call_sites": 0, "resolved": 0, "unresolved": {}}

    for node in graph["nodes"]:
        per_file[node["path"]]["definitions"] += 1
    for edge in graph["edges"]:
        row = per_file[edge["file"]]
        row["resolved"] += 1
        row["call_sites"] += 1
    for item in graph["unresolved"]["items"]:
        row = per_file[item["file"]]
        row["call_sites"] += 1
        row["unresolved"][item["reason"]] = row["unresolved"].get(item["reason"], 0) + 1

    by_directory: dict[str, dict] = defaultdict(
        lambda: {"files": 0, "definitions": 0, "call_sites": 0, "resolved": 0, "unresolved": 0}
    )
    for path, row in per_file.items():
        directory = by_directory[path.split("/")[0] if "/" in path else "."]
        directory["files"] += 1
        directory["definitions"] += row["definitions"]
        directory["call_sites"] += row["call_sites"]
        directory["resolved"] += row["resolved"]
        directory["unresolved"] += sum(row["unresolved"].values())

    directories = {}
    for name, row in sorted(by_directory.items(), key=lambda pair: -pair[1]["files"]):
        directories[name] = {
            **row,
            "resolved_percent": round(100.0 * row["resolved"] / row["call_sites"], 2)
            if row["call_sites"]
            else 0.0,
        }

    listed = ", ".join(f"{name} {row['files']}" for name, row in directories.items())

    return {
        "note": (
            f"Output of the {language} call layer over the {_patterns(language)} files under "
            f"{root.resolve()}. Directories actually read, with file counts: {listed}; "
            f"{len(texts)} files in total. nodes and edges are complete. unresolved.by_reason is the "
            "count per reason for the whole corpus; the individual unresolved rows are omitted for "
            "size and every one of them is inside per_file[path].unresolved[reason]. Summing per_file "
            "reproduces stats exactly, and call_sites is the per-file count of resolved plus "
            "unresolved calls."
        ),
        "corpus": {
            "root": str(root.resolve()),
            "files_total": len(texts),
            "directories": directories,
        },
        "stats": graph["stats"],
        "unresolved": {
            "count": graph["unresolved"]["count"],
            "by_reason": graph["unresolved"]["by_reason"],
        },
        "unparsed_files": graph["unparsed_files"],
        "reachability": graph["reachability"],
        "per_file": dict(sorted(per_file.items())),
        "nodes": graph["nodes"],
        "edges": graph["edges"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--lang", choices=sorted(EXTENSIONS), default="ruby")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)

    document = measure(args.root, args.lang)

    # The claim the note makes is checked before the file is written.
    per_file = document["per_file"]
    assert sum(row["definitions"] for row in per_file.values()) == document["stats"]["definitions"]
    assert sum(row["resolved"] for row in per_file.values()) == document["stats"]["resolved_edges"]
    assert sum(row["call_sites"] for row in per_file.values()) == document["stats"]["call_sites"]
    assert (
        sum(sum(row["unresolved"].values()) for row in per_file.values())
        == document["stats"]["unresolved_calls"]
    )

    args.out.write_text(json.dumps(document, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(document["corpus"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
