"""Load the demo service as a module, with its own data directory per test."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

DEMO = Path(__file__).resolve().parents[1]
pytest.importorskip("fastapi", reason="the demo service needs fastapi to be tested")


def load_app(monkeypatch, tmp_path, token: str = "test-token"):
    """Import demo/app.py fresh, pointed at a temporary DATA_DIR."""
    monkeypatch.setenv("AUTH_TOKEN", token)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("COOKIE_SECURE", "0")
    sys.modules.pop("blackbox_demo_app", None)
    spec = importlib.util.spec_from_file_location("blackbox_demo_app", DEMO / "app.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["blackbox_demo_app"] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def demo(monkeypatch, tmp_path):
    return load_app(monkeypatch, tmp_path)
