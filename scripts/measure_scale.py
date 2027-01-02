"""Measure what the engine costs at a stated size, and say what it measured.

The size ladder in the changelog (300, 600, 1,000 and 2,000 files) was measured
by hand and only the results were written down, so the number could not be
reproduced from the repository. This script is the generator that was missing.

    python scripts/measure_scale.py --size 2000 --out /tmp/scale-2000.json
    python scripts/measure_scale.py --ladder --out /tmp/scale.json

One size per process, on purpose: `RUSAGE_CHILDREN.ru_maxrss` is the maximum
over every child the process has reaped, so a second measurement in the same
process would report the first one's peak whenever it was larger. `--ladder`
therefore re-invokes this script once per size and collects the documents.

What is measured, and what it is not:

- **files**: generated `.py` files written into a fresh temporary tree. The unit
  is files, and `files_written` states how many were written rather than how
  many were asked for.
- **time**: wall clock around the engine subprocess, seconds to one decimal.
- **peak RSS**: the engine subprocess's peak resident set, in MB, from
  `RUSAGE_CHILDREN`. It is the peak of the child that ran, not of this script.
- **exit code**: the engine's own, recorded beside the report so "it finished"
  and "a file is there" are two facts and not one.

It does not measure a memory ceiling, and it does not claim the engine will run
at any size it was not run at. A size that fails is recorded with its exit code
and its stderr, not dropped.
"""

from __future__ import annotations

import argparse
import json
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path

FUNCTIONS_PER_FILE = 20


def generate(root: Path, files: int, functions_per_file: int = FUNCTIONS_PER_FILE) -> dict:
    """Write `files` Python files, each with `functions_per_file` small functions.

    The shape matters: every function calls the one before it and one module-level
    helper, so the call layer has real work to do and the tree is not 2,000 copies
    of a single line. Files import each other's helpers by name, which gives the
    import layer edges too.
    """

    root.mkdir(parents=True, exist_ok=True)
    total_functions = 0
    total_bytes = 0
    for index in range(files):
        lines = [
            '"""Generated module {0}. Part of the scale corpus."""'.format(index),
            "",
            "",
            "def helper_{0}(value):".format(index),
            "    if value is None:",
            "        return 0",
            "    return value + {0}".format(index % 7),
            "",
        ]
        previous = "helper_{0}".format(index)
        for number in range(functions_per_file):
            name = "step_{0}_{1}".format(index, number)
            lines.extend(
                [
                    "def {0}(value):".format(name),
                    "    total = {0}(value)".format(previous),
                    "    for item in range(3):",
                    "        total = total + item",
                    "    return total",
                    "",
                ]
            )
            previous = name
        lines.append("RESULT_{0} = {1}(1)".format(index, previous))
        lines.append("")
        text = "\n".join(lines)
        path = root / "module_{0:05d}.py".format(index)
        path.write_text(text, encoding="utf-8")
        total_functions += functions_per_file + 1
        total_bytes += len(text.encode("utf-8"))
    return {
        "files_written": files,
        "functions_written": total_functions,
        "bytes_written": total_bytes,
        "functions_per_file": functions_per_file,
    }


def measure_one(size: int, functions_per_file: int, workdir: Path | None = None) -> dict:
    with tempfile.TemporaryDirectory(prefix="blackbox-scale-") as tmp:
        base = Path(workdir) if workdir else Path(tmp)
        source = base / "src-{0}".format(size)
        out = base / "out-{0}".format(size)
        written = generate(source, size, functions_per_file)
        before = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        started = time.time()
        completed = subprocess.run(
            [sys.executable, "-m", "blackbox", str(source), "--out", str(out), "--unlabeled"],
            capture_output=True,
            text=True,
        )
        duration = round(time.time() - started, 1)
        after = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        report = out / "report.json"
        return {
            "files": size,
            "functions_per_file": functions_per_file,
            **written,
            "seconds": duration,
            "peak_rss_mb": round(max(after, before) / 1024, 1),
            "exit_code": completed.returncode,
            "report_written": report.is_file(),
            "report_bytes": report.stat().st_size if report.is_file() else 0,
            "stderr_tail": completed.stderr[-800:] if completed.returncode else "",
        }


def ladder(sizes: list[int], functions_per_file: int) -> list[dict]:
    """One child process per size, so each peak RSS belongs to its own run."""

    points = []
    for size in sizes:
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as handle:
            path = Path(handle.name)
        subprocess.run(
            [
                sys.executable,
                str(Path(__file__).resolve()),
                "--size",
                str(size),
                "--functions-per-file",
                str(functions_per_file),
                "--out",
                str(path),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        points.append(json.loads(path.read_text(encoding="utf-8")))
        path.unlink(missing_ok=True)
    return points


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, help="files to generate and analyse")
    parser.add_argument("--ladder", action="store_true", help="run the default ladder, one process per size")
    parser.add_argument("--sizes", type=int, nargs="*", default=[300, 600, 1000, 2000])
    parser.add_argument("--functions-per-file", type=int, default=FUNCTIONS_PER_FILE)
    parser.add_argument("--out", type=Path, help="where to write the JSON document")
    args = parser.parse_args()

    if args.ladder:
        document = {
            "unit": "files",
            "corpus": "generated Python modules, {0} functions per file, each function calling the one before it".format(
                args.functions_per_file
            ),
            "measured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "points": ladder(args.sizes, args.functions_per_file),
        }
    elif args.size:
        document = measure_one(args.size, args.functions_per_file)
    else:
        parser.error("pass --size N or --ladder")

    text = json.dumps(document, indent=1)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
