"""Parser integration tests: ALL through cli.scan() (the real analysis entry point).

Covers: valid files (4 langs), syntax errors, empty files, UTF-8, large files,
unsupported files, parser failure isolation, regression.
"""
import pathlib
import tempfile
import unittest

from blackbox.adapters.base import ts_available
from blackbox.cli import scan


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        (self.tmp / "a.py").write_text(
            "import os\ndef f():\n    return 1\nclass A:\n    def m(self):\n        return 0\n")
        (self.tmp / "b.js").write_text(
            "function g(n){ if(n) return 1; return 0; }\n")
        (self.tmp / "c.c").write_text(
            "int h(int x){ if(x) return 1; return 0; }\n")
        (self.tmp / "d.cs").write_text(
            "class X { public int M(int k){ return k; } }\n")
        (self.tmp / "bad.py").write_text("def broken(((:\n    @@@\n")
        (self.tmp / "empty.py").write_text("")
        (self.tmp / "u.py").write_text('s="héllo # wörld"\ndef ü():\n    return 0\n',
                                         encoding="utf-8")
        big_parts = [f"def f{i}(x):\n    return x + {i}\n" for i in range(100)]
        (self.tmp / "big.py").write_text("\n".join(big_parts))
        (self.tmp / "notes.zzz").write_text("not a language\n")
        self.out = self.tmp / "out"

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp)

    def test_valid_4_parsers(self):
        if not all(ts_available(l) for l in ("python", "javascript", "c", "csharp")):
            self.skipTest("tree-sitter grammars UNAVAILABLE on this host (python/js/c/csharp)")
        r = scan(str(self.tmp), str(self.out))
        names = {k: [s["name"] for s in r["files"][k]["symbols"]] for k in
                 ("a.py", "b.js", "c.c", "d.cs")}
        self.assertEqual(names["a.py"][0], "f")
        self.assertEqual(r["files"]["b.js"]["symbols"][0]["name"], "g")
        self.assertEqual(r["files"]["c.c"]["symbols"][0]["name"], "h")
        self.assertEqual(r["files"]["d.cs"]["symbols"][0]["name"], "X")
        for k in ("a.py", "b.js", "c.c", "d.cs"):
            self.assertEqual(r["files"][k]["extraction_method"], "TREE_SITTER")
            self.assertEqual(r["files"][k]["provenance_tier"], "TIER_A")
            self.assertEqual(r["files"][k]["parser_status"], "OK")

    def test_syntax_errors(self):
        r = scan(str(self.tmp), str(self.out))
        self.assertIn("bad.py", r["files"])  # retained, never crash
        self.assertTrue(r["files"]["bad.py"]["parser_status"] in ("OK", "FALLBACK", "PARSE_ERROR"))

    def test_empty(self):
        r = scan(str(self.tmp), str(self.out))
        self.assertIn("empty.py", r["files"])
        self.assertEqual(r["files"]["empty.py"]["n_symbols"], 0)

    def test_utf8(self):
        r = scan(str(self.tmp), str(self.out))
        self.assertIn("u.py", r["files"])
        self.assertIn("ü", [s["name"] for s in r["files"]["u.py"]["symbols"]])

    def test_large(self):
        r = scan(str(self.tmp), str(self.out))
        self.assertEqual(r["files"]["big.py"]["n_symbols"], 100)

    def test_unsupported(self):
        r = scan(str(self.tmp), str(self.out))
        self.assertNotIn("notes.zzz", r["files"])  # no language - ignored

    def test_no_regression(self):
        r = scan("samples/demo", str(self.tmp / "demo"))
        self.assertEqual(r["summary"]["n_files"], 8)
        self.assertEqual(r["summary"]["loc_code"], 164)
        self.assertEqual(r["summary"]["by_extraction_method"], {"REGEX": 8})


if __name__ == "__main__":
    unittest.main()
