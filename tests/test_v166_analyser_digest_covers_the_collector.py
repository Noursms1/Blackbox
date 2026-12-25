"""The analyser digest covers the collector, so a stored baseline cannot vouch for it.

`analyser_digest` used to be a digest of the rule and adapter sources only. The
D2/D3 series changed what the collector writes about 178 files - `read_as`, the
reasons, `read_whole` - and the digest did not move: a baseline taken before that
series and one taken after it looked like the same analyser, which is the one thing
the digest exists to prevent.

The fix is the collector's own sources in the digest, and the cost is stated rather
than discovered: every stored baseline is invalidated. `tests/fixtures/
baseline_before_collector_digest.json` is a real baseline taken on the commit before
this change, and the test below loads it and shows the refusal a reader now gets.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from blackbox.analysis_identity import COLLECTOR_FILES, describe
from blackbox.baseline import Baseline, from_tree
from blackbox.delta import DeltaRefused, compare

ROOT = Path(__file__).resolve().parents[1]
STORED = ROOT / "tests" / "fixtures" / "baseline_before_collector_digest.json"
FIXTURE = ROOT / "tests" / "fixtures" / "legacy_sample"


def test_the_digest_covers_the_collector() -> None:
    identity = describe()
    assert identity.collector_files == len(COLLECTOR_FILES)
    assert identity.collector_sources
    assert "collector_sources" in identity.body()
    assert "blackbox/ledger/engine.py" in COLLECTOR_FILES


def test_the_digest_moves_when_the_collector_moves(tmp_path: Path) -> None:
    for relative in COLLECTOR_FILES:
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text((ROOT / relative).read_text(encoding="utf-8"), encoding="utf-8")
    before = describe(root=tmp_path)
    edited = tmp_path / COLLECTOR_FILES[0]
    edited.write_text(edited.read_text(encoding="utf-8") + "\n# a changed collector\n",
                      encoding="utf-8")
    after = describe(root=tmp_path)
    assert before.collector_sources != after.collector_sources
    assert before.digest != after.digest


def test_a_baseline_from_before_the_change_is_refused() -> None:
    stored = Baseline.load(json.loads(STORED.read_text(encoding="utf-8")))
    # It predates the collector being in the digest, and it says so in its own record.
    assert "collector_sources" not in stored.analyser
    current = from_tree(FIXTURE, project=stored.project, name="after")
    with pytest.raises(DeltaRefused) as caught:
        compare(stored, current)
    assert caught.value.reason == "analyser_changed"
    assert stored.analyser["digest"] in str(caught.value)
    assert current.analyser["digest"] in str(caught.value)


def test_the_same_code_on_both_sides_still_compares() -> None:
    before = from_tree(FIXTURE, project="p", name="a")
    after = from_tree(FIXTURE, project="p", name="b")
    delta = compare(before, after)
    assert delta.entries, "two runs of the same tree and the same code must still compare"
