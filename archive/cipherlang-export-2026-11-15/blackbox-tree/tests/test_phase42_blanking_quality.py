"""Phase-4.2: python blanking safety + real-world ground truth + TERMUX support.

All real (no mocks). Ground truth uses stdlib (CPython 3.12, PSF license) files
only; no network, no upload, no training-data reuse.
"""
import ast
import json
import pathlib
import tempfile
import unittest

from blackbox.adapters.base import _blank_python_comments
from blackbox.adapters import collect_facts
from blackbox.cli import scan


class BlankingSafety(unittest.TestCase):
    def check(self, code, expect_retain, expect_blank):
        b = _blank_python_comments(code)
        self.assertEqual(len(b), len(code), "length must be preserved")
        self.assertEqual(b.count("\n"), code.count("\n"), "newline count must be preserved")
        for s in expect_retain:
            self.assertIn(s, b, f"must retain {s!r}")
        for s in expect_blank:
            self.assertNotIn(s, b, f"must blank {s!r}")
        return b

    def test_single_line(self):
        self.check("x=1 # comment\nprint(x)\n", ["x=1", "print"], ["comment"])

    def test_triple_quoted(self):
        self.check('s="""line1\n# not a comment\nline3"""\nprint(s)\n',
                   ["# not a comment", "line3"], [])

    def test_raw_string(self):
        self.check('r=r"# not comment"\n# real comment\n',
                   ["# not comment"], ["real comment"])

    def test_escaped_quote_string(self):
        # source line: s = "a \" # still string"   then a real comment
        code = 's = "a \\" # still string"\n# real\nx = 1\n'
        b = self.check(code, ["# still string"], ["real\n"])
        self.assertIn("still string", b)

    def test_hash_in_string(self):
        self.check('s="#"\n# c\n', ['"#"'], ["\n# c"])

    def test_crlf(self):
        code = "x=1 # c\r\ny=2\r\n"
        b = self.check(code, ["x=1", "y=2"], ["# c"])
        self.assertIn("\r\n", b)

    def test_unicode(self):
        self.check('s="héllo # wörld"\n# Über comment\n',
                   ["héllo # wörld"], ["Über comment"])

    def test_empty(self):
        self.assertEqual(_blank_python_comments(""), "")
        self.assertEqual(_blank_python_comments("\n"), "\n")

    def test_syntax_error_passthrough(self):
        code = "def broken(((:\n    @@@\n"
        self.assertEqual(_blank_python_comments(code), code)

    def test_parse_equivalence(self):
        # Parser output identical before/after blanking (symbols equal)
        code = ("import os\n"
                "def f(x):\n"
                "    # inner comment\n"
                "    return x + 1  # trailing\n"
                "class A:\n"
                "    def m(self):\n"
                "        return 0\n")
        f1 = collect_facts("a.py", "python", code)
        f2 = collect_facts("b.py", "python", _blank_python_comments(code))
        self.assertEqual([s.name for s in f1.symbols], [s.name for s in f2.symbols])
        self.assertEqual([s.line for s in f1.symbols], [s.line for s in f2.symbols])
        # AST (compiler) agreement on defs
        names = {n.name for n in ast.walk(ast.parse(code)) if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
        pred = {s.name for s in f2.symbols}
        self.assertEqual(names, pred, f"compiler-AST vs tree-sitter mismatch: {names} vs {pred}")


class RealWorldGroundTruth(unittest.TestCase):
    def _truth_from_ast(self, code):
        names = set()
        for n in ast.walk(ast.parse(code)):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.add(n.name)
        return names

    def _stdlib_src(self, rel):
        # Locate a real stdlib file WITHOUT assuming /usr/lib/python3.12 (portable on Termux):
        # try sysconfig paths; fall back to shipped fixtures (tests/fixtures/stdlib/*.py).
        import sysconfig
        candidates = [
            pathlib.Path(sysconfig.get_path("stdlib")) / rel,
        ]
        for cand in candidates:
            if cand.is_file():
                return cand.read_text()
        # shipped fixtures (same ground truth, portable)
        fixture = pathlib.Path("tests/fixtures/stdlib") / pathlib.Path(rel).name
        if fixture.is_file():
            return fixture.read_text()
        self.fail(f"stdlib source not found for {rel} and no fixture at {fixture}")

    def test_stdlib_small_medium(self):
        # json/encoder.py (small-medium, license PSF) — independent GT via compiler AST.
        src = self._stdlib_src("json/encoder.py")
        truth = self._truth_from_ast(src)
        self.assertGreater(len(truth), 10)
        f = collect_facts("encoder.py", "python", src)
        pred = {s.name for s in f.symbols}
        tp = len(truth & pred)
        fp = len(pred - truth)
        fn = len(truth - pred)
        prec = tp / (tp + fp) if (tp + fp) else 0
        rec = tp / (tp + fn) if (tp + fn) else 0
        f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0
        self.assertGreaterEqual(prec, 0.9, f"P={prec:.2f} tp={tp} fp={fp} fn={fn}")
        self.assertGreaterEqual(rec, 0.9, f"R={rec:.2f}")

    def test_stdlib_large(self):
        # http/client.py (large, 1577 lines) — Location Accuracy check.
        src = self._stdlib_src("http/client.py")
        truth_nodes = {n.name: n.lineno for n in ast.walk(ast.parse(src))
                       if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
        self.assertGreater(len(truth_nodes), 40)
        f = collect_facts("client.py", "python", src)
        pred = {s.name: s.line for s in f.symbols}
        tp = len(set(truth_nodes) & set(pred))
        self.assertGreater(tp, 30)
        # location accuracy: exact line match for names present in both
        both = set(truth_nodes) & set(pred)
        exact = sum(1 for n in both if truth_nodes[n] == pred[n])
        loc_acc = exact / len(both)
        self.assertGreaterEqual(loc_acc, 0.95, f"loc {exact}/{len(both)}")


if __name__ == "__main__":
    unittest.main()
