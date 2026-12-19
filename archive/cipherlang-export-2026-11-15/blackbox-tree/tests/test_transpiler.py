import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from blackbox.transpiler import modernize


class TestTranspiler(unittest.TestCase):
    def test_python_print_modernized(self):
        src = 'print "hello %s" % name\n'
        r = modernize(src, "python")
        self.assertIn('print(f"hello {name}")', r.output, r.output)
        self.assertIn("percent-format", r.rules_applied)

    def test_python_global_state_dataclass(self):
        src = "count = 0\n\n\ndef bump():\n    return count\n"
        r = modernize(src, "python")
        # default: warn only, no rewrite (safe-by-default)
        self.assertNotIn("class ModernizedState", r.output)
        self.assertTrue(any("global-state" in w for w in r.warnings))
        # opt-in: rewrite enabled
        r2 = modernize(src, "python", allow_global_rewrite=True)
        self.assertIn("class ModernizedState", r2.output)
        self.assertIn("state = ModernizedState()", r2.output)

    def test_python_compiles_after_transform(self):
        src = "MAX = 10\n\n\ndef add(a, b):\n    print \".sum=%s\" % (a + b)\n    return a + b\n"
        r = modernize(src, "python")
        compile(r.output, "legacy.py", "exec")  # raises on bad output

    def test_js_var_and_bind_and_require(self):
        src = ("var cfg = require('config');\n"
               "var n = helper.bind(this);\n"
               "setTimeout(function() { tick(); }, 100);\n"
               "x = function(note) { return note; }.bind(this);\n")
        r = modernize(src, "js")
        self.assertNotRegex(r.output, r"^var cfg", r.output)
        self.assertIn("import cfg from 'config'", r.output)
        self.assertIn("let n =", r.output)
        self.assertIn("=>", r.output)

    def test_unsupported_is_skipped_not_faked(self):
        # fortran remains genuinely unsupported (no transpiler implemented)
        r = modernize("x = 1;\n", "fortran")
        self.assertTrue(r.skipped)
        self.assertEqual(r.output, "x = 1;\n")
        self.assertTrue(any("NOT SUPPORTED" in w for w in r.warnings))

    def test_java_now_supported(self):
        # previously NOT_SUPPORTED; now PASS via java_transpiler
        r = modernize("xs.get(0)", "java")
        self.assertTrue(r.ok)
        self.assertFalse(r.skipped)
        self.assertIn("getFirst", r.rules_applied + r.warnings or r.output)

    def test_php_now_supported(self):
        r = modernize("<?php $x = array(1,2);", "php")
        self.assertTrue(r.ok)
        self.assertIn("short-array", r.rules_applied)

    def test_rust_now_supported(self):
        r = modernize("fn main() { let mut x = 5; println!(\"{}\", x); }", "rust")
        self.assertTrue(r.ok)
        self.assertIn("mut-drop", r.rules_applied)

    def test_go_now_supported(self):
        r = modernize("var v interface{} = 1", "go")
        self.assertTrue(r.ok)
        self.assertIn("any-alias", r.rules_applied)


if __name__ == "__main__":
    unittest.main()
