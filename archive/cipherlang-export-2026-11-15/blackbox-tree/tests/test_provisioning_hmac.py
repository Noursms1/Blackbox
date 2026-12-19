"""R9 — Blackbox -> Aimove /provision HMAC signing.

These tests do NOT re-implement the signature scheme to check it. The
integration tests boot the real Aimove fabric (the TypeScript server carrying
the R8 mandatory-HMAC patch) and send real HTTP requests through
`blackbox.provisioning`. The server decides whether the signature is valid.

Run from the repository root:

    PYTHONPATH=. python3 tests/test_provisioning_hmac.py -v
"""
import json
import os
import shutil
import socket
import subprocess
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from blackbox import provisioning

AIMOVE_ROOT = Path(os.environ.get("AIMOVE_ROOT", "/root/projects/Aimove"))
TEST_KEY = "k" * 32
OTHER_KEY = "z" * 32

BOOTSTRAP = """
import { Fabric } from 'FABRIC_PATH'
const root = process.argv[2]
const fabric = new Fabric(root)
await fabric.boot()
console.log('READY ' + fabric.config.port)
process.on('SIGTERM', () => { fabric.shutdown().then(() => process.exit(0)) })
setInterval(() => {}, 1000)
""".replace("FABRIC_PATH", str(AIMOVE_ROOT / "src/fabric.ts"))


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def http_post(url: str, body: dict, timeout: float = 15):
    """POST JSON, returning (status_code, parsed_body_or_text)."""
    data = json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, headers={"content-type": "application/json"}, method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, raw


class CanonicalisationTests(unittest.TestCase):
    """The canonical string must be byte-identical to JS JSON.stringify."""

    def test_canonical_key_order_and_compactness(self):
        canon = provisioning._canonical(
            "blackbox", "repo_provision", {"language": "python"}
        )
        self.assertEqual(
            canon,
            '{"from":"blackbox","request_type":"repo_provision","payload":{"language":"python"}}',
        )

    def test_canonical_preserves_nested_order(self):
        canon = provisioning._canonical(
            "blackbox",
            "repo_provision",
            {"language": "python", "requirements": {"era": "pre-2018", "type": "lib"}},
        )
        self.assertIn(
            '"payload":{"language":"python","requirements":{"era":"pre-2018","type":"lib"}}',
            canon,
        )

    def test_canonical_does_not_escape_non_ascii(self):
        canon = provisioning._canonical("blackbox", "research_provision", {"q": "نور"})
        self.assertIn("نور", canon)

    def test_canonical_has_no_spaces(self):
        canon = provisioning._canonical("blackbox", "knowledge_lookup", {"key": "a b"})
        self.assertNotIn(": ", canon)
        self.assertNotIn(", ", canon)


class SigningTests(unittest.TestCase):
    def test_signature_is_sha256_hex(self):
        canon = provisioning._canonical("blackbox", "knowledge_lookup", {"key": "x"})
        sig = provisioning._sign(canon, TEST_KEY)
        self.assertEqual(len(sig), 64)
        int(sig, 16)  # raises if not hex
        self.assertEqual(sig, provisioning._sign(canon, TEST_KEY))

    def test_signature_depends_on_key(self):
        canon = provisioning._canonical("blackbox", "knowledge_lookup", {"key": "x"})
        self.assertNotEqual(
            provisioning._sign(canon, TEST_KEY), provisioning._sign(canon, OTHER_KEY)
        )

    def test_signature_depends_on_payload(self):
        a = provisioning._canonical("blackbox", "knowledge_lookup", {"key": "x"})
        b = provisioning._canonical("blackbox", "knowledge_lookup", {"key": "y"})
        self.assertNotEqual(
            provisioning._sign(a, TEST_KEY), provisioning._sign(b, TEST_KEY)
        )

    def test_signature_depends_on_request_type(self):
        payload = {"key": "x"}
        a = provisioning._canonical("blackbox", "knowledge_lookup", payload)
        b = provisioning._canonical("blackbox", "research_provision", payload)
        self.assertNotEqual(
            provisioning._sign(a, TEST_KEY), provisioning._sign(b, TEST_KEY)
        )


class FailClosedTests(unittest.TestCase):
    def test_no_key_returns_error_and_never_sends(self):
        with mock.patch.dict(
            os.environ, {"AIMOVE_AGENT_KEY": "", "AIMOVE_PROVISION_KEY": ""}
        ):
            with mock.patch(
                "urllib.request.urlopen",
                side_effect=AssertionError("must not send an unsigned request"),
            ):
                out = provisioning._provision("repo_provision", {"language": "python"})
        self.assertEqual(out["status"], "error")
        self.assertIn("not configured", out["error"])

    def test_public_helpers_fail_closed_without_key(self):
        with mock.patch.dict(
            os.environ, {"AIMOVE_AGENT_KEY": "", "AIMOVE_PROVISION_KEY": ""}
        ):
            for call in (
                lambda: provisioning.request_repo("python"),
                lambda: provisioning.request_research("python", "pattern"),
                lambda: provisioning.request_knowledge("key"),
            ):
                out = call()
                self.assertEqual(out["status"], "error")
                self.assertIn("not configured", out["error"])

    def test_key_not_leaked_in_error_output(self):
        with mock.patch.dict(
            os.environ, {"AIMOVE_AGENT_KEY": "", "AIMOVE_PROVISION_KEY": ""}
        ):
            out = provisioning._provision("repo_provision", {"language": "python"})
        self.assertNotIn(TEST_KEY, json.dumps(out))

    def test_no_hardcoded_key_in_source(self):
        import re

        source = Path(provisioning.__file__).read_text(encoding="utf-8")
        self.assertNotIn(TEST_KEY, source)
        # No string literal assigned to a secret-looking name.
        literal_secret = re.compile(
            r"""^\s*[A-Za-z_][A-Za-z0-9_]*(?:KEY|SECRET)[A-Za-z0-9_]*\s*=\s*["'][^"']+["']""",
            re.MULTILINE,
        )
        self.assertIsNone(literal_secret.search(source))

    def test_public_api_preserved(self):
        for name in (
            "_provision",
            "_kb",
            "_save",
            "request_repo",
            "request_research",
            "request_knowledge",
            "persist",
            "FABRIC",
            "KB",
        ):
            self.assertTrue(hasattr(provisioning, name), f"missing {name}")


@unittest.skipUnless(
    (AIMOVE_ROOT / "src" / "fabric.ts").exists() and shutil.which("node"),
    "Aimove source + node required for the live integration test",
)
class LiveFabricIntegrationTests(unittest.TestCase):
    """Boot the real fabric (R8 patch) and verify signatures against it."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        (root / ".aimove").mkdir(parents=True, exist_ok=True)
        port = free_port()
        (root / ".aimove" / "fabric.json").write_text(
            json.dumps(
                {"port": port, "leaseMs": 90_000, "maxAttempts": 3, "agents": []}
            ),
            encoding="utf-8",
        )
        boot = root / "boot.mjs"
        boot.write_text(BOOTSTRAP, encoding="utf-8")
        env = dict(os.environ)
        env["SOVEREIGN_ROOT"] = str(root / "sovereign")
        # The fabric process must know the provision key (it reads process.env).
        env["AIMOVE_PROVISION_KEY"] = TEST_KEY
        env.pop("AIMOVE_AGENT_KEY", None)
        cls.proc = subprocess.Popen(
            ["node", str(boot), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
        )
        line = cls.proc.stdout.readline().strip()
        if not line.startswith("READY"):
            cls.proc.terminate()
            try:
                cls.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                cls.proc.kill()
            raise RuntimeError(
                "fabric failed to boot: %r / %r" % (line, cls.proc.stderr.read())
            )
        cls.base = "http://127.0.0.1:%d" % port

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        try:
            cls.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            cls.proc.kill()
        cls.tmp.cleanup()

    def _with_key(self, key):
        return mock.patch.dict(
            os.environ, {"AIMOVE_AGENT_KEY": "", "AIMOVE_PROVISION_KEY": key}
        )

    def test_valid_signature_is_accepted_by_real_server(self):
        with self._with_key(TEST_KEY), mock.patch.object(
            provisioning, "FABRIC", self.base
        ):
            out = provisioning._provision("knowledge_lookup", {"key": "r9-probe"})
        # A 200 body from the knowledge_lookup branch: authentication passed.
        self.assertIn(out.get("status"), ("not_found", "found"), msg=str(out))

    def test_wrong_key_is_rejected_with_401(self):
        with self._with_key(OTHER_KEY), mock.patch.object(
            provisioning, "FABRIC", self.base
        ):
            out = provisioning._provision("knowledge_lookup", {"key": "r9-probe"})
        self.assertEqual(out["status"], "error")
        self.assertIn("401", out["error"])

    def test_missing_key_is_rejected_with_401_by_server(self):
        # Bypass the client guard to prove the server itself rejects unsigned calls.
        status, body = http_post(
            self.base + "/provision",
            {
                "from": "blackbox",
                "request_type": "knowledge_lookup",
                "payload": {"key": "r9-probe"},
            },
        )
        self.assertEqual(status, 401)
        self.assertEqual(body.get("error"), "hmac required")

    def test_tampered_payload_is_rejected_by_server(self):
        signed_for = provisioning._canonical(
            "blackbox", "knowledge_lookup", {"key": "original"}
        )
        sig = provisioning._sign(signed_for, TEST_KEY)
        status, body = http_post(
            self.base + "/provision",
            {
                "from": "blackbox",
                "request_type": "knowledge_lookup",
                "payload": {"key": "tampered"},
                "hmac": sig,
            },
        )
        self.assertEqual(status, 401)
        self.assertEqual(body.get("error"), "hmac mismatch")

    def test_tampered_request_type_is_rejected_by_server(self):
        signed_for = provisioning._canonical(
            "blackbox", "knowledge_lookup", {"key": "x"}
        )
        sig = provisioning._sign(signed_for, TEST_KEY)
        status, body = http_post(
            self.base + "/provision",
            {
                "from": "blackbox",
                "request_type": "research_provision",
                "payload": {"key": "x"},
                "hmac": sig,
            },
        )
        self.assertEqual(status, 401)
        self.assertEqual(body.get("error"), "hmac mismatch")

    def test_signature_does_not_leak_key(self):
        with self._with_key(TEST_KEY), mock.patch.object(
            provisioning, "FABRIC", self.base
        ):
            out = provisioning._provision("knowledge_lookup", {"key": "r9-probe"})
        self.assertNotIn(TEST_KEY, json.dumps(out))


if __name__ == "__main__":
    unittest.main(verbosity=2)
