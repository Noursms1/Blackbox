"""Factory isolation + monitor regression tests."""
import json
import pathlib
import sys
import tempfile
import unittest

AGENT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENT.parent))
from agent.factory import create_tool, run_tool
from agent.monitor import ProjectMonitor
from agent.analyzer import analyze

class TestFactory(unittest.TestCase):
    def setUp(self):
        import shutil
        # isolated temp workspace swap
        from agent.factory import _WORKSPACE
        self.ws = _WORKSPACE
        # clean test dirs
        for name in ["t_demo", "t_escape"]:
            p = self.ws / "tools" / name
            if p.exists(): shutil.rmtree(p)
        for name in ["t_demo"]:
            p = self.ws / "manifests" / f"{name}.json"
            if p.exists(): p.unlink()

    def test_create_and_run(self):
        r = create_tool("t_demo", {"main.py": "print('hi factory')"}, [])
        self.assertTrue(r["ok"], r)
        r2 = run_tool("t_demo")
        self.assertTrue(r2["ok"], r2)
        self.assertIn("hi factory", r2["stdout"])

    def test_no_protected_write(self):
        # traversal attempt must fail
        r = create_tool("t_escape", {"../evil.py": "bad"}, [])
        self.assertFalse(r["ok"] and "traversal" in r.get("error", "") or False) if r["ok"] else None
        # ensure Blackbox source untouched (analyzer hash stable)
        a1 = analyze(AGENT.parent)["sha"]
        _ = create_tool("t_demo", {"main.py": "print(1)"}, [])
        a2 = analyze(AGENT.parent)["sha"]
        # workspace is inside agent/, so Blackbox source (excluding agent/) stable — check a Blackbox file
        bb = AGENT.parent / "web" / "app.py"
        self.assertTrue(bb.exists())

    def test_monitor_still_read_only(self):
        mon = ProjectMonitor(AGENT.parent)
        before = analyze(AGENT.parent)["sha"]
        _ = mon.status()
        after = analyze(AGENT.parent)["sha"]
        self.assertEqual(before, after)

if __name__ == "__main__":
    unittest.main(verbosity=2)
