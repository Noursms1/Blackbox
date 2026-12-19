"""Phase: parser integration — TSX + syntax errors via cli.scan() (no new IR)."""
import pathlib
import tempfile
import unittest

from blackbox.adapters.base import ts_available
from blackbox.cli import scan


class ParserIntegrationTests(unittest.TestCase):
    def _tmp(self, files):
        tmp = pathlib.Path(tempfile.mkdtemp())
        for rel, text in files.items():
            (tmp / rel).write_text(text, encoding="utf-8")
        return tmp

    def test_tsx_jsx_extraction(self):
        if not ts_available("typescript"):
            self.skipTest("typescript grammar UNAVAILABLE on this host")
        tmp = self._tmp({"a.tsx": "export function Hello(props: {name: string}) { return <div>{props.name}</div>; }\n"})
        try:
            r = scan(str(tmp), str(tmp / "out"))
            v = r["files"]["a.tsx"]
            self.assertEqual(v["extraction_method"], "TREE_SITTER")
            self.assertIn("Hello", [s["name"] for s in v["symbols"]])
        finally:
            import shutil
            shutil.rmtree(tmp)

    def test_ts_vs_tsx_kinds(self):
        if not ts_available("typescript"):
            self.skipTest("typescript grammar UNAVAILABLE on this host")
        tmp = self._tmp({
            "a.ts": "export const x: number = 1;\n",
            "b.tsx": "export function H() { return <span />; }\n",
        })
        try:
            r = scan(str(tmp), str(tmp / "out"))
            self.assertEqual(r["files"]["a.ts"]["extraction_method"], "TREE_SITTER")
            self.assertEqual(r["files"]["b.tsx"]["extraction_method"], "TREE_SITTER")
            self.assertEqual(r["files"]["b.tsx"]["symbols"][0]["name"], "H")
        finally:
            import shutil
            shutil.rmtree(tmp)

    def test_syntax_errors_surfaced(self):
        if not ts_available("python"):
            self.skipTest("python grammar UNAVAILABLE on this host (syntax_error requires TREE_SITTER)")
        tmp = self._tmp({"bad.py": "def broken(((:\n", "ok.py": "def f():\n    return 1\n"})
        try:
            r = scan(str(tmp), str(tmp / "out"))
            bad = r["files"]["bad.py"]
            self.assertTrue(any(e.get("kind") == "syntax_error" for e in bad["parser_errors"]))
            self.assertEqual(r["files"]["ok.py"]["parser_status"], "OK")
        finally:
            import shutil
            shutil.rmtree(tmp)

    def test_empty_tsx(self):
        tmp = self._tmp({"e.tsx": ""})
        try:
            r = scan(str(tmp), str(tmp / "out"))
            self.assertIn("e.tsx", r["files"])  # retained, not dropped
        finally:
            import shutil
            shutil.rmtree(tmp)


if __name__ == "__main__":
    unittest.main()
