"""The roster is a contract and a gate, and both are checkable before an agent exists.

The owner's acceptance conditions, in his words: a test fails if an executor moves without a
policy sentence, if a narrative writer emits a number that was not in its input, if a claim is
published without evidence, if a secret appears in any output, if the devtools package is
imported, or if any agent bypasses the gate for an external output - and every agent action is
recorded with its identity, its input hash, its output hash and its time.

Each of those is one test here, and `test_every_refusal_in_the_closed_set_is_raised_by_a_fixture`
holds the other direction: a refusal the roster can emit but no fixture raises is a rule nobody
can check, so it fails too.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from blackbox import roster
from blackbox.repo import render as render_mod

ROOT = Path(__file__).resolve().parents[1]
DOCUMENT = ROOT / "docs" / "AGENT-ROSTER.md"
MODULE = ROOT / "blackbox" / "roster.py"
SECRET = "s3cr3t-value-that-must-not-print"


def _scope(**overrides) -> roster.Scope:
    fields = dict(
        id="scope-1",
        program_file="program.py",
        handles=("handle-1",),
        policy={"1": "read the tree, change nothing"},
    )
    fields.update(overrides)
    return roster.Scope(**fields)


def _permission(gate: roster.Gate, role_key: str = "planner", scope_id: str = "scope-1",
                agent: str = "", session=None) -> roster.Permission:
    issued = session or gate.open_session("owner")
    return roster.Permission(role=role_key, scope_id=scope_id, granted_by="owner",
                             handle="handle-1", agent=agent, session=issued.id)


def _entered(gate: roster.Gate, role_key: str = "executor", **overrides):
    """One entrance with everything it needs, so a fixture refuses for its own reason."""

    fields = dict(
        role_key=role_key,
        permission=_permission(gate, role_key, agent=overrides.get("agent_id", "")),
        scope=_scope(),
        step="1",
        policy_sentence="read the tree, change nothing",
        input_identity="input-1",
        agent_id="",
    )
    fields.update(overrides)
    return gate.enter(**fields)


def _gate(**kwargs) -> roster.Gate:
    return roster.Gate(secrets=[SECRET], **kwargs)


def _stamp(gate: roster.Gate, role_key: str = "planner", step: str = "1") -> roster.Stamp:
    if gate.plan() is None:
        gate.seal_plan([str(step)])
    return gate.enter(
        role_key=role_key,
        permission=_permission(gate, role_key, agent="agent-1"),
        scope=_scope(),
        step=step,
        policy_sentence="read the tree, change nothing",
        input_identity="input-1",
        input_payload={"tree": "abc"},
        agent_id="agent-1",
    )


def _pack(*items: roster.Evidence) -> roster.EvidencePack:
    return roster.EvidencePack(items=tuple(items))


def _fact(item_id: str = "e1", value: str = "12") -> roster.Evidence:
    return roster.Evidence(id=item_id, kind=roster.ENGINE_FACT, step="1", value=value)


# --------------------------------------------------------------------------
# The roster is the owner's table, and the document says the same thing
# --------------------------------------------------------------------------


def test_the_roster_carries_the_ten_roles_in_the_owners_words() -> None:
    assert len(roster.ROLES) == 10
    assert len(roster.ROLE_KEYS) == len(set(roster.ROLE_KEYS)) == 10
    for role in roster.ROLES:
        assert role.owns.strip(), role.key
        assert role.may_not, role.key
        assert all(entry.strip() for entry in role.may_not), role.key
        assert role.emits.strip(), role.key
        assert role.name_ar.strip(), role.key


def test_the_role_table_is_the_one_the_other_repository_pins() -> None:
    """A role edited in one repository must fail here, not drift into two contracts."""

    assert roster.role_table_digest() == roster.ROLE_TABLE_SHA256
    assert len(roster.ROLE_TABLE_SHA256) == 64
    assert roster.ROLE_TABLE_SHA256 == roster.ROLE_TABLE_SHA256.lower()


def test_the_document_and_the_module_name_the_same_roles() -> None:
    """A contract in one place and a table in another drift; this holds them together."""

    assert DOCUMENT.exists(), "docs/AGENT-ROSTER.md is where the product's contracts live"
    text = DOCUMENT.read_text(encoding="utf-8")
    for role in roster.ROLES:
        assert role.name in text, role.name
        assert role.name_ar in text, role.name_ar
        assert role.key in text, role.key


def test_the_roster_says_it_is_not_wired_to_a_model() -> None:
    text = DOCUMENT.read_text(encoding="utf-8")
    for sentence in (
        "off by default",
        "outside the measurement path",
        "local model or no model",
    ):
        assert sentence in text, sentence


# --------------------------------------------------------------------------
# Entering: permission, scope, policy sentence, input identity
# --------------------------------------------------------------------------


def test_an_executor_without_a_policy_sentence_never_reaches_the_engine() -> None:
    ran: list[str] = []
    gate = _gate()
    agent = roster.Agent(gate, "executor", "agent-x")

    with pytest.raises(roster.RosterRefusal) as refused:
        agent.act(
            permission=_permission(gate, "executor", agent="agent-x"),
            scope=_scope(),
            step="1",
            policy_sentence="",
            input_identity="input-1",
            engine=lambda: ran.append("ran"),
        )

    assert refused.value.code == roster.POLICY_SENTENCE_MISSING
    assert ran == [], "the step ran although the gate refused at the door"


def test_a_policy_sentence_the_scope_does_not_carry_is_refused() -> None:
    with pytest.raises(roster.RosterRefusal) as refused:
        _entered(_gate(), policy_sentence="delete everything")
    assert refused.value.code == roster.POLICY_SENTENCE_NOT_IN_SCOPE


def test_no_permission_is_a_named_refusal() -> None:
    with pytest.raises(roster.RosterRefusal) as refused:
        _entered(_gate(), permission=None)
    assert refused.value.code == roster.PERMISSION_MISSING


def test_a_permission_for_another_role_is_refused() -> None:
    gate = _gate()
    with pytest.raises(roster.RosterRefusal) as refused:
        _entered(gate, permission=_permission(gate, "planner"))
    assert refused.value.code == roster.PERMISSION_NOT_FOR_THIS_ROLE


def test_a_permission_for_another_scope_is_refused() -> None:
    gate = _gate()
    with pytest.raises(roster.RosterRefusal) as refused:
        _entered(gate, permission=_permission(gate, "executor", scope_id="scope-2"))
    assert refused.value.code == roster.PERMISSION_SCOPE_MISMATCH


def test_no_scope_is_a_named_refusal() -> None:
    with pytest.raises(roster.RosterRefusal) as refused:
        _entered(_gate(), scope=None)
    assert refused.value.code == roster.SCOPE_MISSING


def test_an_input_without_an_identity_is_refused() -> None:
    with pytest.raises(roster.RosterRefusal) as refused:
        _entered(_gate(), input_identity="")
    assert refused.value.code == roster.INPUT_IDENTITY_MISSING


def test_a_role_outside_the_roster_is_refused() -> None:
    with pytest.raises(roster.RosterRefusal) as refused:
        roster.role("chief_of_staff")
    assert refused.value.code == roster.ROLE_UNKNOWN


# --------------------------------------------------------------------------
# Leaving: numbers, evidence, verdicts, secrets
# --------------------------------------------------------------------------


def test_a_narrative_writer_emits_a_number_that_was_not_in_its_input() -> None:
    gate = _gate()
    gate.register_facts("1", ["12"])
    stamp = _stamp(gate, "narrative_writer")
    output = roster.Output(
        kind="narrative",
        text="The scan found 47 findings.",
        sentences=(roster.Sentence("The scan found 47 findings.", ("e1",)),),
        evidence=_pack(_fact("e1", "12")),
    )
    with pytest.raises(roster.RosterRefusal) as refused:
        gate.leave(stamp=stamp, role_key="narrative_writer", output=output)
    assert refused.value.code == roster.NUMBER_NOT_FROM_THE_ENGINE
    assert "47" in refused.value.detail, "the refusal names the number it refused"


def test_the_same_sentence_passes_once_the_engine_registered_the_number() -> None:
    gate = _gate()
    gate.register_facts("1", ["12", "47"])
    stamp = _stamp(gate, "narrative_writer")
    output = roster.Output(
        kind="narrative",
        text="The scan found 47 findings and 12 are new.",
        sentences=(roster.Sentence("The scan found 47 findings and 12 are new.", ("e1",)),),
        evidence=_pack(_fact("e1", "47")),
    )
    assert gate.leave(stamp=stamp, role_key="narrative_writer", output=output).output_hash


def test_a_claim_published_without_evidence_is_refused() -> None:
    gate = _gate()
    stamp = _stamp(gate, "claim_builder")
    output = roster.Output(
        kind="claim",
        text="the finding is reachable",
        claims=(roster.Claim(id="c1", text="the finding is reachable", verdict=roster.SUPPORTED),),
    )
    with pytest.raises(roster.RosterRefusal) as refused:
        gate.leave(stamp=stamp, role_key="claim_builder", output=output)
    assert refused.value.code == roster.CLAIM_WITHOUT_EVIDENCE


def test_a_verdict_outside_the_three_states_is_refused() -> None:
    gate = _gate()
    stamp = _stamp(gate, "claim_builder")
    output = roster.Output(
        kind="claim",
        text="probably reachable",
        claims=(roster.Claim(id="c1", text="probably", verdict="PROBABLY", evidence=("e1",)),),
        evidence=_pack(_fact()),
    )
    with pytest.raises(roster.RosterRefusal) as refused:
        gate.leave(stamp=stamp, role_key="claim_builder", output=output)
    assert refused.value.code == roster.VERDICT_UNKNOWN_STATE


def test_an_unknown_claim_counted_as_a_success_is_refused() -> None:
    gate = _gate()
    stamp = _stamp(gate, "claim_builder")
    output = roster.Output(
        kind="claim",
        text="UNKNOWN",
        claims=(
            roster.Claim(
                id="c1",
                text="reachability",
                verdict=roster.UNKNOWN,
                evidence=("e1",),
                counted_as_success=True,
            ),
        ),
        evidence=_pack(_fact()),
    )
    with pytest.raises(roster.RosterRefusal) as refused:
        gate.leave(stamp=stamp, role_key="claim_builder", output=output)
    assert refused.value.code == roster.UNKNOWN_TURNED_INTO_SUCCESS


def test_an_unknown_claim_must_stay_visible_in_the_output() -> None:
    gate = _gate()
    stamp = _stamp(gate, "claim_builder")
    hidden = roster.Output(
        kind="claim",
        text="the finding is reachable",
        claims=(roster.Claim(id="c1", text="reachability", verdict=roster.UNKNOWN, evidence=("e1",)),),
        evidence=_pack(_fact()),
    )
    with pytest.raises(roster.RosterRefusal) as refused:
        gate.leave(stamp=stamp, role_key="claim_builder", output=hidden)
    assert refused.value.code == roster.UNKNOWN_HIDDEN

    claims = hidden.claims
    visible = roster.Output(kind="claim", text=roster.state_summary(claims), claims=claims, evidence=_pack(_fact()))
    assert "c1: UNKNOWN" in roster.state_summary(claims)
    assert gate.leave(stamp=stamp, role_key="claim_builder", output=visible).output_hash


def test_a_claim_citing_evidence_outside_the_pack_is_refused() -> None:
    gate = _gate()
    stamp = _stamp(gate, "claim_builder")
    output = roster.Output(
        kind="claim",
        text="reachable",
        claims=(roster.Claim(id="c1", text="reachable", verdict=roster.SUPPORTED, evidence=("e9",)),),
        evidence=_pack(_fact()),
    )
    with pytest.raises(roster.RosterRefusal) as refused:
        gate.leave(stamp=stamp, role_key="claim_builder", output=output)
    assert refused.value.code == roster.EVIDENCE_NOT_IN_PACK


def test_model_prose_is_never_evidence() -> None:
    gate = _gate()
    stamp = _stamp(gate, "claim_builder")
    prose = roster.Evidence(id="e1", kind="model_prose", step="1", value="the model said so")
    output = roster.Output(
        kind="claim",
        text="reachable",
        claims=(roster.Claim(id="c1", text="reachable", verdict=roster.SUPPORTED, evidence=("e1",)),),
        evidence=_pack(prose),
    )
    with pytest.raises(roster.RosterRefusal) as refused:
        gate.leave(stamp=stamp, role_key="claim_builder", output=output)
    assert refused.value.code == roster.MODEL_PROSE_IS_NOT_EVIDENCE


def test_a_narrative_sentence_without_evidence_is_refused() -> None:
    gate = _gate()
    gate.register_facts("1", ["12"])
    stamp = _stamp(gate, "narrative_writer")
    output = roster.Output(
        kind="narrative",
        text="There are 12 findings. This one matters most.",
        sentences=(
            roster.Sentence("There are 12 findings.", ("e1",)),
            roster.Sentence("This one matters most.", ()),
        ),
        evidence=_pack(_fact()),
    )
    with pytest.raises(roster.RosterRefusal) as refused:
        gate.leave(stamp=stamp, role_key="narrative_writer", output=output)
    assert refused.value.code == roster.SENTENCE_WITHOUT_EVIDENCE


def test_a_secret_in_any_output_is_refused_without_repeating_it() -> None:
    gate = _gate()
    gate.register_facts("1", ["12"])
    stamp = _stamp(gate, "narrative_writer")
    output = roster.Output(
        kind="narrative",
        text=f"the token is {SECRET}",
        sentences=(roster.Sentence(f"the token is {SECRET}", ("e1",)),),
        evidence=_pack(_fact()),
    )
    with pytest.raises(roster.RosterRefusal) as refused:
        gate.leave(stamp=stamp, role_key="narrative_writer", output=output)
    assert refused.value.code == roster.SECRET_IN_OUTPUT
    assert SECRET not in str(refused.value), "the refusal repeated the secret it refused"


# --------------------------------------------------------------------------
# The two roles whose "may not" is a mechanism: the proposer and the applier
# --------------------------------------------------------------------------


def test_a_proposal_carries_a_kind_and_never_replacement_text() -> None:
    gate = _gate()
    stamp = _stamp(gate, "remediation_proposer")
    text_proposal = roster.Output(kind="proposal", text="p1", replacement_kind="password = 'hunter2'")
    with pytest.raises(roster.RosterRefusal) as refused:
        gate.leave(stamp=stamp, role_key="remediation_proposer", output=text_proposal)
    assert refused.value.code == roster.REPLACEMENT_NOT_A_KIND

    for kind in render_mod.KINDS:
        allowed = roster.Output(kind="proposal", text="p1", replacement_kind=kind)
        assert gate.leave(stamp=stamp, role_key="remediation_proposer", output=allowed).output_hash


def test_an_apply_needs_a_verification_bound_to_the_identity() -> None:
    gate = _gate()
    stamp = _stamp(gate, "applier")

    unbound = roster.Output(kind="result", text="applied", proposal_identity="proposal-1")
    with pytest.raises(roster.RosterRefusal) as refused:
        gate.leave(stamp=stamp, role_key="applier", output=unbound)
    assert refused.value.code == roster.APPLY_WITHOUT_BOUND_VERIFICATION

    other = roster.Output(
        kind="result",
        text="applied",
        proposal_identity="proposal-1",
        verification=roster.Verification(proposal_identity="proposal-2", verdict=roster.SUPPORTED),
    )
    with pytest.raises(roster.RosterRefusal) as refused:
        gate.leave(stamp=stamp, role_key="applier", output=other)
    assert refused.value.code == roster.APPLY_WITHOUT_BOUND_VERIFICATION

    _proposal(gate, identity="proposal-1", agent_id="agent-proposer")
    bound = roster.Output(
        kind="result",
        text="applied",
        proposal_identity="proposal-1",
        verification=roster.Verification(proposal_identity="proposal-1", verdict=roster.SUPPORTED),
    )
    assert gate.leave(stamp=stamp, role_key="applier", output=bound).output_hash


# --------------------------------------------------------------------------
# No agent talks outside without the stamp, and there is no second road
# --------------------------------------------------------------------------


def _proposal(gate: roster.Gate, *, identity: str = "p1", agent_id: str = "agent-proposer") -> roster.Stamped:
    if gate.plan() is None:
        gate.seal_plan(["1"])
    stamp = gate.enter(
        role_key="remediation_proposer",
        permission=_permission(gate, "remediation_proposer", agent=agent_id),
        scope=_scope(),
        step="1",
        policy_sentence="read the tree, change nothing",
        input_identity="input-proposal",
        agent_id=agent_id,
    )
    output = roster.Output(
        kind="proposal",
        text="proposal",
        proposal_identity=identity,
        replacement_kind=render_mod.REDACT_PLACEHOLDER,
    )
    return gate.leave(stamp=stamp, role_key="remediation_proposer", output=output, agent_id=agent_id)


def _apply(gate: roster.Gate, *, identity: str = "p1", agent_id: str = "agent-applier") -> roster.Stamped:
    if gate.plan() is None:
        gate.seal_plan(["1"])
    stamp = gate.enter(
        role_key="applier",
        permission=_permission(gate, "applier", agent=agent_id),
        scope=_scope(),
        step="1",
        policy_sentence="read the tree, change nothing",
        input_identity="input-apply",
        agent_id=agent_id,
    )
    output = roster.Output(
        kind="result",
        text="applied",
        proposal_identity=identity,
        verification=roster.Verification(proposal_identity=identity, verdict=roster.SUPPORTED),
    )
    return gate.leave(stamp=stamp, role_key="applier", output=output, agent_id=agent_id)


def _narrative(gate: roster.Gate, *, external: bool = True) -> roster.Stamped:
    gate.register_facts("1", ["12"])
    stamp = _stamp(gate, "narrative_writer")
    output = roster.Output(
        kind="narrative",
        text="There are 12 findings.",
        sentences=(roster.Sentence("There are 12 findings.", ("e1",)),),
        evidence=_pack(_fact()),
        external=external,
    )
    return gate.leave(stamp=stamp, role_key="narrative_writer", output=output, agent_id="agent-1")


def test_an_external_output_without_a_stamp_is_refused() -> None:
    gate = _gate()
    with pytest.raises(roster.RosterRefusal) as refused:
        gate.publish(stamped=None, audience="owner")
    assert refused.value.code == roster.EXTERNAL_OUTPUT_WITHOUT_STAMP


def test_a_hand_made_stamp_is_refused() -> None:
    gate = _gate()
    hand_made = roster.Stamp(
        id="not-from-this-gate",
        role="narrative_writer",
        step="1",
        scope_digest="d",
        policy_sentence="read the tree, change nothing",
        input_identity="input-1",
        input_hash="h",
        at="now",
    )
    with pytest.raises(roster.RosterRefusal) as refused:
        gate.leave(stamp=hand_made, role_key="narrative_writer", output=roster.Output(kind="narrative", text="x"))
    assert refused.value.code == roster.STAMP_NOT_ISSUED


def test_a_stamp_issued_to_another_agent_is_refused() -> None:
    gate = _gate()
    stamp = _stamp(gate, "planner")
    with pytest.raises(roster.RosterRefusal) as refused:
        gate.leave(stamp=stamp, role_key="executor", output=roster.Output(kind="trace", text="x"))
    assert refused.value.code == roster.STAMP_NOT_THIS_AGENTS


def test_an_agent_cannot_emit_another_roles_output() -> None:
    gate = _gate()
    stamp = _stamp(gate, "executor")
    with pytest.raises(roster.RosterRefusal) as refused:
        gate.leave(stamp=stamp, role_key="executor", output=roster.Output(kind="narrative", text="x"))
    assert refused.value.code == roster.OUTPUT_NOT_THIS_ROLES


def test_an_agent_has_no_road_out_of_the_roster() -> None:
    agent = roster.Agent(_gate(), "narrative_writer", "agent-1")
    for name in ("publish", "send", "post", "write", "emit_external"):
        assert not hasattr(agent, name), f"an agent gained a way out: {name}"


def test_a_stamp_does_not_cover_bytes_that_changed_after_it() -> None:
    gate = _gate()
    stamped = _narrative(gate)
    tampered = roster.Stamped(
        output=roster.Output(kind="narrative", text="There are 12 findings. And 99 more.", external=True),
        output_hash=stamped.output_hash,
        stamp=stamped.stamp,
    )
    with pytest.raises(roster.RosterRefusal) as refused:
        gate.publish(stamped=tampered, audience="owner")
    assert refused.value.code == roster.STAMP_DOES_NOT_MATCH_OUTPUT


def test_an_internal_artefact_is_not_published_externally() -> None:
    gate = _gate()
    stamped = _narrative(gate, external=False)
    with pytest.raises(roster.RosterRefusal) as refused:
        gate.publish(stamped=stamped, audience="owner")
    assert refused.value.code == roster.EXTERNAL_OUTPUT_WITHOUT_STAMP


# --------------------------------------------------------------------------
# Every action recorded, and the record is append-only
# --------------------------------------------------------------------------


def test_every_action_is_recorded_with_identity_hashes_and_time() -> None:
    gate = _gate()
    stamped = _narrative(gate)
    gate.publish(stamped=stamped, audience="owner")

    outcomes = [record.outcome for record in gate.records]
    assert outcomes == ["entered", "stamped", "published"]
    for record in gate.records:
        assert record.role == "narrative_writer"
        assert record.agent_id == "agent-1"
        assert record.step == "1"
        assert len(record.input_hash) == 64
        assert record.at.endswith("+00:00")
    assert gate.records[1].output_hash == stamped.output_hash
    assert gate.records[0].output_hash == "", "an entrance has no output yet"


def test_a_refusal_is_recorded_too() -> None:
    gate = _gate()
    with pytest.raises(roster.RosterRefusal):
        gate.enter(
            role_key="executor",
            permission=_permission(gate, "executor", agent="agent-x"),
            scope=_scope(),
            step="1",
            policy_sentence="",
            input_identity="input-1",
            agent_id="agent-x",
        )
    assert gate.records[-1].outcome == "refused"
    assert gate.records[-1].code == roster.POLICY_SENTENCE_MISSING
    assert gate.records[-1].agent_id == "agent-x"


def test_the_record_cannot_be_rewritten() -> None:
    gate = _gate()
    _narrative(gate)
    with pytest.raises(roster.RosterRefusal) as refused:
        gate.rewrite(0, outcome="entered")
    assert refused.value.code == roster.RECORD_IS_APPEND_ONLY
    assert not hasattr(gate, "delete")


# --------------------------------------------------------------------------
# The agents that exist, onto the roles that exist
# --------------------------------------------------------------------------


def _eighteen() -> list[roster.AgentCard]:
    """Eighteen agents: one per role, eight with no role yet, three stopped."""

    cards = [roster.AgentCard(id=f"agent-{index}", role=key) for index, key in enumerate(roster.ROLE_KEYS)]
    # Eight with no role yet. Three of those eight are stopped with open work, and
    # they stay unassigned: being stopped is not a role, and neither is being free.
    cards += [
        roster.AgentCard(
            id=f"agent-u{index}",
            status=roster.STOPPED_WITH_OPEN_WORK if index < 3 else roster.ACTIVE,
        )
        for index in range(8)
    ]
    return cards


def test_the_unassigned_stay_unassigned_and_the_count_is_reported() -> None:
    distribution = roster.distribute(_eighteen())
    counts = distribution.counts()

    assert counts["agents"] == 18
    assert counts["unassigned"] == 8
    assert counts["stopped_with_open_work"] == 3
    assert len(distribution.unassigned()) == 8
    for key in roster.ROLE_KEYS:
        assert counts[key] == 1, key
    assert sum(counts[key] for key in roster.ROLE_KEYS) + counts["unassigned"] == 18


def test_a_stopped_agent_with_open_work_is_not_moved_silently() -> None:
    cards = [
        roster.AgentCard(id="agent-s1", role="executor", status=roster.STOPPED_WITH_OPEN_WORK),
    ]
    with pytest.raises(roster.RosterRefusal) as refused:
        roster.distribute(cards)
    assert refused.value.code == roster.STOPPED_AGENT_MOVED_SILENTLY

    acknowledged = [
        roster.AgentCard(
            id="agent-s1",
            role="executor",
            status=roster.STOPPED_WITH_OPEN_WORK,
            acknowledged_by="incident-7",
        )
    ]
    assert roster.distribute(acknowledged).by_role()["executor"] == ("agent-s1",)


def test_an_agent_with_no_role_is_never_given_one() -> None:
    distribution = roster.distribute([roster.AgentCard(id="agent-1")])
    assert distribution.unassigned() == ("agent-1",)
    assert all(ids == () for ids in distribution.by_role().values())


def test_a_duplicate_identity_a_strange_status_and_a_made_up_role_are_refused() -> None:
    with pytest.raises(roster.RosterRefusal) as duplicate:
        roster.distribute([roster.AgentCard(id="a"), roster.AgentCard(id="a")])
    assert duplicate.value.code == roster.AGENT_DUPLICATE

    with pytest.raises(roster.RosterRefusal) as status:
        roster.distribute([roster.AgentCard(id="a", status="paused")])
    assert status.value.code == roster.STATUS_UNKNOWN

    with pytest.raises(roster.RosterRefusal) as made_up:
        roster.distribute([roster.AgentCard(id="a", role="chief_of_staff")])
    assert made_up.value.code == roster.ROLE_UNKNOWN


# --------------------------------------------------------------------------
# The closed set: a refusal nobody can raise is a rule nobody can check
# --------------------------------------------------------------------------


def _refuse(code: str, action) -> None:
    with pytest.raises(roster.RosterRefusal) as refused:
        action()
    assert refused.value.code == code, f"{code} fixture raised {refused.value.code}"


def _leave_with(role_key: str, output: roster.Output) -> None:
    """One gate, one stamp, one exit - so a fixture refuses for the reason it names."""

    gate = _gate()
    gate.leave(stamp=_stamp(gate, role_key), role_key=role_key, output=output)


def _hand_made_stamp() -> roster.Stamp:
    """A stamp with the right fields and no gate behind it: not issued, not accepted."""

    return roster.Stamp(
        id="not-from-this-gate",
        role="planner",
        step="1",
        scope_digest="d",
        policy_sentence="read the tree, change nothing",
        input_identity="input-1",
        input_hash="h",
        at="now",
    )


def _stamp_other_role():
    gate = _gate()
    return gate.leave(stamp=_stamp(gate, "planner"), role_key="executor", output=roster.Output(kind="trace"))


def _tampered_publication():
    gate = _gate()
    stamped = _narrative(gate)
    changed = roster.Output(kind="narrative", text="changed after the stamp", external=True)
    return gate.publish(
        stamped=roster.Stamped(output=changed, output_hash=stamped.output_hash, stamp=stamped.stamp),
        audience="owner",
    )


def _self_granted():
    gate = _gate()
    session = gate.open_session("agent-x")
    return _entered(gate, permission=_permission(gate, "executor", agent="agent-x",
                                                 session=session), agent_id="agent-x")


def _grant_from_a_string():
    gate = _gate()
    declared = roster.Permission(role="executor", scope_id="scope-1", granted_by="owner",
                                 handle="handle-1", agent="agent-x", session="owner")
    return _entered(gate, permission=declared, agent_id="agent-x")


def _permission_for_another_agent():
    gate = _gate()
    return _entered(gate, permission=_permission(gate, "executor", agent="agent-y"),
                    agent_id="agent-x")


def _entered_before_the_plan():
    return _entered(_gate())


def _outside_the_plan():
    gate = _gate()
    gate.seal_plan(["other"])
    return _entered(gate)


def _missing_entrance():
    gate = _gate()
    gate.seal_plan(["1", "2"])
    _entered(gate)
    return gate.verify_record()


def _anchored_truncation():
    gate = _gate()
    gate.seal_plan(["1"])
    _narrative(gate)
    anchor = gate.anchor()
    del gate._records[-1]
    return gate.verify_record(anchor=anchor)


def _publish_judged_claim(verifier: str = "", state: str = roster.SUPPORTED,
                          gap: str = "", claim_id: str = "c1", with_claim: bool = True):
    gate = _gate()
    gate.seal_plan(["1"])
    gate.register_facts("1", [])
    stamp = _stamp(gate, "narrative_writer")
    pack = roster.Output(kind="narrative", evidence=_pack(_fact())).pack_hash()
    claim = roster.Claim(id=claim_id, text="The host is exposed.", verdict=state,
                         evidence=("e1",), gap=gap)
    verification = (None if not verifier else roster.Verification(
        proposal_identity="", verdict=state, claim_identity=claim_id,
        verifier=verifier, evidence_hash=pack))
    output = roster.Output(
        kind="narrative",
        text=("UNKNOWN: the control did not fire." if state == roster.UNKNOWN
              else "The host is exposed."),
        sentences=(roster.Sentence("The host is exposed.", ("e1",)),),
        claims=((claim,) if with_claim else ()),
        evidence=_pack(_fact()),
        verification=verification,
        external=True,
    )
    stamped = gate.leave(stamp=stamp, role_key="narrative_writer", output=output,
                         agent_id="agent-1")
    return gate.publish(stamped=stamped, audience="owner")


def test_a_grant_minted_by_the_agent_it_grants_is_refused() -> None:
    with pytest.raises(roster.RosterRefusal) as refused:
        _self_granted()
    assert refused.value.code == roster.SELF_GRANTED_PERMISSION
    gate = _gate()
    session = gate.open_session("agent-x")
    # The same agent under a second role is the same identity.
    with pytest.raises(roster.RosterRefusal) as second:
        _entered(gate, role_key="planner",
                 permission=_permission(gate, "planner", agent="agent-x", session=session),
                 agent_id="agent-x")
    assert second.value.code == roster.SELF_GRANTED_PERMISSION
    allowed = _permission(gate, "executor", agent="agent-x", session=gate.open_session("owner"))
    assert allowed.session and allowed.agent == "agent-x"


def test_a_grant_that_is_not_minted_by_a_session_is_refused() -> None:
    with pytest.raises(roster.RosterRefusal) as refused:
        _grant_from_a_string()
    assert refused.value.code == roster.MINTING_IDENTITY_NOT_A_CAPABILITY


def test_a_permission_for_another_agent_is_refused() -> None:
    with pytest.raises(roster.RosterRefusal) as refused:
        _permission_for_another_agent()
    assert refused.value.code == roster.PERMISSION_NOT_FOR_THIS_AGENT


def test_a_step_entered_before_the_plan_is_sealed_is_refused() -> None:
    with pytest.raises(roster.RosterRefusal) as refused:
        _entered_before_the_plan()
    assert refused.value.code == roster.PLAN_NOT_SEALED


def test_a_step_outside_the_sealed_plan_is_refused() -> None:
    with pytest.raises(roster.RosterRefusal) as refused:
        _outside_the_plan()
    assert refused.value.code == roster.STEP_NOT_IN_THE_SEALED_PLAN


def test_a_step_with_no_entrance_is_named_against_the_sealed_plan() -> None:
    with pytest.raises(roster.RosterRefusal) as refused:
        _missing_entrance()
    assert refused.value.code == roster.STEP_WITHOUT_ENTRANCE
    assert "'2'" in str(refused.value)


def test_the_anchor_is_taken_on_the_sealed_plan_and_the_record_head() -> None:
    gate = _gate()
    gate.seal_plan(["1"])
    _narrative(gate)
    anchor = gate.anchor()
    assert anchor["plan"] == gate.plan().id
    del gate._records[-1]
    gate.verify_record()  # the shortened record is internally consistent
    with pytest.raises(roster.RosterRefusal) as refused:
        gate.verify_record(anchor=anchor)
    assert refused.value.code == roster.RECORD_ANCHOR_MISMATCH
    gate._plan = roster.Plan(id="other-plan", steps=("1",), sealed_at="")
    with pytest.raises(roster.RosterRefusal) as elsewhere:
        gate.verify_record(anchor=anchor)
    assert elsewhere.value.code == roster.RECORD_ANCHOR_MISMATCH


def test_a_judged_claim_needs_a_verification_by_another_agent() -> None:
    for state in (roster.SUPPORTED, roster.REFUTED):
        with pytest.raises(roster.RosterRefusal) as bare:
            _publish_judged_claim(state=state)
        assert bare.value.code == roster.CLAIM_WITHOUT_INDEPENDENT_VERIFICATION
        with pytest.raises(roster.RosterRefusal) as itself:
            _publish_judged_claim(verifier="agent-1", state=state)
        assert itself.value.code == roster.CLAIM_WITHOUT_INDEPENDENT_VERIFICATION
        published = _publish_judged_claim(verifier="verifier-agent", state=state)
        assert published.output_hash


def test_a_cannot_determine_claim_publishes_with_its_gap_named() -> None:
    with pytest.raises(roster.RosterRefusal) as refused:
        _publish_judged_claim(state=roster.UNKNOWN)
    assert refused.value.code == roster.UNKNOWN_WITHOUT_A_NAMED_GAP
    published = _publish_judged_claim(state=roster.UNKNOWN,
                                      gap="the control did not fire")
    assert published.output_hash


def test_the_refusal_table_is_a_partition() -> None:
    text = DOCUMENT.read_text(encoding="utf-8")
    stated = dict(re.findall(
        r"^- (total|raised and fixtured here|shared applier codes not raised here|"
        r"waiting on an agent inventory|refused upstream by the policy reader): (\d+)$",
        text, re.M))
    applier = {"replacement_not_a_kind", "apply_without_bound_verification",
               "proposer_is_the_applier", "proposer_not_recorded"}
    inventory = {"status_unknown", "agent_duplicate", "stopped_agent_moved_silently"}
    upstream = {"policy_sentence_not_in_scope"}
    groups = {
        "raised and fixtured here": set(roster.REFUSALS),
        "shared applier codes not raised here": applier - set(roster.REFUSALS),
        "waiting on an agent inventory": inventory - set(roster.REFUSALS),
        "refused upstream by the policy reader": upstream - set(roster.REFUSALS),
    }
    names = list(groups)
    for position, left in enumerate(names):
        for right in names[position + 1:]:
            assert not (groups[left] & groups[right]), (left, right)
    assert set().union(*groups.values()) == set(roster.REFUSALS)
    assert set(stated) == {"total"} | set(names)
    assert int(stated["total"]) == sum(int(stated[name]) for name in names)
    for name in names:
        assert int(stated[name]) == len(groups[name]), name


def _role_mismatch():
    gate = _gate()
    return _entered(gate, permission=_permission(gate, "planner"))


def _scope_mismatch():
    gate = _gate()
    return _entered(gate, permission=_permission(gate, "executor", scope_id="scope-2"))


FIXTURES = {
    roster.ROLE_UNKNOWN: lambda: roster.role("chief_of_staff"),
    roster.PERMISSION_MISSING: lambda: _entered(_gate(), permission=None),
    roster.PERMISSION_NOT_FOR_THIS_ROLE: lambda: _role_mismatch(),
    roster.PERMISSION_SCOPE_MISMATCH: lambda: _scope_mismatch(),
    roster.SCOPE_MISSING: lambda: _entered(_gate(), scope=None),
    roster.POLICY_SENTENCE_MISSING: lambda: _entered(_gate(), policy_sentence=""),
    roster.POLICY_SENTENCE_NOT_IN_SCOPE: lambda: _entered(
        _gate(), policy_sentence="delete everything"),
    roster.INPUT_IDENTITY_MISSING: lambda: _entered(_gate(), input_identity=""),
    roster.STAMP_NOT_ISSUED: lambda: _gate().leave(
        stamp=_hand_made_stamp(), role_key="planner", output=roster.Output(kind="plan")),
    roster.STAMP_NOT_THIS_AGENTS: lambda: _stamp_other_role(),
    roster.OUTPUT_NOT_THIS_ROLES: lambda: _leave_with("executor", roster.Output(kind="narrative")),
    roster.NUMBER_NOT_FROM_THE_ENGINE: lambda: _leave_with(
        "narrative_writer", roster.Output(kind="narrative", text="47")),
    roster.CLAIM_WITHOUT_EVIDENCE: lambda: _leave_with(
        "claim_builder",
        roster.Output(kind="claim", text="x", claims=(roster.Claim("c1", "x", roster.SUPPORTED),))),
    roster.VERDICT_UNKNOWN_STATE: lambda: _leave_with(
        "claim_builder",
        roster.Output(kind="claim", text="x",
                      claims=(roster.Claim("c1", "x", "PROBABLY", ("e1",)),),
                      evidence=_pack(_fact()))),
    roster.EVIDENCE_NOT_IN_PACK: lambda: _leave_with(
        "claim_builder",
        roster.Output(kind="claim", text="x",
                      claims=(roster.Claim("c1", "x", roster.SUPPORTED, ("e9",)),),
                      evidence=_pack(_fact()))),
    roster.MODEL_PROSE_IS_NOT_EVIDENCE: lambda: _leave_with(
        "claim_builder",
        roster.Output(kind="claim", text="x",
                      claims=(roster.Claim("c1", "x", roster.SUPPORTED, ("e1",)),),
                      evidence=_pack(roster.Evidence("e1", "model_prose", "1", "said so")))),
    roster.UNKNOWN_TURNED_INTO_SUCCESS: lambda: _leave_with(
        "claim_builder",
        roster.Output(kind="claim", text="UNKNOWN",
                      claims=(roster.Claim("c1", "x", roster.UNKNOWN, ("e1",), True),),
                      evidence=_pack(_fact()))),
    roster.UNKNOWN_HIDDEN: lambda: _leave_with(
        "claim_builder",
        roster.Output(kind="claim", text="reachable",
                      claims=(roster.Claim("c1", "x", roster.UNKNOWN, ("e1",)),),
                      evidence=_pack(_fact()))),
    roster.SENTENCE_WITHOUT_EVIDENCE: lambda: _leave_with(
        "narrative_writer",
        roster.Output(kind="narrative", text="a. b.",
                      sentences=(roster.Sentence("a.", ("e1",)), roster.Sentence("b.", ())),
                      evidence=_pack(_fact()))),
    roster.SECRET_IN_OUTPUT: lambda: _leave_with(
        "narrative_writer", roster.Output(kind="narrative", text=SECRET)),
    roster.REPLACEMENT_NOT_A_KIND: lambda: _leave_with(
        "remediation_proposer", roster.Output(kind="proposal", text="p", replacement_kind="hunter2")),
    roster.APPLY_WITHOUT_BOUND_VERIFICATION: lambda: _leave_with(
        "applier", roster.Output(kind="result", text="applied", proposal_identity="p1")),
    roster.EXTERNAL_OUTPUT_WITHOUT_STAMP: lambda: _gate().publish(stamped=None, audience="owner"),
    roster.STAMP_DOES_NOT_MATCH_OUTPUT: lambda: _tampered_publication(),
    roster.RECORD_IS_APPEND_ONLY: lambda: _gate().rewrite(0),
    roster.STATUS_UNKNOWN: lambda: roster.distribute([roster.AgentCard("a", status="paused")]),
    roster.AGENT_DUPLICATE: lambda: roster.distribute([roster.AgentCard("a"), roster.AgentCard("a")]),
    roster.STOPPED_AGENT_MOVED_SILENTLY: lambda: roster.distribute(
        [roster.AgentCard("a", "executor", roster.STOPPED_WITH_OPEN_WORK)]),
    roster.PROPOSER_IS_THE_APPLIER: lambda: _self_apply(),
    roster.PROPOSER_NOT_RECORDED: lambda: _apply(_gate(), identity="never-proposed"),
    roster.RECORD_CHAIN_BROKEN: lambda: _broken_chain(),
    roster.SELF_GRANTED_PERMISSION: _self_granted,
    roster.MINTING_IDENTITY_NOT_A_CAPABILITY: _grant_from_a_string,
    roster.PERMISSION_NOT_FOR_THIS_AGENT: _permission_for_another_agent,
    roster.PLAN_NOT_SEALED: _entered_before_the_plan,
    roster.STEP_NOT_IN_THE_SEALED_PLAN: _outside_the_plan,
    roster.STEP_WITHOUT_ENTRANCE: _missing_entrance,
    roster.RECORD_ANCHOR_MISMATCH: _anchored_truncation,
    roster.CLAIM_WITHOUT_INDEPENDENT_VERIFICATION: _publish_judged_claim,
    roster.UNKNOWN_WITHOUT_A_NAMED_GAP: lambda: _publish_judged_claim(state=roster.UNKNOWN),
    roster.RECORDER_IS_THE_EXECUTOR: lambda: roster.distribute(
        [roster.AgentCard("a", role="executor", also=("incident_recorder",))]),
}


def _self_apply():
    gate = _gate()
    _proposal(gate, identity="p1", agent_id="agent-1")
    return _apply(gate, identity="p1", agent_id="agent-1")


def _broken_chain():
    import dataclasses

    gate = _gate()
    _narrative(gate)
    gate._records[1] = dataclasses.replace(gate._records[1], outcome="published")
    return gate.verify_record()


def test_every_refusal_in_the_closed_set_is_raised_by_a_fixture() -> None:
    assert set(FIXTURES) == set(roster.REFUSALS), (
        "refusals without a fixture: " + ", ".join(sorted(set(roster.REFUSALS) - set(FIXTURES)))
        + " | fixtures for refusals the roster does not have: "
        + ", ".join(sorted(set(FIXTURES) - set(roster.REFUSALS)))
    )
    for code, action in FIXTURES.items():
        _refuse(code, action)


# --------------------------------------------------------------------------
# The framework is not wired, and the module cannot reach out
# --------------------------------------------------------------------------


def test_the_roster_imports_no_agent_framework_and_no_telemetry() -> None:
    """The seal is a property of the code, not an environment variable in a document."""

    source = MODULE.read_text(encoding="utf-8")
    imports = re.findall(r"^\s*(?:from|import)\s+([A-Za-z0-9_.]+)", source, re.MULTILINE)
    assert imports, "no imports found; the scan would pass on anything"
    for module in imports:
        root = module.split(".")[0]
        assert root not in {
            "adk",
            "devtools",
            "opentelemetry",
            "socket",
            "requests",
            "urllib",
            "http",
            "subprocess",
            "telemetry",
        }, f"the roster imports {module}, which can reach out or export"
        assert root in {"__future__", "hashlib", "json", "re", "dataclasses", "datetime", "typing", "blackbox"}
    assert "open(" not in source, "the roster opened a file; it writes nothing"
    assert "maybeSetOtelProviders" not in source


# --------------------------------------------------------------------------
# The proposer and the applier are two agents, and the record is a chain
# --------------------------------------------------------------------------


def test_an_applier_cannot_apply_its_own_proposal() -> None:
    """A verifier protects against a wrong proposal, not against a biased application."""

    gate = _gate()
    _proposal(gate, identity="p1", agent_id="agent-1")
    with pytest.raises(roster.RosterRefusal) as refused:
        _apply(gate, identity="p1", agent_id="agent-1")
    assert refused.value.code == roster.PROPOSER_IS_THE_APPLIER


def test_an_executor_may_propose_and_another_agent_applies() -> None:
    gate = _gate()
    _proposal(gate, identity="p1", agent_id="agent-1")
    assert _apply(gate, identity="p1", agent_id="agent-2").output_hash
    assert gate.verify_record() == len(gate.records)


def test_an_apply_for_a_proposal_the_gate_never_stamped_is_refused() -> None:
    gate = _gate()
    with pytest.raises(roster.RosterRefusal) as refused:
        _apply(gate, identity="p-unknown", agent_id="agent-2")
    assert refused.value.code == roster.PROPOSER_NOT_RECORDED


def test_the_record_is_a_hash_chain_and_an_edit_breaks_it() -> None:
    import dataclasses

    gate = _gate()
    _narrative(gate)
    assert gate.verify_record() == len(gate.records)
    for index, record in enumerate(gate.records):
        assert record.previous == (gate.records[index - 1].digest if index else "")

    # A rewrite that reaches the store rather than the refusal: the chain is what notices.
    gate._records[1] = dataclasses.replace(gate._records[1], outcome="published")
    with pytest.raises(roster.RosterRefusal) as refused:
        gate.verify_record()
    assert refused.value.code == roster.RECORD_CHAIN_BROKEN
    assert "1" in refused.value.detail, "the break names the entry it broke at"


def test_the_recorder_cannot_be_the_executor_it_records() -> None:
    with pytest.raises(roster.RosterRefusal) as refused:
        roster.distribute([roster.AgentCard("agent-1", role="executor", also=("incident_recorder",))])
    assert refused.value.code == roster.RECORDER_IS_THE_EXECUTOR


def test_the_roster_is_not_live_until_the_recorder_is_owned() -> None:
    empty = roster.distribute([roster.AgentCard("agent-1", role="executor")])
    assert roster.ready_for_live(empty) == (
        "incident_recorder_unowned",
        "narrative_writer_unowned_provider_decision",
        "grant_mint_outside_the_agent_process",
    )
    staffed = roster.distribute(
        [
            roster.AgentCard("agent-1", role="executor"),
            roster.AgentCard("agent-2", role="incident_recorder"),
            roster.AgentCard("agent-3", role="narrative_writer"),
        ]
    )
    assert roster.ready_for_live(staffed) == ("grant_mint_outside_the_agent_process",)
    assert staffed.owners()["incident_recorder"] == "agent-2"
