import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from blackbox.transpiler import modernize


class TestJavaTranspiler(unittest.TestCase):
    def test_verbose_to_var(self):
        r = modernize("class T { void f() { String s = \"hi\"; } }", "java")
        self.assertIn("var s = \"hi\";", r.output)
        self.assertIn("verbose-type", r.rules_applied)

    def test_get_first_rule_warns(self):
        r = modernize("xs.get(0)", "java")
        self.assertIn("getFirst()", r.output)
        self.assertTrue(any("getFirst" in w for w in r.warnings))

    def test_anon_runnable_to_lambda(self):
        src = "x = new Runnable() { public void run() { tick(1); } };"
        r = modernize(src, "java")
        self.assertIn("() -> { tick(1); }", r.output)

    def test_textblock_skips_formats(self):
        r = modernize('String s = String.format("hi %s", name);', "java")
        self.assertNotIn('"""', r.output)
        self.assertTrue(any("text-block" in w or "specifiers" in w for w in r.warnings))


class TestPhpTranspiler(unittest.TestCase):
    def test_short_array(self):
        r = modernize("<?php $x = array(\"a\", \"b\");", "php")
        self.assertIn('["a", "b"]', r.output)
        self.assertIn("short-array", r.rules_applied)

    def test_short_list_destructure(self):
        r = modernize("<?php list($a, $b) = $arr;", "php")
        self.assertIn("[$a, $b] = $arr;", r.output)

    def test_mysql_is_warning_only(self):
        r = modernize("<?php $r = mysql_query('x');", "php")
        self.assertIn("mysql_query", r.output)  # never rewritten
        self.assertTrue(any("mysql_" in w and "manual mysqli" in w for w in r.warnings))

    def test_strict_types_header_once(self):
        r = modernize("<?php echo 1;", "php")
        self.assertTrue(r.output.startswith("<?php\ndeclare(strict_types=1);"))
        self.assertIn("strict-types", r.rules_applied)
        r2 = modernize(r.output, "php")
        self.assertEqual(r2.output.count("declare("), 1)  # idempotent


class TestGoTranspiler(unittest.TestCase):
    def test_interface_to_any(self):
        r = modernize("var v interface{} = 1", "go")
        self.assertIn("var v any = 1", r.output)
        self.assertIn("any-alias", r.rules_applied)

    def test_err_handling_warns_only(self):
        src = "func f() error { if err != nil { return err }; return nil }"
        r = modernize(src, "go")
        self.assertTrue(any("err-handling" in w for w in r.warnings))
        self.assertEqual(r.output, src)  # never silently rewritten


if __name__ == "__main__":
    unittest.main()
