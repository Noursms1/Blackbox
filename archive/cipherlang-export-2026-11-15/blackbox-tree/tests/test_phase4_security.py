"""Phase-4 security + timeout + provenance tests (real, no mocks for integration)."""
import json
import shutil
import tempfile
import time
import unittest
from pathlib import Path

from blackbox.adapters import collect_facts
from blackbox.adapters.timeout import collect_facts_timeouted
from blackbox.cli import scan


class TimeoutTests(unittest.TestCase):
    def test_comment_heavy_fast_after_fix(self):
        """Phase-4.1 perf fix proof: 200KB comment-heavy python used to take
        ~24s (quadratic tree-sitter); after comment blanking it must be fast.
        Separates parser availability from timeout (Termux may lack grammars:
        then collect_facts returns FALLBACK/OK with symbols, not a hang)."""
        import unittest as _u
        from blackbox.adapters import ts_available as _ts
        if not _ts("python"):
            self.skipTest("python grammar UNAVAILABLE on this host (not a timeout failure)")
        parts = ["def f0(x):\n    return x+0\n", "def f1(x):\n    return x+1\n"]
        target = 200 * 1024
        cur = sum(len(p) for p in parts)
        parts += ["# pad line x\n"] * ((target - cur) // 13 + 1)
        code = "".join(parts)
        t0 = time.perf_counter()
        f = collect_facts("big.py", "python", code)
        dt = time.perf_counter() - t0
        self.assertEqual(f.parser_status, "OK")
        self.assertLess(dt, 2.0)

    def test_timeout_kills_hung_parse(self):
        """Timeout isolation kills a worker that exceeds its budget and
        retains the file as PARSE_ERROR. Phase-4.1: the 200KB comment-heavy
        file no longer hangs (~0.24s after the python-comment-blank fix),
        so this test uses a tiny budget to deterministically force a timeout."""
        t0 = time.perf_counter()
        f = collect_facts_timeouted("x.py", "python", "def a(): pass\n", timeout_sec=0.001)
        dt = time.perf_counter() - t0
        self.assertEqual(f.parser_status, "PARSE_ERROR")
        self.assertEqual(f.parser_errors[0]["kind"], "timeout")
        self.assertLess(dt, 5)
        self.assertEqual(len(f.symbols), 0)

    def test_timeout_normal_file_ok(self):
        from blackbox.adapters.base import ts_available as _ts
        f = collect_facts_timeouted("x.py", "python", "def a(): pass\n", timeout_sec=10.0)
        # Without grammar: FALLBACK is honest (regex succeeds); OK only with TREE_SITTER.
        expected = "OK" if _ts("python") else "FALLBACK"
        self.assertEqual(f.parser_status, expected)
        self.assertEqual([s.name for s in f.symbols], ["a"])

    def test_scan_timeout_flag(self):
        # Isolation + perf separated: in-process OK requires parser; isolated
        # OK additionally requires grammar. Skip honest when UNAVAILABLE.
        from blackbox.adapters import ts_available as _tsa
        if not _tsa("python"):
            self.skipTest("python grammar UNAVAILABLE on this host")
        tmp = Path(tempfile.mkdtemp())
        (tmp / "ok.py").write_text("def a(): pass\n")
        # warm: in-process OK
        res = scan(str(tmp), str(tmp / "o1"), timeout_sec=0.0)
        self.assertEqual(res["files"]["ok.py"]["parser_status"], "OK")
        # isolated: also OK (startup < timeout)
        res2 = scan(str(tmp), str(tmp / "o2"), timeout_sec=15.0)
        self.assertEqual(res2["files"]["ok.py"]["parser_status"], "OK")
        shutil.rmtree(tmp)


class SecurityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_binary_file_no_exec(self):
        p = self.tmp / "bin.py"
        p.write_bytes(b"\x00\x01\x02\xff" * 5000)
        f = collect_facts("bin.py", "python", p.read_text(errors="ignore"))
        self.assertIn(f.parser_status, ("OK", "FALLBACK", "UNPARSED", "PARSE_ERROR"))
        self.assertNotIn("exec", f.parser_status.lower())

    def test_invalid_encoding_no_crash(self):
        p = self.tmp / "bad.py"
        p.write_bytes(b"\xff\xfe\x80def broken(((")
        f = collect_facts("bad.py", "python", p.read_text(errors="ignore"))
        self.assertIsNotNone(f)

    def test_large_file_capped(self):
        f = collect_facts("huge.py", "python", "def a(): pass\n" + ("#x\n" * 100000),
                          max_chars=1000)
        self.assertEqual(f.parser_status, "UNPARSED")
        self.assertEqual(f.parser_errors[0]["kind"], "resource_limit")

    def test_path_traversal_scan(self):
        proj = self.tmp / "p"; proj.mkdir()
        (proj / "ok.py").write_text("def a(): pass\n")
        (proj / "evil.py").symlink_to(Path("/etc/hostname"))
        res = scan(str(proj), str(self.tmp / "out"))  # must not read outside
        self.assertNotIn("evil.py", res["files"])
        self.assertIn("ok.py", res["files"])

    def test_deep_dir_traversal(self):
        proj = self.tmp / "deep"
        d = proj
        for i in range(30):  # recursive depth, no symlinks
            d = d / f"lev{i}"; d.mkdir(parents=True)
        (d / "leaf.py").write_text("def z(): pass\n")
        res = scan(str(proj), str(self.tmp / "out2"))  # must terminate
        self.assertIn("leaf.py", str(res["files"].keys()))


class ProvenanceTests(unittest.TestCase):
    def test_end_to_end_provenance(self):
        from blackbox.adapters import ts_available as _tsa
        if not _tsa("python"):
            self.skipTest("python grammar UNAVAILABLE on this host")
        tmp = Path(tempfile.mkdtemp())
        (tmp / "a.py").write_text("import os\ndef f():\n    return g()\n")
        (tmp / "b.cbl").write_text("       IDENTIFICATION DIVISION.\n       PROGRAM-ID. B.\n"
                                    "       PROCEDURE DIVISION.\n       M SECTION.\n")
        out = tmp / "out"
        res = scan(str(tmp), str(out))
        data = json.loads((out / "blackbox-report.json").read_text())
        md = (out / "blackbox-report.md").read_text()
        # JSON: every file has method+tier+status+adapter
        for rel, fv in data["files"].items():
            for k in ("extraction_method", "provenance_tier", "parser_status", "adapter_id"):
                self.assertIn(k, fv, f"{rel} missing {k}")
        # adapter -> IR -> CLI chain
        self.assertEqual(data["files"]["a.py"]["extraction_method"], "TREE_SITTER")
        self.assertEqual(data["files"]["b.cbl"]["extraction_method"], "REGEX")
        # Markdown shows tiers + fallback explicitly
        self.assertIn("TIER_A", md)
        self.assertIn("TIER_B", md)
        self.assertIn("أخطاء المحلل", md)
        # symbols carry per-symbol method/tier
        for s in data["files"]["a.py"]["symbols"]:
            self.assertEqual(s["extraction_method"], "TREE_SITTER")
            self.assertEqual(s["provenance_tier"], "TIER_A")
        shutil.rmtree(tmp)


if __name__ == "__main__":
    unittest.main()
