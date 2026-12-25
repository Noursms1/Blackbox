"""Measure how much of a tree a grammar parses, and say where it did not.

This is the harness the gate 4 discovery pass used, kept so its numbers can be
re-run rather than believed. It counts nodes whose type is `ERROR` or that are
missing, per file, and prints one JSON line.

    python scripts/measure_parse.py --grammar tree_sitter_c_sharp \
        --ext .cs --root /path/to/tree

A grammar with no package is built to a shared object first and named by its
symbol instead:

    gcc -O1 -fPIC -shared -I src src/parser.c src/scanner.c -o /tmp/cobol.so
    python scripts/measure_parse.py --shared /tmp/cobol.so \
        --symbol tree_sitter_COBOL --ext .cbl,.cpy --root /path/to/tree
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import sys
import time


def _language(args):
    from tree_sitter import Language

    if args.shared:
        library = ctypes.CDLL(args.shared)
        entry = getattr(library, args.symbol)
        entry.restype = ctypes.c_void_p
        return Language(entry())

    return Language(__import__(args.grammar).language())


def _files(root: str, extensions: list[str], limit: int) -> list[str]:
    found = []
    for directory, _, names in os.walk(root):
        if f"{os.sep}.git" in directory:
            continue
        for name in names:
            if not any(name.lower().endswith(ext) for ext in extensions):
                continue
            path = os.path.join(directory, name)
            try:
                if os.path.getsize(path) > 3_000_000:
                    continue
            except OSError:
                continue
            found.append(path)
    found.sort()
    return found[:limit]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grammar", default="", help="importable grammar module")
    parser.add_argument("--shared", default="", help="shared object for a grammar with no package")
    parser.add_argument("--symbol", default="", help="C symbol the shared object exports")
    parser.add_argument("--ext", required=True, help="comma-separated extensions, dot included")
    parser.add_argument("--root", required=True, help="tree to walk")
    parser.add_argument("--limit", type=int, default=3000, help="files to parse, sorted by path")
    args = parser.parse_args(argv)

    if bool(args.grammar) == bool(args.shared):
        parser.error("name exactly one of --grammar or --shared")
    if args.shared and not args.symbol:
        parser.error("--shared needs --symbol")

    from tree_sitter import Parser

    language = _language(args)
    extensions = [ext.strip() for ext in args.ext.split(",") if ext.strip()]
    paths = _files(args.root, extensions, args.limit)

    parsed = clean = with_errors = nodes = error_nodes = 0
    samples: list[list] = []
    started = time.time()
    for path in paths:
        try:
            source = open(path, "rb").read()
        except OSError:
            continue
        tree = Parser(language).parse(source)
        parsed += 1
        stack = [tree.root_node]
        file_nodes = file_errors = 0
        while stack:
            node = stack.pop()
            file_nodes += 1
            if node.type == "ERROR" or node.is_missing:
                file_errors += 1
            stack.extend(node.children)
        nodes += file_nodes
        error_nodes += file_errors
        if file_errors:
            with_errors += 1
            if len(samples) < 6:
                samples.append([path, file_errors])
        else:
            clean += 1

    print(
        json.dumps(
            {
                "grammar": args.grammar or args.symbol,
                "tree": args.root,
                "files": len(paths),
                "parsed": parsed,
                "clean": clean,
                "with_errors": with_errors,
                "nodes": nodes,
                "error_nodes": error_nodes,
                "pct_clean": round(100 * clean / max(1, parsed), 1),
                "seconds": round(time.time() - started, 1),
                "samples": samples,
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
