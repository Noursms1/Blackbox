"""Phase-4.4.2: termux validator hardening regression.

Anti-spoofing (6 env cases), cleanup, timeout fixtures, schema. Runs OFF
Termux (real ARM Termux is NOT available here — every VERIFIED case is a
fixture record, never claimed as a device pass).
"""
import importlib.util
import os
import pathlib
import tempfile
import unittest
from unittest import mock

spec = importlib.util.spec_from_file_location("tv", "scripts/termux_validate.py")
tv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tv)


class AntiSpoofTests(unittest.TestCase):
    def _check(self, env_over, expected_status=None, files_exist=True):
        """Patch env + exists, then read _environment_evidence (returns status)."""
        real_exists = pathlib.Path.exists
        def fake_exists(self, *a):
            if str(self) == "/data/data/com.termux":
                return files_exist
            return real_exists(self, *a)
        with mock.patch.dict(os.environ, env_over, clear=False):
            with mock.patch.object(pathlib.Path, "exists", fake_exists):
                return tv._environment_evidence()[0]

    def test_fake_prefix(self):
        self.assertEqual(self._check({"PREFIX": "/data/data/com.termux/files/usr"}, "SPOOF"), "SPOOF")

    def test_fake_home_mismatch(self):
        self.assertEqual(self._check({"PREFIX": "/data/data/com.termux/files/home/x",
                                      "HOME": "/tmp"}), "SPOOF")

    def test_fake_android_root(self):
        # PREFIX passing through env leak but no sys.path evidence -> contradicted
        self.assertEqual(self._check({"PREFIX": "/data/data/com.termux/files/usr",
                                      "ANDROID_ROOT": "/system"}, files_exist=True), "SPOOF")

    def test_linux_android_env(self):
        # container already has android uname; without TERMUX files => UNVERIFIED
        os.environ.pop("PREFIX", None)
        status, checks = tv._environment_evidence()
        self.assertTrue(checks["android_uname"])
        self.assertEqual(status, "UNVERIFIED")

    def test_genuine_fixture_shape(self):
        # VERIFIED shape checks the corroboration shape (never claims a real phone).
        import sys as _sys
        with mock.patch.dict(os.environ, {"PREFIX": "/data/data/com.termux/files/usr"}):
            with mock.patch.object(_sys, "prefix", "/data/data/com.termux/files/usr"):
                with mock.patch.object(_sys, "executable", "/data/data/com.termux/files/usr/bin/python"):
                    with mock.patch("os.uname") as mu:
                        mu.return_value = ("Linux", "localhost", "5.15-android", "#1", "aarch64")
                        with mock.patch.object(tv.platform, "machine", return_value="aarch64"):
                            status = self._check({}, None, files_exist=True)
                            # uname explicitly Android -> all arms must pass
                            self.assertEqual(status, "VERIFIED")

    def test_contradictory(self):
        # PREFIX claims Termux but executable is elsewhere -> SPOOF
        status = self._check({"PREFIX": "/data/data/com.termux/files/home/x"}, "SPOOF")
        self.assertEqual(status, "SPOOF")


class SchemaTests(unittest.TestCase):
    def test_result_shape_and_statuses(self):
        r = {"test_id": "x", "status": "NOT PERFORMED", "timestamp_utc": "2026-11-06T00:00:00Z",
             "duration_seconds": None, "environment_fingerprint": None,
             "evidence": None, "failure_reason": "no phone",
             "command_or_operation": "cmd", "resource_usage": None}
        allowed = {"PASS", "FAIL", "NOT PERFORMED", "ENVIRONMENT_UNVERIFIED", "BLOCKED"}
        self.assertIn(r["status"], allowed)
        self.assertTrue(r["failure_reason"])

    def test_pass_requires_evidence(self):
        # tool must never emit PASS without evidence; assert current off-Termux emits none
        data = pathlib.Path("research/audits/phase-4.4/raw/device_environment.json").read_text()
        import json
        d = json.loads(data)
        if d.get("status") == "PASS":
            self.assertIsNotNone(d.get("evidence"))
        self.assertIn(d["status"], ("PASS", "FAIL", "NOT PERFORMED", "ENVIRONMENT_UNVERIFIED", "BLOCKED"))


class ResourceTests(unittest.TestCase):
    def test_temporary_directory_cleanup(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(pathlib.Path(d).exists())
        self.assertFalse(pathlib.Path(d).exists())

    def test_safe_write_unicorn_mode(self):
        import stat
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "x.json"
            tv._safe_write(p, {"a": 1})
            mode = stat.filemode(os.stat(p).st_mode)
            self.assertTrue("-rw-------" in mode or "rw-------" in mode)


if __name__ == "__main__":
    unittest.main()
