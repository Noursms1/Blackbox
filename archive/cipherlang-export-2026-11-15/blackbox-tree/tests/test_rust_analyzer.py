import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from blackbox.transpiler import modernize


class TestRustMutAnalyzer(unittest.TestCase):
    def test_plain_unused_mut_dropped(self):
        r = modernize("fn main() { let mut x = 5; println!(\"{}\", x); }\n", "rust")
        self.assertIn("let x = 5;", r.output)
        self.assertIn("mut-drop", r.rules_applied)

    def test_mut_with_plain_reassign_kept(self):
        src = "fn main() { let mut x = 5; x = 6; println!(\"{}\", x); }\n"
        r = modernize(src, "rust")
        self.assertIn("let mut x = 5;", r.output)
        self.assertNotIn("mut-drop", r.rules_applied)

    def test_mut_with_compound_assign_kept(self):
        for op in ("+=", "-="):
            src = f"fn main() {{ let mut x = 5; x {op} 1; println!(\"{{}}\", x); }}\n"
            r = modernize(src, "rust")
            self.assertIn("let mut x = 5;", r.output, op)

    def test_mut_borrowed_kept(self):
        src = "fn main() { let mut x = 5; let r = &mut x; println!(\"{}\", r); }\n"
        r = modernize(src, "rust")
        self.assertIn("let mut x = 5;", r.output)

    def test_mut_with_push_kept(self):
        src = "fn main() { let mut v = Vec::new(); v.push(1); println!(\"{:?}\", v); }\n"
        r = modernize(src, "rust")
        self.assertIn("let mut v", r.output)

    def test_mut_with_get_mut_kept(self):
        src = "fn main() { let mut m = std::collections::HashMap::new(); m.get_mut(&1); println!(\"{:?}\", m); }\n"
        r = modernize(src, "rust")
        self.assertIn("let mut m", r.output)

    def test_similar_names_x_and_xx(self):
        # xx reassign must NOT keep x's mut (word-boundary discrimination)
        src = "fn main() { let mut x = 1; let mut xx = 2; xx = 3; println!(\"{} {}\", x, xx); }\n"
        r = modernize(src, "rust")
        self.assertIn("let x = 1;", r.output)
        self.assertIn("let mut xx = 2;", r.output)

    def test_name_in_comment_or_string_keeps_mut(self):
        # reassignment inside a comment/string still counts (safe direction: keep)
        src = 'fn main() { let mut x = 5; // x = 6\n println!("{}", x); }\n'
        r = modernize(src, "rust")
        self.assertIn("let mut x = 5;", r.output)

    def test_decl_inside_block_or_loop_processed(self):
        src = "fn main() { for i in 0..3 { let mut t = 0; println!(\"{}\", t); } }\n"
        r = modernize(src, "rust")
        self.assertIn("let t = 0;", r.output)

    def test_typed_decl_form(self):
        src = "fn main() { let mut x: i32 = 5; println!(\"{}\", x); }\n"
        r = modernize(src, "rust")
        self.assertIn("let x: i32 = 5;", r.output)

    def test_unwrap_warns_never_rewrites(self):
        src = "fn main() { let v: Option<i32> = None; let _ = v.unwrap(); }\n"
        r = modernize(src, "rust")
        self.assertTrue(any("unwrap" in w for w in r.warnings))
        self.assertIn("unwrap()", r.output)


if __name__ == "__main__":
    unittest.main()
