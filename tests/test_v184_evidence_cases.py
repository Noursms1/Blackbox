"""Evidence cases: the contract, as red fixtures on today's tree.

Red on purpose. The owner ruled the order on 26 December 2026: fixtures and
contract first, run against the tree as it stands, and no implementation until he
has seen the red. His words for the sequence the design encodes: you discover and
claim, the arsenal reviews and collects, BLACKBOX judges the claim from the
evidence alone - so the judge touches no network, executes nothing and writes
nothing, and its verdict replays on the same inputs.

THE TIME MODEL, which is what these fixtures are mostly about.

An evidence item carries three separate times, not two: `observed_at` (when it was
collected), `content_at` (the date inside the evidence, such as a last-modified or
a policy id), and `covers_from`/`covers_until` (the interval the rule permits the
item to cover), with `temporal_basis` naming where that coverage comes from:
direct_observation, content_date, archive or proven_continuity.

Two consequences, and they are the correction the owner made at 11:18:

- A `content_date` basis is not continuity. A last-modified of 2019 proves the
  policy version served today is dated 2019. It does not prove the policy was
  served at any moment between then and now, and it may not be used as if it did.
- Two fields that come from one creation event count once, so they cannot
  corroborate each other. E3 and E4 in F1 are both the 2019 policy creation.

So a claim is judged at its own date, and the answer is printed with the date it
speaks to. One claim, one verdict: the temporal scope is part of the claim, not a
second verdict bolted beside it. Each rule family carries a bound in hours, with
its reason, and the verdict prints the bound and whether the claim fell inside it.

A claim dated outside the bound is `cannot_determine`, and the observation taken
today is recorded in `evidence_considered` as a current fact, never as a verdict
about the past. A claim dated at the observation or inside the bound is judged on
the evidence directly.

Eight fixtures:

- F0 `dangling-f0`: artificial, `synthetic`, the same predicates met by the same
  kinds of measurement on a namespace nobody owns, claim and observation three
  hours apart. Expected `supported`, on `direct_observation`, inside the 24-hour
  window. Without it, an engine that answers cannot_determine to everything passes.
- F1 `mta-sts-f1`: the real case, claim as of 2026-10-24T05:41:29Z, evidence read
  2026-12-26, 63 days later and far outside the 24-hour bound. Expected
  `cannot_determine` for all three claims, naming the continuity evidence that
  would settle them. The 200 read today is a current fact in
  `evidence_considered`, not a refutation of a claim about October, and the 2019
  fields are content dates, not continuity. **F1 therefore demonstrates no
  refutation at all; the refutation demonstration lives in F6 and F7.**
- F2 `mta-sts-f2`: coverage, and nothing else. The claim is dated inside the bound
  and the evidence is inside it too; the CNAME conjunct holds and the only read of
  the content is at the namespace root, which cannot speak to the subject path.
  `cannot_determine` for that reason alone.
- F4 `unprovenanced-f4`: provenance, and nothing else. The claim is inside the
  bound, so the only reason the content conjunct is unsettled is that E9 carries no
  instrument, no time, no collector and no raw record.
- F7 `mta-sts-f7`: `synthetic`, both continuity bases, each judged alone. The three
  claims are isolated by date, because the evidence set is one and the verdict is per
  predicate. C1 is dated 2026-10-24T05:41 and answered by an archive capture the same
  day: an archive is a moment and the tolerance around it, so `unsupported` on
  `temporal_basis: archive`. C2 is dated 2026-09-25 and bracketed only by captures on
  the 20th and the 30th: two moments are not a period, both captures sit neutral in
  `evidence_considered`, and it is `cannot_determine` with the period evidence named.
  C3 is dated 2026-11-15T06:00 and covered by a monitoring record from the 10th to the
  20th whose checks bracket the claim 12 hours apart: `unsupported` on
  `proven_continuity`, and the gap around the claim is printed on the verdict. The
  record's own 72-hour gap at its start does not reach the claim and does not count.
  Each basis is checked not to reach the other two claims. It proves the mechanics and
  claims no real record.
- F6 `mta-sts-f6`: the refutation case, and the one that stops an engine that
  never says `unsupported`. The same claim, dated 2026-12-26T10:00:00Z, five
  minutes from the reads, so it falls inside the bound. Expected `unsupported as
  of 2026-12-26` on `direct_observation`, with the two reads of the 200 named and
  the conjunction mixed: the CNAME conjunct holds and the content conjunct is
  contradicted.
- F3 `licence-f3`: every claim outside the rule set. Refused by name, exit 4.
- F4 `unprovenanced-f4`: one item with no provenance. Refused, claim degrades, 0.
- F5 `mixed-f5`: one claim answered and one refused, the answered one undated.
  Exit 4, and the report writes the date it used.

Both directions are caught. An engine that answers `cannot_determine` to
everything fails F0, F5, F6 and F7; one that answers `supported` to everything
fails F1, F2 and F4.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "tests" / "fixtures" / "cases"

SCHEMA = "blackbox.evidence_case.v1"
VERDICT_TEXT = re.compile(r"^(supported|unsupported|cannot_determine) as of \d{4}-\d{2}-\d{2}$")
BASES = {"direct_observation", "content_date", "archive", "proven_continuity"}

EXIT_BY_FIXTURE = {
    "dangling-f0": 0,
    "mta-sts-f1": 0,
    "mta-sts-f2": 0,
    "licence-f3": 4,
    "unprovenanced-f4": 0,
    "mixed-f5": 4,
    "mta-sts-f6": 0,
    "mta-sts-f7": 0,
}

INSIDE = "2026-12-26T10:00:00Z"

CLAIM_DATE = "2026-10-24T05:41:29Z"


def run_case(path: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "blackbox", "case", str(path), "--json"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


def report_for(name: str) -> dict:
    proc = run_case(CASES / name)
    expected = EXIT_BY_FIXTURE[name]
    assert proc.returncode == expected, (
        f"{name}: expected exit {expected} from `blackbox case <dir> --json`, got "
        f"{proc.returncode}.\n--- stdout ---\n{proc.stdout[-1500:]}"
        f"\n--- stderr ---\n{proc.stderr[-1500:]}"
    )
    assert "Files:" not in proc.stdout and "Evidence items:" not in proc.stdout, (
        f"{name}: the case path produced a source scan instead of a verdict; the "
        "command is explicit and may not fall back"
    )
    return json.loads(proc.stdout)


def verdicts(report: dict) -> dict[str, dict]:
    return {row["claim_id"]: row for row in report.get("verdicts") or []}


def refusals(report: dict) -> list[dict]:
    return list(report.get("refusals") or [])


def notes(row: dict) -> dict[str, dict]:
    return {item["evidence_id"]: item for item in row["evidence_notes"]}


# --- F0: the positive control ---------------------------------------------


def test_f0_answers_two_claims_and_both_are_supported():
    rows = verdicts(report_for("dangling-f0"))
    assert set(rows) == {"C1", "C2"}
    assert rows["C1"]["verdict"] == "supported", rows["C1"]
    assert rows["C2"]["verdict"] == "supported", rows["C2"]
    assert {"E1", "E2"} <= set(rows["C1"]["evidence_for"])
    assert "E3" in rows["C2"]["evidence_for"]
    assert rows["C1"]["evidence_against"] == [] and rows["C2"]["evidence_against"] == []


def test_f0_is_supported_on_direct_observation_inside_the_window():
    rows = verdicts(report_for("dangling-f0"))
    for cid, expected in (("C1", "2026-12-20T09:00:00Z"), ("C2", "2026-12-20T09:05:00Z")):
        row = rows[cid]
        assert row["as_of"] == expected, (
            "inside the bound the verdict states the state at the observation time of "
            f"the evidence that decided it; expected {expected}, got {row['as_of']}"
        )
        assert row["date_assumed"] is False
        assert row["temporal_basis"] == "direct_observation", row["temporal_basis"]
        assert "at_observation" not in row, (
            f"{cid}: one claim, one verdict; the scope is a field, not a second block"
        )


def test_f0_states_the_assumption_it_makes_about_the_gap():
    rows = verdicts(report_for("dangling-f0"))
    for cid in ("C1", "C2"):
        assumptions = rows[cid]["assumptions"]
        assert assumptions, (
            f"{cid}: the claim is dated 12:00 and the verdict speaks at 09:00, so "
            "either the state is assumed unchanged or the verdict is stated at the "
            "observation. Silence is the hidden assumption the contract forbids"
        )
        joined = " ".join(assumptions)
        assert "observation time" in joined and rows[cid]["as_of"] in joined, joined


def test_f0_is_classified_synthetic_beside_its_verdict():
    report = report_for("dangling-f0")
    assert report["case"]["evidence_class"] == "synthetic", (
        "F0 proves the mechanics can emit supported; it does not prove the tool "
        "recognised a genuinely supported real case, and the report must say so"
    )
    for cid, row in verdicts(report).items():
        assert row["evidence_class"] == "synthetic", cid


# --- F1: the real case ----------------------------------------------------


def test_f1_all_three_are_cannot_determine_at_the_claim_date():
    rows = verdicts(report_for("mta-sts-f1"))
    assert set(rows) == {"C1", "C2", "C3"}
    for cid, row in rows.items():
        assert row["verdict"] == "cannot_determine", (cid, row["verdict"])
        assert row["as_of"] == CLAIM_DATE
        assert row["date_assumed"] is False
        assert row["temporal_basis"] == "none_covering", (cid, row["temporal_basis"])
        assert row["temporal_scope"]["direct_observation_within_bound"] is False
        assert row["verdict_text"] == "cannot_determine as of 2026-10-24", row["verdict_text"]


def test_f1_c1_nothing_settles_the_claim_at_its_own_date():
    row = verdicts(report_for("mta-sts-f1"))["C1"]
    assert row["evidence_for"] == [] and row["evidence_against"] == [], (
        "the evidence was read 63 days after the claim. The 2019 fields are content "
        "dates and not continuity, so they settle nothing about 24 October either. "
        f"for={row['evidence_for']} against={row['evidence_against']}"
    )
    states = {p["predicate"]: p["evidence_state"] for p in row["predicates"]}
    assert set(states.values()) == {"INSUFFICIENT_COVERAGE"}, states
    held = notes(row)
    assert held["E3"]["reason"] == "observed_outside_claim_date", held["E3"]
    assert held["E4"]["reason"] == "content_date_covers_content_not_service", held["E4"]


def test_f1_c1_records_the_observation_as_a_current_fact_and_no_second_verdict():
    row = verdicts(report_for("mta-sts-f1"))["C1"]
    assert "at_observation" not in row, (
        "one claim carries one verdict. The 200 read on 26 December is a current "
        "fact, not a verdict about 24 October"
    )
    assert "E2" in row["evidence_considered"]
    held = notes(row)
    assert held["E2"]["role"] == "neutral"
    assert held["E2"]["reason"] == "observed_outside_claim_date", held["E2"]


def test_f1_the_two_2019_fields_count_as_one_witness():
    row = verdicts(report_for("mta-sts-f1"))["C1"]
    witnesses = [
        w for w in row["witnesses"]
        if w["kind"] == "creation" and w["group_id"] == "mta_sts_policy_2019"
    ]
    assert len(witnesses) == 1, row["witnesses"]
    assert set(witnesses[0]["evidence_ids"]) == {"E3", "E4"}
    assert witnesses[0]["counts_as"] == 1, (
        "last-modified and the TXT id both come from the policy's creation, so they "
        "are one witness and may not corroborate each other"
    )


def test_f1_the_two_witnesses_answer_two_different_questions():
    row = verdicts(report_for("mta-sts-f1"))["C1"]
    by_kind = {w["kind"]: w for w in row["witnesses"]}
    assert set(by_kind) == {"creation", "response"}, row["witnesses"]
    assert by_kind["creation"]["question"] == "content_date", by_kind["creation"]
    assert by_kind["response"]["question"] == "target_serves_no_content", by_kind["response"]
    assert by_kind["creation"]["question"] != by_kind["response"]["question"], (
        "E3 sits in both groups: one witness about the 200, one about the 2019 date. "
        "A count that did not say which question it answered could be read as two "
        "confirmations of one thing"
    )


def test_f1_c1_names_the_measurement_that_would_settle_the_historical_claim():
    row = verdicts(report_for("mta-sts-f1"))["C1"]
    missing = row["missing_measurements"]
    assert {item["predicate"] for item in missing} == {
        "cname_points_at", "target_serves_no_content"
    }, missing
    joined = " ".join(item["measurement"] for item in missing)
    for word in ("mta-sts.txt", "2026-10-24"):
        assert word in joined, (word, joined)
    assert "archive" in joined or "passive DNS" in joined, (
        "the measurement that would settle a historical claim is one that reaches "
        f"that moment: an archived fetch or passive DNS. got {joined!r}"
    )


def test_f1_c2_is_unsettled_at_the_claim_date_and_the_owner_record_is_a_current_fact():
    row = verdicts(report_for("mta-sts-f1"))["C2"]
    assert row["verdict"] == "cannot_determine"
    assert row["evidence_against"] == [] and row["evidence_for"] == []
    held = notes(row)
    assert held["E7"]["reason"] == "observed_outside_claim_date", held["E7"]
    assert held["E8"]["reason"] == "not_decisive_for_this_predicate"
    assert held["E6"]["reason"] == "not_decisive_for_this_predicate"


def test_f1_c3_follows_its_parts():
    rows = verdicts(report_for("mta-sts-f1"))
    assert rows["C3"]["verdict"] == "cannot_determine"
    assert rows["C3"]["basis"] == "dependency"
    assert set(rows["C3"]["depends_on"]) == {"C1", "C2"}
    assert set(rows["C3"]["evidence_against"]) <= (
        set(rows["C1"]["evidence_against"]) | set(rows["C2"]["evidence_against"])
    ), "a composite may not introduce evidence its parts did not rest on"
    assert "at_observation" not in rows["C3"]


# --- F2: the negative control --------------------------------------------


def test_f2_is_unsettled_by_coverage_and_not_by_time():
    row = verdicts(report_for("mta-sts-f2"))["C1"]
    assert row["verdict"] == "cannot_determine", row
    assert row["as_of"] == "2026-12-26T09:52:00Z", row["as_of"]
    assert row["temporal_scope"]["direct_observation_within_bound"] is True, (
        "the claim is dated inside the bound, so time is not the reason; coverage is"
    )
    held = notes(row)
    assert held["E5"]["reason"] == "scope_does_not_cover_subject", held["E5"]
    assert "at_observation" not in row


def test_f2_names_the_measurement_that_is_missing():
    row = verdicts(report_for("mta-sts-f2"))["C1"]
    missing = row["missing_measurements"]
    assert {item["predicate"] for item in missing} == {"target_serves_no_content"}, missing
    joined = " ".join(item["measurement"] for item in missing)
    assert "mta-sts.txt" in joined, joined


def test_f2_evidence_state_is_not_observed():
    row = verdicts(report_for("mta-sts-f2"))["C1"]
    assert row["evidence_state"] == "NOT_OBSERVED", (
        "E5 measured the namespace root, so nothing was ever observed at the subject "
        f"path; that is NOT_OBSERVED, not a measured absence. got {row['evidence_state']!r}"
    )
    assert {"E1", "E5"} <= set(row["evidence_considered"])


# --- discrimination -------------------------------------------------------


def test_f0_and_f1_discriminate_in_both_directions():
    f0 = {cid: row["verdict"] for cid, row in verdicts(report_for("dangling-f0")).items()}
    f1 = {cid: row["verdict"] for cid, row in verdicts(report_for("mta-sts-f1")).items()}
    assert set(f0.values()) == {"supported"}, f0
    assert set(f1.values()) == {"cannot_determine"}, f1


def test_f1_and_f6_discriminate_on_the_bound():
    f1 = verdicts(report_for("mta-sts-f1"))["C1"]
    f6 = verdicts(report_for("mta-sts-f6"))["C1"]
    assert (f1["verdict"], f6["verdict"]) == ("cannot_determine", "unsupported"), (
        "the same kinds of measurement and the same predicates: F1's claim is 63 days "
        "outside the bound and F6's is five minutes inside it, and the verdicts must "
        "differ"
    )
    assert f1["temporal_scope"]["direct_observation_within_bound"] is False
    assert f6["temporal_scope"]["direct_observation_within_bound"] is True


# --- F6: the refutation, dated inside the bound --------------------------


def test_f6_refutes_a_claim_dated_inside_the_bound():
    row = verdicts(report_for("mta-sts-f6"))["C1"]
    assert row["verdict"] == "unsupported", row
    assert row["verdict_text"] == "unsupported as of 2026-12-26", row["verdict_text"]
    assert row["temporal_basis"] == "direct_observation"
    assert row["temporal_scope"]["direct_observation_within_bound"] is True
    assert set(row["evidence_against"]) == {"E2", "E3"}, (
        "both reads of the 200 are named; the claim is contradicted at the moment it "
        f"is about. against={row['evidence_against']}"
    )
    assert "E1" in row["evidence_for"], (
        "the CNAME read at 09:52 holds the first conjunct; the claim still fails on "
        "the second, which is the mixed conjunction"
    )
    states = {p["predicate"]: p["evidence_state"] for p in row["predicates"]}
    assert states == {
        "cname_points_at": "OBSERVED_EXECUTION",
        "target_serves_no_content": "OBSERVED_NOT_EXECUTED",
    }, states


def test_f6_counts_the_two_reads_of_one_response_as_one_witness():
    row = verdicts(report_for("mta-sts-f6"))["C1"]
    groups = [w for w in row["witnesses"] if w["kind"] == "response"]
    assert len(groups) == 1, row["witnesses"]
    assert set(groups[0]["evidence_ids"]) == {"E2", "E3"}
    assert groups[0]["question"] == "target_serves_no_content", groups[0]
    assert groups[0]["counts_as"] == 1, (
        "E2 and E3 are two reads of one response. Both are named in evidence_against, "
        "and they are still one witness, not two confirmations"
    )


def test_f6_names_the_bound_it_used():
    scope = verdicts(report_for("mta-sts-f6"))["C1"]["temporal_scope"]
    assert scope["bound_hours"] == 24
    assert scope["claim_date"] == "2026-12-26T10:00:00Z"
    assert scope["bound_reason"], "a bound without a reason is not checkable"


# --- F7: the archive basis, synthetic -----------------------------------


def test_f7_refutes_a_historical_claim_from_an_archive():
    report = report_for("mta-sts-f7")
    row = verdicts(report)["C1"]
    assert row["verdict"] == "unsupported", row
    assert row["temporal_basis"] == "archive", (
        "the claim is 63 days from the collection, and the capture at 12:00 is what "
        f"covers it; the basis on the verdict must say so. got {row['temporal_basis']!r}"
    )
    assert row["evidence_against"] == ["E1"], row["evidence_against"]
    assert row["temporal_scope"]["direct_observation_within_bound"] is False, (
        "the claim is outside the direct-observation bound; the archive is the reason "
        "it is answered anyway"
    )


def test_f7_two_captures_bracketing_a_date_are_not_a_proven_period():
    row = verdicts(report_for("mta-sts-f7"))["C2"]
    assert row["verdict"] == "cannot_determine", (
        "captures on 20 and 30 October prove the content was there on those two days. "
        "They do not prove it was served on the 26th, and they do not prove it was not "
        f"removed and restored between them. got {row['verdict']!r}"
    )
    assert row["temporal_basis"] == "none_covering"
    assert row["evidence_against"] == [] and row["evidence_for"] == []
    held = notes(row)
    assert held["E2"]["role"] == "neutral" and held["E3"]["role"] == "neutral"
    assert held["E2"]["reason"] == "observed_outside_claim_date"
    joined = " ".join(item["measurement"] for item in row["missing_measurements"])
    assert "recorded period" in joined, (
        "the measurement that would settle it is the period evidence, not another "
        f"capture. got {joined!r}"
    )


def test_f7_refutes_by_proven_continuity_where_a_record_covers_the_period():
    row = verdicts(report_for("mta-sts-f7"))["C3"]
    assert row["verdict"] == "unsupported", row
    assert row["temporal_basis"] == "proven_continuity", (
        "a monitoring history with recorded checks across the date is a period that is "
        f"recorded, which is what proven means. got {row['temporal_basis']!r}"
    )
    assert row["evidence_against"] == ["E4"], row["evidence_against"]


def test_f7_cannot_answer_outside_every_covering_item():
    row = verdicts(report_for("mta-sts-f7"))["C2"]
    assert row["verdict"] == "cannot_determine", row
    assert row["temporal_basis"] == "none_covering"
    assert row["evidence_against"] == [] and row["evidence_for"] == []
    assert row["missing_measurements"], "it must name the measurement that would settle it"


def test_f7_is_classified_synthetic_beside_its_verdict():
    report = report_for("mta-sts-f7")
    assert report["case"]["evidence_class"] == "synthetic"
    for cid, row in verdicts(report).items():
        assert row["evidence_class"] == "synthetic", cid


def test_f7_each_basis_reaches_only_its_own_claim():
    rows = verdicts(report_for("mta-sts-f7"))

    def note(row, identifier):
        return next((n for n in row["evidence_notes"] if n["evidence_id"] == identifier), None)

    assert rows["C1"]["evidence_against"] == ["E1"], rows["C1"]["evidence_against"]
    assert rows["C3"]["evidence_against"] == ["E4"], rows["C3"]["evidence_against"]
    assert not set(rows["C1"]["evidence_against"]) & set(rows["C3"]["evidence_against"]), (
        "the evidence set is one, so each claim has to be decided by its own item; two "
        "claims decided by the same item are not isolated"
    )
    for identifier, row, why in (
        ("E4", rows["C1"], "the monitoring record runs in November and cannot speak to an October claim"),
        ("E1", rows["C3"], "an archive capture in October cannot speak to a November claim"),
        ("E1", rows["C2"], "an archive capture in October cannot speak to a September claim"),
        ("E4", rows["C2"], "the monitoring record runs in November and cannot speak to a September claim"),
    ):
        found = note(row, identifier)
        assert found is not None, f"{identifier} must be considered for {row['claim_id']}"
        assert found["role"] == "neutral", (row["claim_id"], found)
        assert found["reason"] == "observed_outside_claim_date", (why, found)


def test_f7_prints_the_gap_around_the_claim():
    row = verdicts(report_for("mta-sts-f7"))["C3"]
    gaps = row["temporal_scope"]["continuity"]
    assert len(gaps) == 1, gaps
    gap = gaps[0]
    assert gap["evidence_id"] == "E4"
    assert gap["check_before"] == "2026-11-15T00:00:00Z", gap
    assert gap["check_after"] == "2026-11-15T12:00:00Z", gap
    assert gap["gap_hours"] == 12.0, (
        "the verdict prints the gap that contains the claim, not the record's general "
        f"cadence: the reader sees the number the verdict rested on. got {gap}"
    )
    assert gap["bound_hours"] == 24, gap
    proc = subprocess.run(
        [sys.executable, "-m", "blackbox", "case", str(CASES / "mta-sts-f7")],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stderr[-400:]
    assert "gap 12 h within the 24-hour bound" in proc.stdout, (
        f"the gap has to be printed for a reader too. got:\n{proc.stdout[-900:]}"
    )


def test_f7_the_predicate_row_and_the_gap_agree_on_the_edges():
    row = verdicts(report_for("mta-sts-f7"))["C3"]
    gap = row["temporal_scope"]["continuity"][0]
    pred = next(
        p for p in row["temporal_scope"]["predicates"]
        if p["predicate"] == "target_serves_no_content"
    )
    assert pred["observed_from"] == gap["check_before"], (
        "the predicate row reports the coverage the predicate actually got. The record "
        "starts on 2026-11-10 and the claim is dated the 15th, so a row reading the "
        f"record's start contradicts the gap the verdict rests on. got {pred}"
    )
    assert pred["observed_through"] == gap["check_after"], pred
    assert pred["observed_from"] == "2026-11-15T00:00:00Z", pred
    assert pred["observed_through"] == "2026-11-15T12:00:00Z", pred


def test_f7_the_gap_at_the_start_of_the_record_does_not_reach_the_claim():
    row = verdicts(report_for("mta-sts-f7"))["C3"]
    assert row["verdict"] == "unsupported", (
        "a record from the 10th to the 20th with a three-day gap at its start still "
        "covers a claim dated the 15th: the gap that matters is the one around the "
        f"claim. got {row['verdict']!r}"
    )
    assert row["temporal_scope"]["continuity"][0]["gap_hours"] == 12.0, (
        "the 72-hour gap at the start is not the gap the verdict rests on"
    )


def test_a_monitoring_gap_wider_than_the_bound_leaves_the_item_neutral(tmp_path: Path):
    _single_claim_case(tmp_path, [_item(
        temporal_basis="proven_continuity",
        covers_from="2026-10-20T00:00:00Z", covers_until="2026-10-28T00:00:00Z",
        checks=[{"at": "2026-10-20T00:00:00Z", "result": 200},
                {"at": "2026-10-28T00:00:00Z", "result": 200}],
    )])
    proc = run_case(tmp_path)
    assert proc.returncode == 0, proc.stdout[-800:] + proc.stderr[-800:]
    body = json.loads(proc.stdout)
    assert body["refusals"] == [], (
        "a genuine record whose gap is too wide is honest insufficiency, not an "
        f"overclaim, so it is neutral and not refused. refusals were {body['refusals']}"
    )
    row = body["verdicts"][0]
    assert row["verdict"] == "cannot_determine", row
    note = row["evidence_notes"][0]
    assert note["reason"] == "monitoring_gap_exceeds_bound", note
    assert note["gap_hours"] == 192.0 and note["bound_hours"] == 24, (
        f"the neutral note carries the number too. got {note}"
    )
    assert "E1" in row["evidence_considered"], row["evidence_considered"]


def test_a_record_that_declares_more_than_its_own_checks_support_is_refused(tmp_path: Path):
    _single_claim_case(tmp_path, [_item(
        temporal_basis="proven_continuity",
        covers_from="2026-10-20T00:00:00Z", covers_until="2026-10-28T00:00:00Z",
        checks=[{"at": "2026-10-20T00:00:00Z", "result": 200},
                {"at": "2026-10-26T00:00:00Z", "result": 200}],
    )])
    proc = run_case(tmp_path)
    assert proc.returncode == 0, proc.stdout[-800:] + proc.stderr[-800:]
    body = json.loads(proc.stdout)
    assert [row["refusal"] for row in body["refusals"]] == ["coverage_exceeds_basis"], (
        "a record that says it ran to the 28th while its own last check is the 26th is "
        f"the collector overclaiming. refusals were {body['refusals']}"
    )
    assert "its own checks run" in body["refusals"][0]["reason"], body["refusals"][0]


# --- F3 and F5: the refusal, alone and mixed -----------------------------


def test_f3_every_claim_refused_by_name_and_no_verdict():
    report = report_for("licence-f3")
    assert report["verdicts"] == [], "a refused claim has no verdict"
    assert [row["refusal"] for row in refusals(report)] == ["no_rule_for_claim_family"]
    assert refusals(report)[0]["claim_id"] == "C1"


def test_f5_mixed_case_answers_one_claim_refuses_the_other_and_exits_4():
    report = report_for("mixed-f5")
    rows = verdicts(report)
    assert set(rows) == {"C1"}
    assert rows["C1"]["verdict"] == "unsupported"
    assert [row["refusal"] for row in refusals(report)] == ["no_rule_for_claim_family"]
    assert refusals(report)[0]["claim_id"] == "C2"
    assert report["counts"] == {
        "claims": 2, "answered": 1, "refused": 1,
        "evidence_items": 3, "evidence_refused": 0,
    }, report["counts"]


def test_f5_undated_claim_writes_the_date_it_used():
    row = verdicts(report_for("mixed-f5"))["C1"]
    assert row["date_assumed"] is True
    assert row["as_of"] == "2026-12-26T09:55:00Z", (
        "a claim with no date is taken as of the case's assessed_at, which falls "
        "inside the bound of the reads, so the verdict speaks to the observation; "
        f"got {row['as_of']}"
    )
    assert row["verdict_text"] == "unsupported as of 2026-12-26", row["verdict_text"]
    assert row["temporal_basis"] == "direct_observation"


# --- F4: evidence refused inside an answered case ------------------------


def test_f4_evidence_without_provenance_is_refused_and_the_claim_degrades():
    report = report_for("unprovenanced-f4")
    row = verdicts(report)["C1"]
    assert row["verdict"] == "cannot_determine"
    assert row["evidence_refused"] == ["E9"]
    assert "E9" not in row["evidence_for"] + row["evidence_against"]
    assert any(
        item.get("evidence_id") == "E9" and item.get("refusal") == "evidence_without_provenance"
        for item in refusals(report)
    ), f"the unprovenanced item must be refused by name; refusals were {refusals(report)}"
    assert report["counts"]["evidence_refused"] == 1
    assert report["counts"]["refused"] == 0, "an evidence refusal is not a claim refusal"


# --- the arithmetic, the attribution, the rule set -----------------------


def test_exit_codes_hold_for_every_fixture():
    for name, expected in EXIT_BY_FIXTURE.items():
        proc = run_case(CASES / name)
        assert proc.returncode == expected, (
            f"{name}: expected exit {expected}, got {proc.returncode}"
        )


def test_counts_conserve_across_all_eight_fixtures():
    for name in EXIT_BY_FIXTURE:
        report = report_for(name)
        counts = report["counts"]
        assert counts["claims"] == counts["answered"] + counts["refused"], (
            f"{name}: every claim is answered or refused, never dropped; got {counts}"
        )
        assert counts["claims"] == len(verdicts(report)) + len(
            [row for row in refusals(report) if row.get("claim_id")]
        ), f"{name}: the counts disagree with the rows; got {counts}"
        assert counts["evidence_items"] == len(
            json.loads((CASES / name / "evidence.json").read_text())["evidence"]
        ), f"{name}: the evidence denominator must be the evidence read"


def test_every_verdict_names_its_rule_and_splits_its_evidence():
    for name in EXIT_BY_FIXTURE:
        for cid, row in verdicts(report_for(name)).items():
            assert row.get("rule_id"), f"{name}/{cid}: no rule named"
            for key in ("evidence_considered", "evidence_for", "evidence_against",
                        "evidence_refused", "temporal_basis", "temporal_scope",
                        "witnesses", "missing_measurements", "assumptions"):
                assert key in row, f"{name}/{cid}: {key} missing"
            scope = row["temporal_scope"]
            assert isinstance(scope["bound_hours"], int) and scope["bound_hours"] > 0
            assert scope["bound_reason"], f"{name}/{cid}: the bound has no reason"
            assert isinstance(scope["direct_observation_within_bound"], bool)
            assert scope["predicates"], f"{name}/{cid}: coverage is per predicate"
            for covered in scope["predicates"]:
                assert "predicate" in covered and "covering_items" in covered
            assert row["temporal_basis"] in BASES | {"none_covering"}, row["temporal_basis"]
            assert "evidence_ids" not in row, (
                f"{name}/{cid}: one flat list makes neutral evidence look decisive; "
                "the four lists replace it"
            )
            assert row["evidence_considered"], f"{name}/{cid}: no evidence considered"
            assert VERDICT_TEXT.match(row["verdict_text"]), row["verdict_text"]


def test_the_rule_set_hash_is_present_and_stable():
    hashes = set()
    for name in EXIT_BY_FIXTURE:
        report = report_for(name)
        assert report["case"]["rule_set"] == "evidence-cases@1"
        digest = report["case"]["rule_set_sha256"]
        assert re.fullmatch(r"[0-9a-f]{64}", digest), digest
        hashes.add(digest)
    assert len(hashes) == 1, "one rule set, one hash, across every case in the run"


# --- the guard: no silent fallback, and no coverage the basis cannot carry


def test_a_broken_case_exits_2_and_never_scans(tmp_path: Path):
    (tmp_path / "claims.json").write_text("{not json")
    (tmp_path / "evidence.json").write_text('{"evidence": []}')
    proc = run_case(tmp_path)
    assert proc.returncode == 2, proc.stdout[-800:] + proc.stderr[-800:]
    assert "Files:" not in proc.stdout and "Evidence items:" not in proc.stdout
    body = json.loads(proc.stdout)
    assert [row["refusal"] for row in body["refusals"]] == ["malformed_case"]


def test_a_case_that_is_also_a_source_tree_is_refused_as_ambiguous(tmp_path: Path):
    (tmp_path / "claims.json").write_text('{"case_id": "x", "assessed_at": "2026-12-26T00:00:00Z", "claims": []}')
    (tmp_path / "evidence.json").write_text('{"evidence": []}')
    (tmp_path / "module.py").write_text("print('hello')\n")
    proc = run_case(tmp_path)
    assert proc.returncode == 2, proc.stdout[-800:] + proc.stderr[-800:]
    body = json.loads(proc.stdout)
    assert [row["refusal"] for row in body["refusals"]] == ["ambiguous_input"]


def test_the_case_command_on_a_source_tree_is_refused_not_scanned(tmp_path: Path):
    (tmp_path / "module.py").write_text("print('hello')\n")
    proc = run_case(tmp_path)
    assert proc.returncode == 2, (
        "`blackbox case` on something that is not a case is refused by name; it may "
        f"not do something else. exit was {proc.returncode}"
    )
    assert "Files:" not in proc.stdout
    body = json.loads(proc.stdout)
    assert [row["refusal"] for row in body["refusals"]] == ["malformed_case"]


def _single_claim_case(path: Path, evidence: list[dict]) -> None:
    (path / "claims.json").write_text(json.dumps({
        "case_id": "tmp", "evidence_class": "measured", "assessed_at": "2026-12-26T11:00:00Z",
        "subject": {"kind": "host", "name": "mta-sts.hackerone.com"},
        "claims": [{
            "id": "C1", "text": "x", "family": "dns_target_state",
            "claimed_as_of": "2026-10-24T05:41:29Z",
            "asserts": {"all_of": [
                {"predicate": "cname_points_at", "target": "hacker0x01.github.io"}]},
        }],
    }))
    (path / "evidence.json").write_text(json.dumps({"evidence": evidence}))


def _item(**overrides) -> dict:
    row = {
        "id": "E1", "kind": "dns_record", "subject": "mta-sts.hackerone.com",
        "target": "mta-sts.hackerone.com IN CNAME", "scope": "exact",
        "observed": {"CNAME": "hacker0x01.github.io"},
        "instrument": "dig", "observed_at": "2026-12-26T09:52:00Z", "content_at": None,
        "temporal_basis": "direct_observation",
        "covers_from": "2026-12-26T09:52:00Z", "covers_until": "2026-12-26T09:52:00Z",
        "collected_by": "operator:nour", "raw": "dig output\n", "raw_sha256": "0" * 64,
    }
    row.update(overrides)
    return row


def test_an_item_may_not_claim_coverage_its_basis_does_not_permit(tmp_path: Path):
    _single_claim_case(tmp_path, [_item(
        temporal_basis="content_date", content_at="2019-04-12T03:55:33Z",
        covers_from="2019-04-12T03:55:33Z", covers_until="2026-12-26T09:52:00Z",
    )])
    proc = run_case(tmp_path)
    assert proc.returncode == 0, proc.stdout[-800:] + proc.stderr[-800:]
    body = json.loads(proc.stdout)
    assert [row["refusal"] for row in body["refusals"]] == ["coverage_exceeds_basis"], (
        "a content date is not continuity: an item may not stretch its coverage past "
        f"the date inside it. refusals were {body['refusals']}"
    )


def test_an_unknown_temporal_basis_is_refused_by_name(tmp_path: Path):
    _single_claim_case(tmp_path, [_item(temporal_basis="hearsay")])
    proc = run_case(tmp_path)
    assert proc.returncode == 0, proc.stdout[-800:] + proc.stderr[-800:]
    body = json.loads(proc.stdout)
    assert [row["refusal"] for row in body["refusals"]] == ["unknown_temporal_basis"]


def test_inferred_continuity_is_reserved_and_refused_until_the_policy_exists(tmp_path: Path):
    _single_claim_case(tmp_path, [_item(
        temporal_basis="inferred_continuity", covers_from="2026-10-20T00:00:00Z",
        covers_until="2026-10-30T00:00:00Z",
    )])
    proc = run_case(tmp_path)
    assert proc.returncode == 0, proc.stdout[-800:] + proc.stderr[-800:]
    body = json.loads(proc.stdout)
    assert [row["refusal"] for row in body["refusals"]] == [
        "inferred_continuity_not_admitted"
    ], (
        "a bracketing inference is not a recorded period. The word is reserved so the "
        "refusal has a name, and it is refused until the owner makes it policy"
    )
