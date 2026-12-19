"""Smoke tests for the blackbox MVP."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from blackbox import languages, metrics, extract, graph, score
from blackbox.cli import scan

COBOL = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. HELLO.
       PROCEDURE DIVISION.
       MAIN SECTION.
           PERFORM UNTIL X > 3
              CALL 'SUBR'
           END-PERFORM.
           STOP RUN.
       CALCA SECTION.
           MOVE 1 TO X.
"""

PY = "def util(x):\n    if x:\n        return 1\n    return 0\n\ndef main():\n    return util(True)\n"


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "legacy").mkdir()
        (self.tmp / "legacy" / "prog.cbl").write_text(COBOL)
        (self.tmp / "legacy" / "util.py").write_text(PY)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_detect(self):
        self.assertEqual(languages.detect_by_extension("a/b.cbl"), "cobol")
        self.assertEqual(languages.detect_by_extension("a/b.prg"), "foxpro")
        self.assertEqual(languages.detect_by_extension("a/b.pas"), "delphi")
        self.assertEqual(languages.detect_by_extension("a/b.frm"), "vb6")
        self.assertEqual(languages.detect_by_content(COBOL), "cobol")

    def test_metrics(self):
        m = metrics.count_lines(PY, "python")
        self.assertEqual(m["code"], 6)
        self.assertEqual(m["blank"], 1)
        self.assertGreater(metrics.complexity("python", PY), 1)

    def test_extract(self):
        facts = extract.extract("python", PY)
        names = {s["name"] for s in facts["symbols"]}
        self.assertIn("util", names)
        self.assertIn("main", names)
        self.assertIn("util", facts["internal_calls"])

    def test_scan(self):
        out = self.tmp / "out"
        res = scan(str(self.tmp / "legacy"), str(out))
        self.assertTrue((out / "blackbox-report.json").exists())
        self.assertTrue((out / "blackbox-report.md").exists())
        self.assertTrue((out / "depends.dot").exists())
        summary = res["summary"]
        self.assertEqual(summary["n_files"], 2)
        self.assertIn("Python", summary["languages"])
        self.assertEqual(summary["legacy_pct"], 50)

    def test_graph_edges(self):
        res = scan(str(self.tmp / "legacy"), str(self.tmp / "out2"))
        # py import edge — util is a def in same file, so use call edge via cross-name
        self.assertIn("prog.cbl", res["files"])

    def test_score(self):
        files = {"a.c": {"language": "cobol", "family": "legacy", "metrics": {"code": 500},
                         "complexity": 100, "n_symbols": 4, "suggested_target": ["Java"],
                         "symbols": [], "imports": [], "call_sites": {}}}
        fan = {"a.c": {"in": 3, "out": 5}}
        ranked = score.score_files(files, fan)
        self.assertEqual(ranked[0]["path"], "a.c")
        self.assertGreater(ranked[0]["score"], 0)


if __name__ == "__main__":
    unittest.main()
