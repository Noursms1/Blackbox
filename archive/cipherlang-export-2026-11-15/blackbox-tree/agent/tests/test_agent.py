"""Agent read-only + Git + redaction tests (isolated)."""
import json
import os
import pathlib
import sys
import tempfile
import unittest

WEB_PARENT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WEB_PARENT))
from agent.monitor import ProjectMonitor
from agent.registry import AuditLog, TaskRegistry
from agent.analyzer import analyze

class TestAgent(unittest.TestCase):
    def test_read_only(self):
        # watch Blackbox, ensure no write to source (snapshot hashes before/after)
        mon = ProjectMonitor(WEB_PARENT)
        before = analyze(WEB_PARENT)["sha"]
        # operate
        _ = mon.status(); _ = mon.diff_names()
        after = analyze(WEB_PARENT)["sha"]
        self.assertEqual(before, after)

    def test_git_detect(self):
        mon = ProjectMonitor(WEB_PARENT)
        snap = {"head": mon.head(), "status": [], "diff": [], "untracked": []}
        d = mon.detect_changes(snap)
        self.assertIn("head", d["new"])
        self.assertIsInstance(d["conflicts"], list)

    def test_audit_append_only(self):
        td = pathlib.Path(tempfile.mkdtemp())
        al = AuditLog(td / "audit.jsonl")
        al.append("agent", "test", {"password": "should-not-appear", "task": "1"})
        txt = al.path.read_text()
        self.assertNotIn("should-not-appear", txt)
        self.assertTrue(al.verify())

    def test_registry_statuses(self):
        td = pathlib.Path(tempfile.mkdtemp())
        tr = TaskRegistry(td / "tasks.jsonl")
        with self.assertRaises(AssertionError):
            tr.set("bad", "NOT_A_STATUS", {})
        tr.set("t1", "APPROVED", {"baseline": "6143350", "evidence": "test"})
        self.assertTrue((td / "audit.jsonl").exists())

if __name__ == "__main__":
    unittest.main(verbosity=2)
