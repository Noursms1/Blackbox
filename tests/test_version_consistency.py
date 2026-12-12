from __future__ import annotations

import importlib.metadata

import blackbox


def test_version_consistency() -> None:
    assert blackbox.__version__ == importlib.metadata.version("blackbox-engineering")
    assert blackbox.__version__.startswith("0.8.")
