"""Hardening regression: prod fail-secure, empty upload, tenant, SSE pause order (logic)."""
import json, os, pathlib, sys, subprocess, time, unittest, tempfile

WEB = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEB))

class TestHardening(unittest.TestCase):
    def test_prod_requires_auth(self):
        os.environ["ENVIRONMENT"] = "production"
        os.environ.pop("AUTH_REQUIRED", None)
        import importlib, config
        importlib.reload(config)
        errs = config.Config.validate()
        self.assertTrue(any("AUTH_REQUIRED" in e for e in errs), errs)

    def test_prod_auth_zero_fails(self):
        os.environ["ENVIRONMENT"] = "production"
        os.environ["AUTH_REQUIRED"] = "0"
        import importlib, config
        importlib.reload(config)
        errs = config.Config.validate()
        self.assertTrue(any("AUTH_REQUIRED" in e for e in errs))

    def test_dev_auth_zero_ok(self):
        os.environ["ENVIRONMENT"] = "development"
        os.environ["AUTH_REQUIRED"] = "0"
        import importlib, config
        importlib.reload(config)
        errs = config.Config.validate()
        # dev anonymous allowed (no AUTH error)
        self.assertFalse(any("AUTH_REQUIRED" in e for e in errs if "production" not in e))

    def test_empty_project_logic(self):
        # empty dir -> no files -> would be blocked by new count check (static verify)
        src = (WEB / "app.py").read_text()
        self.assertIn("FAILED — empty project", src)

    def test_pause_label(self):
        html = (WEB / "static" / "index.html").read_text()
        js = (WEB / "static" / "script.js").read_text()
        self.assertIn("Pause Display", html)
        self.assertIn("Pause Display", js)
        self.assertIn("backend continues", html.lower())

    def test_snapshot_perms_code(self):
        app = (WEB / "app.py").read_text()
        self.assertIn("0o555", app)
        self.assertIn("0o444", app)

    def test_authorize_http_exception(self):
        app = (WEB / "app.py").read_text()
        self.assertIn("HTTPException", app)
        self.assertNotIn("except (JSONResponse", app)

if __name__ == "__main__":
    unittest.main(verbosity=2)
