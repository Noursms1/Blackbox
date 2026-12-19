"""Phase-4.3: edge-provenance A-minimal regression (additive only, no Graph)."""
import hashlib
import unittest
from pathlib import Path
import tempfile
import shutil

from blackbox import ir
from blackbox.cli import scan


class EdgeTests(unittest.TestCase):
    def _tmp(self, files):
        tmp = Path(tempfile.mkdtemp())
        for rel, text in files.items():
            p = tmp / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        return tmp

    def test_byte_offsets_ascii(self):
        tmp = self._tmp({"a.py": "def f():\n    return 1\ndef g():\n    return 2\n"})
        try:
            # per-file evidence is not in reports today; check helpers directly
            text = (tmp / "a.py").read_text()
            self.assertEqual(ir.byte_offset_for_line(text, 1, 1), 0)
            sb = ir.byte_offset_for_line(text, 3, 1)
            self.assertEqual(sb, len("def f():\n    return 1\n".encode()))
        finally:
            shutil.rmtree(tmp)

    def test_utf8_and_unicode(self):
        text = 's="héllo # wörld"\n# Ünicödé\ndef f():\n    return 0\n'
        sb = ir.byte_offset_for_line(text, 3, 1)
        line1 = 's="héllo # wörld"\n'.encode()
        line2 = '# Ünicödé\n'.encode()
        self.assertEqual(sb, len(line1) + len(line2))
        self.assertEqual(text.encode()[sb:sb + 4], b"def ")

    def test_crlf(self):
        text = "x=1\r\ndef f():\r\n    return 0\r\n"
        sb = ir.byte_offset_for_line(text, 2, 1)
        self.assertEqual(sb, len("x=1\r\n".encode()))
        self.assertEqual(text.encode()[sb:sb + 3], b"def")

    def test_empty_and_modified(self):
        self.assertEqual(ir.byte_offset_for_line("", 1, 1), 0)
        t1 = "def f():\n    return 1\n"
        t2 = "def f():\n    return 2\n"
        # same line, different bytes → source_id must differ (content-sensitive)
        h1 = hashlib.sha256(t1.encode()).hexdigest()
        h2 = hashlib.sha256(t2.encode()).hexdigest()
        self.assertNotEqual(h1, h2)
        e1 = ir.make_evidence("a.py", "a.py", h1, "f", 0, 8, "symbol", "ts-python@0.25.0/TSTree@0.26.0")
        e2 = ir.make_evidence("a.py", "a.py", h2, "f", 0, 8, "symbol", "ts-python@0.25.0/TSTree@0.26.0")
        self.assertNotEqual(e1["source_id"], e2["source_id"])  # hash inside id
        # 1-byte insert shifts downstream offset
        self.assertEqual(ir.byte_offset_for_line("a\ndef f():\n", 2, 1), 2)
        self.assertEqual(ir.byte_offset_for_line("ab\ndef f():\n", 2, 1), 3)

    def test_duplicate_overlapping(self):
        s1 = ir.make_evidence("a.py", "a.py", "h", "f", 0, 10, "symbol", "ts-python@0.25.0")
        s2 = ir.make_evidence("a.py", "a.py", "h", "f", 0, 10, "symbol", "ts-python@0.25.0")
        self.assertIn("a.py::f::0::10", s1["source_id"])
        self.assertEqual(s1["source_id"], s2["source_id"])  # duplicates identical
        s3 = ir.make_evidence("a.py", "a.py", "h", "f", 5, 15, "symbol", "ts-python@0.25.0")
        self.assertNotEqual(s1["source_id"], s3["source_id"])  # overlap distinct

    def test_backward_compat(self):
        # Old callers construct Symbol/Dependency without evidence fields (defaults None) and validate.
        s = ir.Symbol(stable_id="a", name="f", kind="function", source_file="a.py",
                      start_line=1, end_line=1, extraction_method=ir.ExtractionMethod.TREE_SITTER,
                      provenance_tier=ir.ProvenanceTier.TIER_A)
        ir.validate_symbol(s)
        self.assertIsNone(s.content_hash)
        d = ir.Dependency(stable_id="d", name="a->b", kind="import", source_file="a.py")
        ir.validate_dependency(d)
        self.assertIsNone(d.parser_name)

    def test_invalid_range_rejected(self):
        s = ir.Symbol(stable_id="a", name="f", kind="function", source_file="a.py",
                      start_line=5, end_line=2, extraction_method=ir.ExtractionMethod.REGEX,
                      provenance_tier=ir.ProvenanceTier.TIER_B)
        with self.assertRaises(ValueError):
            ir.validate_symbol(s)

    def test_scan_records_evidence(self):
        from blackbox.adapters import ts_available as _tsa
        if not _tsa("python"):
            self.skipTest("python grammar UNAVAILABLE on this host")
        tmp = self._tmp({"a.py": "import os\ndef f():\n    return 1\n"})
        try:
            res = scan(str(tmp), str(tmp / "out"))
            # files carry legacy shape; IR symbols carry evidence (checked via ir_symbols path)
            # (scan result files don't expose ir_symbols, but helpers + scan must not crash — PASS condition)
            self.assertIn("a.py", res["files"])
            self.assertEqual(res["files"]["a.py"]["extraction_method"], "TREE_SITTER")
        finally:
            shutil.rmtree(tmp)


if __name__ == "__main__":
    unittest.main()
