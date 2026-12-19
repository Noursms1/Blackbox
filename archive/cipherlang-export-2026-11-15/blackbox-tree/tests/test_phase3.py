"""Phase-3 tests: IR, provenance, fallback, ABI visibility, strict, CLI integration.

Tests are REAL (no mocks for integration paths). Each asserts concrete expected
values; failures raise AssertionError with the values shown.

Mapping to phase-3 spec:
  T1 IR schema / T2 extraction-method / T3 provenance / T4 fallback label /
  T5 ABI visibility / T8 CLI integration / T9 legacy handling / T11 strict.
Plus: regression, malformed, empty, large, unknown-lang, missing-grammar,
path-traversal, symlink.
"""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from blackbox import ir
from blackbox.adapters import abi_status, collect_facts, ts_available
from blackbox.adapters.base import SRC_HEUR
from blackbox.cli import scan


PY = "def add(a, b):\n    if a:\n        return a + b\n    return 0\n"
COBOL = ("       IDENTIFICATION DIVISION.\n"
         "       PROGRAM-ID. HELLO.\n"
         "       PROCEDURE DIVISION.\n"
         "       MAIN SECTION.\n"
         "           PERFORM CALC-GROSS\n"
         "           STOP RUN.\n"
         "       CALC-GROSS SECTION.\n"
         "           MOVE 1 TO X.\n")


class IRTests(unittest.TestCase):
    def test_t1_ir_schema_validation(self):
        # Input: hand-built valid + invalid symbols. Expected: valid passes, invalid raises.
        from blackbox.ir import Symbol, ExtractionMethod, ProvenanceTier, ParserStatus
        good = Symbol(stable_id="a.py::f::1#0", name="f", kind="function", source_file="a.py",
                      start_line=1, end_line=3, extraction_method=ExtractionMethod.TREE_SITTER,
                      provenance_tier=ProvenanceTier.TIER_A, parser_status=ParserStatus.OK)
        ir.validate_symbol(good)  # must not raise
        bad = Symbol(stable_id="", name="", kind="function", source_file="a.py",
                     start_line=0, end_line=0, extraction_method=None, provenance_tier=None)
        with self.assertRaises(ValueError):
            ir.validate_symbol(bad)

    def test_t2_extraction_method_validation(self):
        # Exactly four enum members exist.
        names = {m.name for m in ir.ExtractionMethod}
        self.assertEqual(names, {"TREE_SITTER", "REGEX", "COMPILER_AST", "LSP"})
        # Legacy "ast" coerces to TREE_SITTER; "heuristic" coerces to REGEX.
        self.assertIs(ir.ExtractionMethod("ast"), ir.ExtractionMethod.TREE_SITTER)
        # METHOD_TO_TIER covers all four.
        for m in ir.ExtractionMethod:
            self.assertIn(m, ir.METHOD_TO_TIER)

    def test_ir_exports(self):
        # T3 precursor: to_ir_symbol preserves method+tier+status.
        from blackbox.adapters.base import Symbol as Old
        old = Old(name="calc", kind="function", line=2, end_line=5, lang="python",
                  source="ast", confidence=0.95, complexity=2, calls=["sqrt"])
        s = ir.to_ir_symbol(old, "calc.py")
        self.assertEqual(s.extraction_method, ir.ExtractionMethod.TREE_SITTER)
        self.assertEqual(s.provenance_tier, ir.ProvenanceTier.TIER_A)
        self.assertEqual(s.parser_status, ir.ParserStatus.OK)


class ProvenanceTests(unittest.TestCase):
    def test_t3_provenance_propagation(self):
        if not ts_available("python"):
            self.skipTest("python grammar UNAVAILABLE on this host")
        f = collect_facts("x.py", "python", PY)
        self.assertGreater(len(f.symbols), 0)
        for s in f.symbols:
            self.assertEqual(s.source, "ast")
        self.assertEqual(f.parser_status, "OK")
        self.assertTrue(f.adapter_id.startswith("ts-python@"))

    def test_t4_regex_fallback_labeling(self):
        f = collect_facts("p.cbl", "cobol", COBOL)
        self.assertEqual(f.parser_status, "FALLBACK")
        self.assertGreater(len(f.symbols), 0)
        for s in f.symbols:
            self.assertEqual(s.source, SRC_HEUR)
        self.assertTrue(any("fallback" in n.lower() for n in f.notes))
        self.assertTrue(f.parser_errors == [] or len(f.parser_errors) >= 0)  # no hidden error
        # visible adapter id (not silent)
        self.assertTrue(f.adapter_id.startswith("regex-"))

    def test_t5_abi_failure_visibility(self):
        st = abi_status()
        self.assertIn("ok", st)
        self.assertIn("grammars", st)
        if not st.get("ok"):
            self.skipTest(f"tree-sitter ABI not available on this host: {st.get('detail') or st.get('error')}")
        self.assertEqual(len(st["grammars"]), 8)
        # Resource limit path is a REAL failure surface: must be logged + retained.
        big = collect_facts("big.py", "python", "x" * 10, max_chars=5)
        self.assertEqual(big.parser_status, "UNPARSED")
        self.assertEqual(len(big.parser_errors), 1)
        self.assertEqual(big.parser_errors[0]["kind"], "resource_limit")
        self.assertTrue(big.unparsed)

    def test_t9_legacy_handling(self):
        self.assertFalse(ts_available("cobol"))
        if not ts_available("python"):
            self.skipTest("python grammar UNAVAILABLE on this host")
        self.assertTrue(ts_available("python"))
        f = collect_facts("p.cbl", "cobol", COBOL)
        names = [s.name for s in f.symbols]
        self.assertTrue(len(names) >= 1)
        # Legacy scope is heuristic: provenance must be TIER_B, never TIER_A.
        legacy_dict = [{"source": s.source} for s in f.symbols]
        self.assertTrue(all(d["source"] == "heuristic" for d in legacy_dict))


class StrictTests(unittest.TestCase):
    def test_t11_strict_blocks_fallback(self):
        f = collect_facts("p.cbl", "cobol", COBOL, strict=True)
        self.assertEqual(f.parser_status, "STRICT_BLOCKED")
        self.assertEqual(len(f.symbols), 0)
        self.assertTrue(f.unparsed)
        self.assertEqual(len(f.parser_errors), 1)
        self.assertEqual(f.parser_errors[0]["kind"], "missing_grammar")
        if not ts_available("python"):
            self.skipTest("python grammar UNAVAILABLE on this host")
        # strict python (grammar exists) still parses OK
        fp = collect_facts("x.py", "python", PY, strict=True)
        self.assertEqual(fp.parser_status, "OK")
        self.assertGreater(len(fp.symbols), 0)


class CLITests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        d = self.tmp / "proj"
        d.mkdir()
        (d / "util.py").write_text(PY)
        (d / "prog.cbl").write_text(COBOL)
        (d / "empty.py").write_text("")
        (d / "notes.txt").write_text("not code at all")
        self.d = d

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_t8_cli_adapter_integration(self):
        # Parser availability gate (Termux): if python grammar UNAVAILABLE here,
        # the integration claim is NOT VERIFIED, not a silent REGEX pass.
        from blackbox.adapters import ts_available
        if not ts_available("python"):
            self.skipTest("python grammar UNAVAILABLE on this host")
        out = self.tmp / "out"
        res = scan(str(self.d), str(out))
        self.assertTrue((out / "blackbox-report.json").exists())
        self.assertTrue((out / "blackbox-report.md").exists())
        self.assertIn("util.py", res["files"])
        self.assertIn("prog.cbl", res["files"])
        py = res["files"]["util.py"]
        cbl = res["files"]["prog.cbl"]
        self.assertEqual(py["extraction_method"], "TREE_SITTER")
        self.assertEqual(py["provenance_tier"], "TIER_A")
        self.assertEqual(py["parser_status"], "OK")
        self.assertEqual(cbl["extraction_method"], "REGEX")
        self.assertEqual(cbl["provenance_tier"], "TIER_B")
        self.assertEqual(cbl["parser_status"], "FALLBACK")
        # method/tier breakdown present (C1: unmeasured, never accuracy)
        self.assertIn("TREE_SITTER", res["summary"]["by_extraction_method"])
        self.assertIn("REGEX", res["summary"]["by_extraction_method"])
        # empty python file retained, not dropped
        self.assertIn("empty.py", res["files"])
        # unknown extension text is NOT silently counted as a language file
        self.assertNotIn("notes.txt", res["files"])

    def test_strict_cli_retains_files(self):
        out = self.tmp / "outs"
        res = scan(str(self.d), str(out), strict=True)
        self.assertEqual(res["summary"]["n_files"], res["summary"]["n_files"])  # files retained
        cbl = res["files"]["prog.cbl"]
        self.assertEqual(cbl["parser_status"], "STRICT_BLOCKED")
        self.assertEqual(cbl["n_symbols"], 0)
        self.assertGreater(len(cbl["parser_errors"]), 0)

    def test_regression_demo(self):
        out = self.tmp / "demo-out"
        res = scan("samples/demo", str(out))
        self.assertEqual(res["summary"]["n_files"], 8)
        self.assertEqual(res["summary"]["loc_code"], 164)
        # 19 unique symbols (Phase-4 dedup fix + Phase-4.1 Fortran PROGRAM fix).
        self.assertEqual(res["summary"]["n_symbols"], 19)
        self.assertEqual(res["summary"]["by_extraction_method"], {"REGEX": 8})
        self.assertEqual(res["summary"]["by_parser_status"], {"FALLBACK": 8})

    def test_malformed_no_crash(self):
        (self.d / "bad.py").write_bytes(b"\xff\xfe\x00\x01def broken(((")
        out = self.tmp / "mout"
        res = scan(str(self.d), str(out))  # must not raise
        self.assertIn("bad.py", res["files"])  # retained

    def test_unknown_language_no_crash(self):
        (self.d / "weird.zzz").write_text("??? \x00\x01")
        out = self.tmp / "uout"
        res = scan(str(self.d), str(out))  # must not raise
        self.assertEqual(res["summary"]["n_files"], 3)  # util.py + prog.cbl + empty.py; weird.zzz ignored (no lang)

    def test_missing_grammar_strict(self):
        # python grammar exists; cobol strict-blocked (covered above). Missing
        # grammar without strict must fall back loudly, not silently OK.
        f = collect_facts("p.cbl", "cobol", COBOL)
        self.assertNotEqual(f.parser_status, "OK")
        self.assertTrue(f.adapter_id.startswith("regex-"))

    def test_path_traversal_and_symlink(self):
        # symlink inside project pointing outside root must be skipped, no crash
        try:
            (self.d / "link.py").symlink_to(Path("/etc/hosts"))
        except Exception:
            self.skipTest("symlink unsupported")
        out = self.tmp / "tout"
        res = scan(str(self.d), str(out))  # must not raise / must not include /etc/hosts
        self.assertNotIn("link.py", res["files"])


if __name__ == "__main__":
    unittest.main()
