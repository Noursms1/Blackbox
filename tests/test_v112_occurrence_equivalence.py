"""The occurrence table changes where the data sits, never what it says.

The golden file in `tests/golden/probability_before_normalisation.json` is the
probability view of `tests/fixtures/legacy_sample`. It was recorded as the build
before the normalisation wrote it, and re-measured at `HEAD` when the statement
joiner started reading every language instead of VB6 only: a Classic ASP
occurrence now carries the shape it always had in its text, which is a change in
meaning the model was missing, not a change in storage. Every re-measurement
states its reason here.

Re-measured again when a subdirectory became a source under the directory contract:
its catalogue is sorted, where the old walk yielded files in whatever order the
filesystem gave them, so a shape that occurs in two files cites the first in sorted
path order. On this fixture that swaps the citations of four items - F-0001 and
F-0002 cite `Main.frm:13` and F-0003 and F-0004 cite `customer.asp:3`, where before
the pairs were reversed - and their scores with them, because the cited occurrence
is the one whose reachability the model scores. The set of (title, score,
confidence) triples is identical on both sides: this is an ordering change, not a
change in what the model says about any shape.

These tests resolve the references in today's view and compare the result with
that file, field by field, so a change in storage cannot pass as a change in
meaning.

Re-measured once more when business impact moved to one source of truth: the
probability view now carries `impact` per item, decided by
`probability.impact_state`, and the review block and the answer panel read it
instead of each computing their own. This file keeps the storage shape it exists
to record - the occurrence table and its references - and only gains, on every
item, the impact the current build computes for that finding.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from blackbox.occurrences import check, contexts_for, hydrate, table
from blackbox.scanner import analyse_project

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "legacy_sample"
GOLDEN = Path(__file__).resolve().parent / "golden" / "probability_before_normalisation.json"


def _view() -> dict:
    return analyse_project(FIXTURE)["probability"]


def _golden() -> dict:
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


def _digest(value) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def test_finding_count_is_identical():
    assert len(_view()["items"]) == len(_golden()["items"])


def test_every_finding_keeps_its_identity_and_order():
    assert [item["finding_id"] for item in _view()["items"]] == [
        item["finding_id"] for item in _golden()["items"]
    ]


def test_occurrence_count_is_identical():
    view = _view()
    now = sum(
        sum(len(context.get("occurrences") or []) for context in contexts_for(view, item))
        for item in view["items"]
    )
    before = sum(
        sum(len(context.get("occurrences") or []) for context in item.get("contexts") or [])
        for item in _golden()["items"]
    )
    assert now == before
    assert now > 0, "the fixture must carry occurrences or this proves nothing"


def test_context_content_is_identical_per_finding():
    view = _view()
    for item, gold in zip(view["items"], _golden()["items"]):
        assert contexts_for(view, item) == (gold.get("contexts") or []), item["finding_id"]


def test_evidence_and_scores_are_identical():
    view = _view()
    gold = _golden()
    for item, before in zip(view["items"], gold["items"]):
        for field in (
            "current_score",
            "probability",
            "proposed_score",
            "confidence",
            "severity",
            "claim",
            "context_count",
            "further_contexts",
            "independence_score",
            "evidence_id",
        ):
            assert item[field] == before[field], (item["finding_id"], field)


def test_evidence_hashes_are_identical():
    view = _view()
    gold = _golden()
    assert _digest([i.get("basis") for i in view["items"]]) == _digest(
        [i.get("basis") for i in gold["items"]]
    )
    assert _digest([i.get("structure") for i in view["items"]]) == _digest(
        [i.get("structure") for i in gold["items"]]
    )


def test_round_trip_rebuilds_the_previous_report_exactly():
    """Resolve every reference, then compare with the file the old build wrote."""
    view = _view()
    rebuilt = hydrate(view)
    gold = _golden()
    # The old build had no table and no references; after hydration neither
    # should remain, and every other field must match exactly.
    assert "occurrence_table" not in rebuilt
    assert [i["contexts"] for i in rebuilt["items"]] == [i.get("contexts") or [] for i in gold["items"]]
    for item, before in zip(rebuilt["items"], gold["items"]):
        assert {k: v for k, v in item.items() if k != "contexts_ref"} == {
            k: v for k, v in before.items() if k != "contexts_ref"
        }, item["finding_id"]


def test_references_resolve_completely_and_none_are_missing():
    view = _view()
    health = check(view)
    assert health["references"] > 0
    assert health["missing"] == 0
    assert health["resolved"] == health["references"]


def test_the_table_holds_each_distinct_list_once():
    view = _view()
    rows = table(view)
    signatures = [row["id"] for row in rows.values()]
    assert len(signatures) == len(set(signatures))
    for row in rows.values():
        assert row["count"] == len(row["items"])
        assert row["occurrences"] == sum(
            len(context.get("occurrences") or []) for context in row["items"]
        )
