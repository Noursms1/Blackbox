import os, sys, shutil, subprocess, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from blackbox.transpiler import modernize

def _has(tool): return shutil.which(tool) is not None

class TestJavaTranspilerCompilers(unittest.TestCase):
    def test_java_modernizes_simple_snippet(self):
        r = modernize('public class T { String s = "hi"; }', "java")
        self.assertIn("var s", r.output)
        self.assertIn("verbose-type", r.rules_applied)
        self.assertTrue(r.ok)
    def test_java_skips_unsupported_pattern(self):
        r = modernize('String s = String.format("hi %s", name);', "java")
        self.assertTrue(any("text-block" in w or "specifiers" in w for w in r.warnings))
        self.assertNotIn('"""', r.output)
    @unittest.skipUnless(_has("javac"), "javac not available")
    def test_java_output_compiles(self):
        src = 'public class T { void f() { String s = "hi"; } }\n'
        r = modernize(src, "java")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "T.java")
            with open(p, "w") as f: f.write(r.output)
            res = subprocess.run(["javac", p], capture_output=True, text=True, timeout=60)
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)

class TestPhpTranspilerCompilers(unittest.TestCase):
    def test_php_modernizes_simple_snippet(self):
        r = modernize("<?php $x = array(\"a\", \"b\");", "php")
        self.assertIn('["a", "b"]', r.output)
        self.assertIn("short-array", r.rules_applied)
    def test_php_skips_unsupported_pattern(self):
        src = "<?php $r = mysql_query('x');"
        r = modernize(src, "php")
        self.assertIn("mysql_query", r.output)
        self.assertTrue(any("mysql_" in w for w in r.warnings))
    @unittest.skipUnless(_has("php"), "php not available")
    def test_php_output_compiles(self):
        src = "<?php $x = array(\"a\", \"b\");\necho $x[0];\n"
        r = modernize(src, "php")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "t.php")
            with open(p, "w") as f: f.write(r.output)
            res = subprocess.run(["php", "-l", p], capture_output=True, text=True, timeout=30)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertIn("No syntax errors", res.stdout + res.stderr)

class TestRustTranspilerCompilers(unittest.TestCase):
    def test_rust_modernizes_simple_snippet(self):
        r = modernize("fn main() { let mut x = 5; println!(\"{}\", x); }\n", "rust")
        self.assertIn("let x = 5;", r.output)
        self.assertIn("mut-drop", r.rules_applied)
    def test_rust_skips_unsupported_pattern(self):
        src = "fn main() { let v: Option<i32> = None; let _ = v.unwrap(); }\n"
        r = modernize(src, "rust")
        self.assertTrue(any("unwrap" in w for w in r.warnings))
        self.assertIn("unwrap()", r.output)  # never rewritten
    @unittest.skipUnless(_has("rustc"), "rustc not available")
    def test_rust_output_compiles(self):
        src = "fn main() { let mut x = 5; println!(\"{}\", x); }\n"
        r = modernize(src, "rust")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "main.rs")
            with open(p, "w") as f: f.write(r.output)
            res = subprocess.run(["rustc", "--crate-type", "lib", p, "-o", os.path.join(d, "lib.rlib")], capture_output=True, text=True, timeout=60)
            self.assertEqual(res.returncode, 0, res.stderr)

class TestGoTranspilerCompilers(unittest.TestCase):
    def test_go_modernizes_simple_snippet(self):
        r = modernize("var v interface{} = 1\n", "go")
        self.assertIn("var v any = 1", r.output)
        self.assertIn("any-alias", r.rules_applied)
    def test_go_skips_unsupported_pattern(self):
        src = "func f() error { if err != nil { return err }; return nil }"
        r = modernize(src, "go")
        self.assertTrue(any("err-handling" in w for w in r.warnings))
        self.assertEqual(r.output, src)
    @unittest.skipUnless(_has("go"), "go not available")
    def test_go_output_compiles(self):
        src = "package main\nimport \"fmt\"\nfunc main() { var v interface{} = 1; fmt.Println(v) }\n"
        r = modernize(src, "go")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "main.go")
            with open(p, "w") as f: f.write(r.output)
            res = subprocess.run(["go", "vet", p], capture_output=True, text=True, timeout=60)
            # vet may warn but syntax must be valid; check no syntax error
            self.assertNotIn("syntax error", (res.stdout + res.stderr).lower())
            res2 = subprocess.run(["go", "run", p], capture_output=True, text=True, timeout=60)
            self.assertEqual(res2.returncode, 0, res2.stdout + res2.stderr)
            self.assertIn("1", res2.stdout)

if __name__ == "__main__":
    unittest.main()
