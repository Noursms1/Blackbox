"""The agent roster: ten roles, one gate, and checks instead of taste.

The owner's rule for this file: an army without a roster is a number, and a
roster without a gate is names. So the roster is written as data - what each
role owns, what it may not touch and what it emits - and the gate is written as
checks that raise a named refusal, so the contract can be tested before any
agent exists to break it.

Nothing here calls a model, opens a socket or writes a file. The framework this
roster is for sits above the engine, is optional, is off by default and is
outside the measurement path; the model provider is the owner's decision and is
still open, and for the isolated government build the rule is a local model or
no model. This module therefore contains no import of an agent framework and no
telemetry path, and `tests/test_v179_the_roster_is_a_contract_and_a_gate.py`
holds that as a property of the source rather than as a sentence in a document.

Three things are deliberately one-way:

- a stamp is minted by `Gate.enter` and is only accepted by `Gate.leave`, so an
  action that never passed the entrance cannot produce a stamped output;
- an external output leaves only through `Gate.publish`, which accepts nothing
  but a stamped output whose hash still matches, so there is no second road;
- the record is append-only. `Gate.rewrite` does not exist, and the recorder
  raises rather than editing.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Iterable, Mapping, Sequence

from blackbox.repo import render as render_mod

SCHEMA_ID = "blackbox.agent_roster.v1"


# --------------------------------------------------------------------------
# The ten roles, in the owner's words
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Role:
    """One row of the roster table: owns, may not touch, emits."""

    key: str
    name: str
    name_ar: str
    owns: str
    may_not: tuple[str, ...]
    emits: str
    output_kind: str


ROLES: tuple[Role, ...] = (
    Role(
        key="scope_registrar",
        name="Scope registrar",
        name_ar="مسجل النطاق",
        owns="the program file, the authorised handles and the policy sentence for each step",
        may_not=("the user's account and session", "widening the scope"),
        emits="a site scope with its hashes",
        output_kind="scope",
    ),
    Role(
        key="planner",
        name="Planner",
        name_ar="المخطط",
        owns="splitting the task into steps, each step with its policy sentence",
        may_not=("any execution", "any network connection"),
        emits="a numbered step plan",
        output_kind="plan",
    ),
    Role(
        key="executor",
        name="Executor",
        name_ar="المنفذ",
        owns="executing one approved step in an isolated environment",
        may_not=(
            "a step without a policy sentence",
            "modifying code",
            "leaving the scope",
        ),
        emits="a trace and a result with an exit status",
        output_kind="trace",
    ),
    Role(
        key="evidence_collector",
        name="Evidence collector",
        name_ar="جامع الأدلة",
        owns="hashes, times, captures, and binding each piece of evidence to its step",
        may_not=("interpretation", "judgement"),
        emits="an evidence pack with its identities",
        output_kind="evidence_pack",
    ),
    Role(
        key="claim_builder",
        name="Claim builder",
        name_ar="باني الادعاء",
        owns="wording a claim and binding it to its evidence",
        may_not=("a claim without evidence", "turning UNKNOWN into a success"),
        emits="a claim with its three-state verdict",
        output_kind="claim",
    ),
    Role(
        key="independent_verifier",
        name="Independent verifier",
        name_ar="المتحقق المستقل",
        owns="reproducing the claim or refusing it",
        may_not=("modifying the claim so that it passes",),
        emits="an acceptance or a named refusal",
        output_kind="verification",
    ),
    Role(
        key="narrative_writer",
        name="Narrative writer",
        name_ar="كاتب السرد",
        owns="Arabic and English narrative from structured facts",
        may_not=("a number of its own", "a verdict of its own", "secret bytes"),
        emits="text where every sentence is bound to evidence",
        output_kind="narrative",
    ),
    Role(
        key="remediation_proposer",
        name="Remediation proposer",
        name_ar="مقترح الإصلاح",
        owns="a remediation intent only",
        may_not=("a literal replacement string", "applying anything"),
        emits="a proposal with its identity",
        output_kind="proposal",
    ),
    Role(
        key="applier",
        name="Applier",
        name_ar="المطبق",
        owns="applying a verified proposal inside the sandbox",
        may_not=("applying without a verification bound to the identity",),
        emits="a result or a named refusal",
        output_kind="result",
    ),
    Role(
        key="incident_recorder",
        name="Incident recorder",
        name_ar="مسجل الحوادث",
        owns="failures, refusals and violations",
        may_not=("hiding the record", "rewriting the record"),
        emits="an append-only record",
        output_kind="record",
    ),
)

ROLE_KEYS: tuple[str, ...] = tuple(role.key for role in ROLES)
_BY_KEY: dict[str, Role] = {role.key: role for role in ROLES}

# The digest of the ten rows above, in the canonical form both repositories hash:
# sorted keys, no insignificant whitespace, UTF-8. It is pinned in
# `Noursms1/curated-arsenal` as `engine/roster.py:ROLE_TABLE_SHA256` with the same
# value, so a role edited in either repository fails its own test instead of
# drifting into two contracts with one name. The two repositories cannot import
# each other, so the constant is the join: change a role and this fails until the
# other side changes with it.
ROLE_TABLE_SHA256 = "628f80e7a3bacf6d9aa75a9eabef1431b2e5115e899e322ecf0f00d783695f88"


def role_table_digest() -> str:
    """The one digest of the ten rows, computed from the data rather than typed."""

    rows = [
        {
            "key": role.key,
            "name": role.name,
            "name_ar": role.name_ar,
            "owns": role.owns,
            "may_not": list(role.may_not),
            "emits": role.emits,
            "output_kind": role.output_kind,
        }
        for role in ROLES
    ]
    payload = json.dumps(rows, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------
# Refusals: a closed set, so a new one cannot be added without a fixture
# --------------------------------------------------------------------------

ROLE_UNKNOWN = "role_unknown"
PERMISSION_MISSING = "permission_missing"
PERMISSION_NOT_FOR_THIS_ROLE = "permission_not_for_this_role"
PERMISSION_SCOPE_MISMATCH = "permission_scope_mismatch"
SCOPE_MISSING = "scope_missing"
POLICY_SENTENCE_MISSING = "policy_sentence_missing"
POLICY_SENTENCE_NOT_IN_SCOPE = "policy_sentence_not_in_scope"
INPUT_IDENTITY_MISSING = "input_identity_missing"
STAMP_NOT_ISSUED = "stamp_not_issued"
STAMP_NOT_THIS_AGENTS = "stamp_not_this_agents"
OUTPUT_NOT_THIS_ROLES = "output_not_this_roles"
NUMBER_NOT_FROM_THE_ENGINE = "number_not_from_the_engine"
CLAIM_WITHOUT_EVIDENCE = "claim_without_evidence"
VERDICT_UNKNOWN_STATE = "verdict_unknown_state"
EVIDENCE_NOT_IN_PACK = "evidence_not_in_pack"
MODEL_PROSE_IS_NOT_EVIDENCE = "model_prose_is_not_evidence"
UNKNOWN_TURNED_INTO_SUCCESS = "unknown_turned_into_success"
UNKNOWN_HIDDEN = "unknown_hidden"
SENTENCE_WITHOUT_EVIDENCE = "sentence_without_evidence"
SECRET_IN_OUTPUT = "secret_in_output"
REPLACEMENT_NOT_A_KIND = "replacement_not_a_kind"
APPLY_WITHOUT_BOUND_VERIFICATION = "apply_without_bound_verification"
EXTERNAL_OUTPUT_WITHOUT_STAMP = "external_output_without_stamp"
STAMP_DOES_NOT_MATCH_OUTPUT = "stamp_does_not_match_output"
RECORD_IS_APPEND_ONLY = "record_is_append_only"
SELF_GRANTED_PERMISSION = "self_granted_permission"
STEP_WITHOUT_ENTRANCE = "step_without_entrance"
RECORD_ANCHOR_MISMATCH = "record_anchor_mismatch"
CLAIM_WITHOUT_INDEPENDENT_VERIFICATION = "claim_without_independent_verification"
PERMISSION_NOT_FOR_THIS_AGENT = "permission_not_for_this_agent"
MINTING_IDENTITY_NOT_A_CAPABILITY = "minting_identity_not_a_capability"
PLAN_NOT_SEALED = "plan_not_sealed"
STEP_NOT_IN_THE_SEALED_PLAN = "step_not_in_the_sealed_plan"
UNKNOWN_WITHOUT_A_NAMED_GAP = "unknown_without_a_named_gap"
STATUS_UNKNOWN = "status_unknown"
AGENT_DUPLICATE = "agent_duplicate"
STOPPED_AGENT_MOVED_SILENTLY = "stopped_agent_moved_silently"
PROPOSER_IS_THE_APPLIER = "proposer_is_the_applier"
PROPOSER_NOT_RECORDED = "proposer_not_recorded"
RECORD_CHAIN_BROKEN = "record_chain_broken"
RECORDER_IS_THE_EXECUTOR = "recorder_is_the_executor"

REFUSALS: frozenset[str] = frozenset(
    {
        ROLE_UNKNOWN,
        PERMISSION_MISSING,
        PERMISSION_NOT_FOR_THIS_ROLE,
        PERMISSION_SCOPE_MISMATCH,
        SCOPE_MISSING,
        POLICY_SENTENCE_MISSING,
        POLICY_SENTENCE_NOT_IN_SCOPE,
        INPUT_IDENTITY_MISSING,
        STAMP_NOT_ISSUED,
        STAMP_NOT_THIS_AGENTS,
        OUTPUT_NOT_THIS_ROLES,
        NUMBER_NOT_FROM_THE_ENGINE,
        CLAIM_WITHOUT_EVIDENCE,
        VERDICT_UNKNOWN_STATE,
        EVIDENCE_NOT_IN_PACK,
        MODEL_PROSE_IS_NOT_EVIDENCE,
        UNKNOWN_TURNED_INTO_SUCCESS,
        UNKNOWN_HIDDEN,
        SENTENCE_WITHOUT_EVIDENCE,
        SECRET_IN_OUTPUT,
        REPLACEMENT_NOT_A_KIND,
        APPLY_WITHOUT_BOUND_VERIFICATION,
        EXTERNAL_OUTPUT_WITHOUT_STAMP,
        STAMP_DOES_NOT_MATCH_OUTPUT,
        RECORD_IS_APPEND_ONLY,
        SELF_GRANTED_PERMISSION,
        STEP_WITHOUT_ENTRANCE,
        RECORD_ANCHOR_MISMATCH,
        CLAIM_WITHOUT_INDEPENDENT_VERIFICATION,
        PERMISSION_NOT_FOR_THIS_AGENT,
        MINTING_IDENTITY_NOT_A_CAPABILITY,
        PLAN_NOT_SEALED,
        STEP_NOT_IN_THE_SEALED_PLAN,
        UNKNOWN_WITHOUT_A_NAMED_GAP,
        STATUS_UNKNOWN,
        AGENT_DUPLICATE,
        STOPPED_AGENT_MOVED_SILENTLY,
        PROPOSER_IS_THE_APPLIER,
        PROPOSER_NOT_RECORDED,
        RECORD_CHAIN_BROKEN,
        RECORDER_IS_THE_EXECUTOR,
    }
)


class RosterRefusal(Exception):
    """A named refusal. The code is the name; the detail is what was missing."""

    def __init__(self, code: str, detail: str = "", *, role: str | None = None) -> None:
        if code not in REFUSALS:
            raise ValueError(f"{code!r} is not a refusal this roster may emit")
        self.code = code
        self.detail = detail
        self.role = role
        super().__init__(f"{code}: {detail}" if detail else code)


def role(key: str) -> Role:
    """The role a key names, or a named refusal. There is no default role."""

    found = _BY_KEY.get(str(key))
    if found is None:
        raise RosterRefusal(ROLE_UNKNOWN, f"no role {key!r} in the roster")
    return found


# --------------------------------------------------------------------------
# Evidence: what may be cited, and what may never be
# --------------------------------------------------------------------------

ENGINE_FACT = "engine_fact"
CAPTURE = "capture"
HASH = "hash"
TIME = "time"
EXIT_STATUS = "exit_status"

EVIDENCE_KINDS: tuple[str, ...] = (ENGINE_FACT, CAPTURE, HASH, TIME, EXIT_STATUS)

# A model's own words are never evidence. The names are here so a producer that
# cites them gets a refusal that says which rule it broke, rather than a pack
# that quietly accepts prose as a fact.
PROSE_KINDS: tuple[str, ...] = ("model_prose", "narrative", "model_text")


@dataclass(frozen=True)
class Evidence:
    """One item an agent may cite: an identity, a kind, the step it belongs to."""

    id: str
    kind: str
    step: str
    value: str = ""


@dataclass(frozen=True)
class EvidencePack:
    items: tuple[Evidence, ...] = ()

    def ids(self) -> tuple[str, ...]:
        return tuple(item.id for item in self.items)

    def by_id(self) -> dict[str, Evidence]:
        return {item.id: item for item in self.items}


# --------------------------------------------------------------------------
# Claims: three states, and UNKNOWN is one of them
# --------------------------------------------------------------------------

SUPPORTED = "SUPPORTED"
REFUTED = "REFUTED"
UNKNOWN = "UNKNOWN"
VERDICTS: tuple[str, ...] = (SUPPORTED, REFUTED, UNKNOWN)


@dataclass(frozen=True)
class Claim:
    id: str
    text: str
    verdict: str
    evidence: tuple[str, ...] = ()
    counted_as_success: bool = False
    gap: str = ""


@dataclass(frozen=True)
class Sentence:
    text: str
    evidence: tuple[str, ...] = ()


def state_summary(claims: Sequence[Claim]) -> str:
    """Every claim with its state, UNKNOWN included. The writer prints this."""

    return "\n".join(f"{claim.id}: {claim.verdict}" for claim in claims)


# --------------------------------------------------------------------------
# What an agent needs before it moves, and what it may hand back
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Scope:
    """The registrar's output: a program file, its handles, a sentence per step."""

    id: str
    program_file: str
    handles: tuple[str, ...]
    policy: Mapping[str, str]

    def sentence(self, step: str) -> str | None:
        return self.policy.get(str(step))

    def digest(self) -> str:
        body = json.dumps(
            {
                "id": self.id,
                "program_file": self.program_file,
                "handles": list(self.handles),
                "policy": dict(sorted(self.policy.items())),
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(body.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Permission:
    """The grant an agent acts under: one role, one scope, one agent, one session.

    `granted_by` is descriptive. What the gate checks is `session`: a capability it
    issued to one agent, so the minting identity is not a string the permission
    declares about itself. `agent` is the agent the grant is for, and the entrance
    compares that identity rather than the role.
    """

    role: str
    scope_id: str
    granted_by: str
    handle: str = ""
    agent: str = ""
    session: str = ""


@dataclass(frozen=True)
class Session:
    """A capability the gate issued to one agent. A grant is minted against one."""

    id: str
    agent: str


@dataclass(frozen=True)
class Plan:
    """The steps, sealed with their hash before the first one runs."""

    id: str
    steps: tuple[str, ...]
    sealed_at: str


@dataclass(frozen=True)
class Verification:
    """A verifier's output: the identity it verified, the verdict, and who judged it.

    `claim_identity` and `verifier_role` are what a supported claim needs before it
    can leave: the verification has to name that claim, and the role that judged it
    has to be a role other than the one that built the claim.
    """

    proposal_identity: str
    verdict: str
    claim_identity: str = ""
    verifier: str = ""
    evidence_hash: str = ""


@dataclass(frozen=True)
class Output:
    """What an agent hands to the gate. Structured, so the checks can be checks."""

    kind: str
    text: str = ""
    numbers: tuple[str, ...] = ()
    claims: tuple[Claim, ...] = ()
    sentences: tuple[Sentence, ...] = ()
    evidence: EvidencePack = field(default_factory=EvidencePack)
    replacement_kind: str | None = None
    proposal_identity: str = ""
    verification: Verification | None = None
    external: bool = False

    def hash(self) -> str:
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()

    def pack_hash(self) -> str:
        """The hash a verification covers: the pack's items, in one canonical shape."""

        body = json.dumps(
            [{"id": item.id, "kind": item.kind, "step": item.step, "value": item.value}
             for item in self.evidence.items],
            sort_keys=True, separators=(",", ":"),
        )
        return hashlib.sha256(body.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Stamp:
    """The gate's own receipt for an entrance. Only the gate mints one."""

    id: str
    role: str
    step: str
    scope_digest: str
    policy_sentence: str
    input_identity: str
    input_hash: str
    at: str
    agent_id: str = ""


@dataclass(frozen=True)
class Stamped:
    """An output that passed the exit checks, with the stamp and its hash."""

    output: Output
    output_hash: str
    stamp: Stamp


@dataclass(frozen=True)
class Published:
    """An external output. There is no other way out of the roster."""

    text: str
    output_hash: str
    stamp_id: str
    audience: str


@dataclass(frozen=True)
class ActionRecord:
    """One recorded action: who, what step, which hashes, when, and how it ended."""

    role: str
    agent_id: str
    step: str
    input_hash: str
    output_hash: str
    at: str
    outcome: str
    code: str = ""
    previous: str = ""
    digest: str = ""


_RECORD_FIELDS = ("role", "agent_id", "step", "input_hash", "output_hash", "at", "outcome", "code", "previous")


def record_digest(record: "ActionRecord") -> str:
    """The digest of one entry: its own fields and the digest of the entry before it."""

    body = json.dumps(
        {name: getattr(record, name) for name in _RECORD_FIELDS},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


_NUMBER = re.compile(r"(?<![A-Za-z0-9_.])\d[\d,]*(?:\.\d+)?%?")


def numbers_in(text: str) -> tuple[str, ...]:
    """The number-shaped tokens in a text, as written. Nothing is normalised."""

    return tuple(match.group(0) for match in _NUMBER.finditer(text or ""))


def _digest(payload: Any) -> str:
    if isinstance(payload, str):
        body = payload
    else:
        body = json.dumps(payload, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------
# The one gate, in both directions
# --------------------------------------------------------------------------


class Gate:
    """The checks every agent passes going in and coming out.

    It is not an agent judging by taste: each rule is a check with a name, and
    `REFUSALS` is closed, so a refusal that no fixture raises fails the guard.
    """

    def __init__(
        self,
        *,
        secrets: Sequence[str | bytes] = (),
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._secrets: tuple[bytes, ...] = tuple(
            value.encode("utf-8") if isinstance(value, str) else bytes(value)
            for value in secrets
        )
        self._facts: dict[str, set[str]] = {}
        self._issued: set[str] = set()
        self._proposers: dict[str, str] = {}
        self._sessions: dict[str, Session] = {}
        self._plan: Plan | None = None
        self._records: list[ActionRecord] = []
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    # -- the engine side ---------------------------------------------------

    def register_facts(self, step: str, numbers: Iterable[str]) -> None:
        """Numbers the engine produced, registered before any model sees them."""

        self._facts[str(step)] = {str(number) for number in numbers}

    def facts(self, step: str) -> frozenset[str]:
        return frozenset(self._facts.get(str(step), set()))

    def _now(self) -> str:
        return self._clock().astimezone(timezone.utc).isoformat()

    # -- the record --------------------------------------------------------

    @property
    def records(self) -> tuple[ActionRecord, ...]:
        return tuple(self._records)

    def rewrite(self, index: int, **_: Any) -> None:
        """There is no rewrite. The refusal is the mechanism."""

        raise RosterRefusal(
            RECORD_IS_APPEND_ONLY,
            f"record {index} cannot be rewritten; a record is appended, never edited",
        )

    def _record(
        self,
        *,
        role_key: str,
        agent_id: str,
        step: str,
        input_hash: str,
        output_hash: str,
        outcome: str,
        code: str = "",
    ) -> ActionRecord:
        record = ActionRecord(
            role=role_key,
            agent_id=agent_id,
            step=str(step),
            input_hash=input_hash,
            output_hash=output_hash,
            at=self._now(),
            outcome=outcome,
            code=code,
            previous=self._records[-1].digest if self._records else "",
        )
        record = ActionRecord(
            **{name: getattr(record, name) for name in _RECORD_FIELDS},
            digest=record_digest(record),
        )
        self._records.append(record)
        return record

    def open_session(self, agent: str) -> Session:
        """Issue one agent a capability. A grant is minted against a session, not a string."""

        session = Session(id=_digest([str(agent), len(self._sessions) + 1]), agent=str(agent))
        self._sessions[session.id] = session
        return session

    def seal_plan(self, steps: Sequence[str]) -> Plan:
        """Seal the plan's steps before the first one runs, so a missing entrance shows."""

        ordered = [str(step) for step in steps]
        if not ordered:
            raise ValueError("a plan with no steps cannot be sealed")
        if len(set(ordered)) != len(ordered):
            raise ValueError(f"a step appears twice in the plan: {ordered!r}")
        plan = Plan(id=_digest([ordered]), steps=tuple(ordered), sealed_at=self._now())
        self._plan = plan
        return plan

    def plan(self) -> Plan | None:
        return self._plan

    def verify_record(
        self,
        *,
        anchor: Mapping[str, Any] | None = None,
    ) -> int:
        """Walk the chain, then check what the chain cannot see by itself.

        The chain proves no entry was edited. It does not prove none was left out:
        an agent that never entered leaves absence, not a line. Two optional checks
        close that, and both need something from outside the record - the plan's
        steps, and a head digest published where this process cannot rewrite it.
        """

        previous = ""
        for index, record in enumerate(self._records):
            if record.previous != previous:
                raise RosterRefusal(
                    RECORD_CHAIN_BROKEN,
                    f"record {index}: the entry does not link to the digest before it",
                )
            if record.digest != record_digest(record):
                raise RosterRefusal(
                    RECORD_CHAIN_BROKEN,
                    f"record {index}: the entry's contents do not match its digest",
                )
            previous = record.digest
        if anchor is not None:
            if str(anchor.get("plan") or "") != (self._plan.id if self._plan else ""):
                raise RosterRefusal(
                    RECORD_ANCHOR_MISMATCH,
                    "the anchor was taken on plan %r and this record is judged against %r"
                    % (anchor.get("plan"), self._plan.id if self._plan else None),
                )
            if str(anchor.get("head") or "") != previous:
                raise RosterRefusal(
                    RECORD_ANCHOR_MISMATCH,
                    "the record ends at %r and the anchor published outside this process "
                    "says %r: entries were removed from the end"
                    % (previous, anchor.get("head")),
                )
            if int(anchor.get("entries") or 0) != len(self._records):
                raise RosterRefusal(
                    RECORD_ANCHOR_MISMATCH,
                    "the record holds %d entries and the anchor says %r"
                    % (len(self._records), anchor.get("entries")),
                )
        plan = self._plan
        if plan is not None:
            entered = {record.step for record in self._records if record.outcome == "entered"}
            for step in plan.steps:
                if step not in entered:
                    raise RosterRefusal(
                        STEP_WITHOUT_ENTRANCE,
                        f"step {step!r} is in the sealed plan {plan.id!r} and has no "
                        "entrance in the record: a step that never passed the gate leaves "
                        "absence, and the plan is what makes it visible",
                    )
            for step in sorted(entered - set(plan.steps)):
                raise RosterRefusal(
                    STEP_NOT_IN_THE_SEALED_PLAN,
                    f"the record holds an entrance for {step!r}, which the sealed plan "
                    "does not contain",
                )
        return len(self._records)

    def anchor(self) -> dict[str, Any]:
        """What is published outside this process: the sealed plan and the record head.

        Taken on both, because a head written at the end by the same process proves
        the final chain and says nothing about what was removed before it was written.
        """

        head = self._records[-1].digest if self._records else ""
        return {"plan": self._plan.id if self._plan is not None else "",
                "entries": len(self._records), "head": head}

    # -- entering ----------------------------------------------------------

    def enter(
        self,
        *,
        role_key: str,
        permission: Permission | None,
        scope: Scope | None,
        step: str,
        policy_sentence: str | None,
        input_identity: str | None,
        input_payload: Any = "",
        agent_id: str = "",
    ) -> Stamp:
        """Four things are required. Missing any one is a refusal before motion."""

        def refuse(code: str, detail: str) -> RosterRefusal:
            self._record(
                role_key=str(role_key),
                agent_id=agent_id,
                step=str(step),
                input_hash=_digest(input_payload),
                output_hash="",
                outcome="refused",
                code=code,
            )
            return RosterRefusal(code, detail, role=str(role_key))

        if str(role_key) not in _BY_KEY:
            raise refuse(ROLE_UNKNOWN, f"no role {role_key!r} in the roster")
        if permission is None:
            raise refuse(PERMISSION_MISSING, "no permission was given for this step")
        if permission.role != str(role_key):
            raise refuse(
                PERMISSION_NOT_FOR_THIS_ROLE,
                f"the permission names {permission.role!r}, the agent is {role_key!r}",
            )
        issued = self._sessions.get(str(permission.session or ""))
        if issued is None:
            # A declared name is not a capability. The page says what this leaves
            # open: a session opened for another agent is a disguised minting
            # identity, and no run of this check establishes the absence of one.
            raise refuse(
                MINTING_IDENTITY_NOT_A_CAPABILITY,
                f"the grant names {permission.granted_by or permission.session!r} as its "
                "minting party, and that is not a session this gate issued",
            )
        if issued.agent == str(permission.agent or ""):
            raise refuse(
                SELF_GRANTED_PERMISSION,
                f"agent {issued.agent!r} minted the grant it is itself given for "
                f"{role_key!r}: the same agent may wear two roles, and the identity is "
                "what this compares",
            )
        if str(permission.agent or "") != str(agent_id):
            raise refuse(
                PERMISSION_NOT_FOR_THIS_AGENT,
                f"the grant is for agent {permission.agent!r} and this agent is "
                f"{agent_id!r}",
            )
        if scope is None:
            raise refuse(SCOPE_MISSING, "no scope was given for this step")
        if permission.scope_id != scope.id:
            raise refuse(
                PERMISSION_SCOPE_MISMATCH,
                f"the permission is for scope {permission.scope_id!r}, the scope is {scope.id!r}",
            )
        if not (policy_sentence or "").strip():
            raise refuse(
                POLICY_SENTENCE_MISSING,
                f"step {step!r} has no policy sentence, so nothing may run",
            )
        if scope.sentence(str(step)) != policy_sentence:
            raise refuse(
                POLICY_SENTENCE_NOT_IN_SCOPE,
                f"the sentence for step {step!r} is not the one the scope carries",
            )
        if not (input_identity or "").strip():
            raise refuse(INPUT_IDENTITY_MISSING, "the input carries no identity")

        if self._plan is None:
            raise refuse(
                PLAN_NOT_SEALED,
                "no plan is sealed, so a missing entrance could not be shown against it",
            )
        if str(step) not in self._plan.steps:
            raise refuse(
                STEP_NOT_IN_THE_SEALED_PLAN,
                f"step {step!r} is not in the sealed plan {list(self._plan.steps)!r}",
            )

        stamp = Stamp(
            id=_digest(
                [
                    str(role_key),
                    agent_id,
                    str(step),
                    scope.digest(),
                    policy_sentence,
                    str(input_identity),
                    _digest(input_payload),
                    self._now(),
                ]
            ),
            role=str(role_key),
            step=str(step),
            scope_digest=scope.digest(),
            policy_sentence=str(policy_sentence),
            input_identity=str(input_identity),
            input_hash=_digest(input_payload),
            at=self._now(),
            agent_id=agent_id,
        )
        self._issued.add(stamp.id)
        self._record(
            role_key=str(role_key),
            agent_id=agent_id,
            step=str(step),
            input_hash=stamp.input_hash,
            output_hash="",
            outcome="entered",
        )
        return stamp

    # -- leaving -----------------------------------------------------------

    def leave(self, *, stamp: Stamp | None, role_key: str, output: Output, agent_id: str = "") -> Stamped:
        """Every exit condition, each one a named refusal."""

        def refuse(code: str, detail: str) -> RosterRefusal:
            self._record(
                role_key=str(role_key),
                agent_id=agent_id,
                step=str(getattr(stamp, "step", "")),
                input_hash=str(getattr(stamp, "input_hash", "")),
                output_hash=output.hash(),
                outcome="refused",
                code=code,
            )
            return RosterRefusal(code, detail, role=str(role_key))

        if stamp is None or stamp.id not in self._issued:
            raise refuse(STAMP_NOT_ISSUED, "this stamp was not minted by the gate")
        if stamp.role != str(role_key):
            raise refuse(
                STAMP_NOT_THIS_AGENTS,
                f"the stamp was issued to {stamp.role!r}, not to {role_key!r}",
            )
        found = role(role_key)
        if output.kind != found.output_kind:
            raise refuse(
                OUTPUT_NOT_THIS_ROLES,
                f"{found.name} emits {found.output_kind!r}, not {output.kind!r}",
            )

        # Every number a reader sees came from the engine before the model saw
        # it. A plan's step numbers and a trace's counters are the structure of
        # the artefact itself, so the text scan covers the kinds that carry
        # numbers to a reader: narrative, claim, verification and result. A
        # number a producer declares in `numbers` is checked whatever the kind.
        allowed = self.facts(stamp.step)
        carried = list(output.numbers)
        if output.kind in ("narrative", "claim", "verification", "result"):
            carried.extend(numbers_in(output.text))
            for sentence in output.sentences:
                carried.extend(numbers_in(sentence.text))
        for number in carried:
            if number not in allowed:
                raise refuse(
                    NUMBER_NOT_FROM_THE_ENGINE,
                    f"{number!r} is not among the facts the engine registered for step {stamp.step!r}",
                )

        pack = output.evidence.by_id()
        for item in output.evidence.items:
            if item.kind in PROSE_KINDS:
                raise refuse(
                    MODEL_PROSE_IS_NOT_EVIDENCE,
                    f"evidence {item.id!r} is {item.kind!r}, which is not evidence",
                )

        for claim in output.claims:
            if claim.verdict not in VERDICTS:
                raise refuse(
                    VERDICT_UNKNOWN_STATE,
                    f"claim {claim.id!r} carries {claim.verdict!r}, which is not a verdict",
                )
            if claim.verdict in (SUPPORTED, REFUTED) and not claim.evidence:
                raise refuse(
                    CLAIM_WITHOUT_EVIDENCE,
                    f"claim {claim.id!r} is {claim.verdict} with no evidence",
                )
            for cited in claim.evidence:
                if cited not in pack:
                    raise refuse(
                        EVIDENCE_NOT_IN_PACK,
                        f"claim {claim.id!r} cites {cited!r}, which is not in the pack",
                    )
            if claim.verdict == UNKNOWN and claim.counted_as_success:
                raise refuse(
                    UNKNOWN_TURNED_INTO_SUCCESS,
                    f"claim {claim.id!r} is UNKNOWN and counted as a success",
                )

        for sentence in output.sentences:
            if not sentence.evidence:
                raise refuse(
                    SENTENCE_WITHOUT_EVIDENCE,
                    f"the sentence {sentence.text[:60]!r} cites no evidence",
                )
            for cited in sentence.evidence:
                if cited not in pack:
                    raise refuse(
                        EVIDENCE_NOT_IN_PACK,
                        f"a sentence cites {cited!r}, which is not in the pack",
                    )

        if any(claim.verdict == UNKNOWN for claim in output.claims) and UNKNOWN not in output.text:
            raise refuse(
                UNKNOWN_HIDDEN,
                "a claim is UNKNOWN and the output does not say UNKNOWN anywhere",
            )

        for blob in [output.text] + [s.text for s in output.sentences] + [c.text for c in output.claims]:
            encoded = blob.encode("utf-8")
            for secret in self._secrets:
                if secret and secret in encoded:
                    raise refuse(
                        SECRET_IN_OUTPUT,
                        "a secret byte sequence appears in the output; its value is not repeated here",
                    )

        if output.kind == "proposal":
            if output.replacement_kind not in render_mod.KINDS:
                raise refuse(
                    REPLACEMENT_NOT_A_KIND,
                    f"{output.replacement_kind!r} is not one of {list(render_mod.KINDS)}; "
                    "a proposal carries a kind, never replacement text",
                )

        if output.kind == "result" and found.key == "applier":
            verification = output.verification
            if (
                verification is None
                or verification.verdict != SUPPORTED
                or verification.proposal_identity != output.proposal_identity
                or not output.proposal_identity
            ):
                raise refuse(
                    APPLY_WITHOUT_BOUND_VERIFICATION,
                    "an apply needs a SUPPORTED verification bound to the proposal's identity",
                )
            # An independent verifier protects against a wrong proposal, not
            # against a biased application: the real risk is that whoever
            # proposed is whoever executes their own proposal. The applier must
            # be a different agent from the proposer of that same proposal. An
            # agent may be an executor and a proposer; it may not apply itself.
            applier_id = agent_id or stamp.agent_id
            proposer_id = self._proposers.get(output.proposal_identity)
            if proposer_id is None:
                raise refuse(
                    PROPOSER_NOT_RECORDED,
                    f"no stamped proposal {output.proposal_identity!r} is on this record, "
                    "so a different proposer cannot be shown",
                )
            if proposer_id == applier_id:
                raise refuse(
                    PROPOSER_IS_THE_APPLIER,
                    f"agent {applier_id!r} proposed and is now applying "
                    f"{output.proposal_identity!r}; the applier must be another agent",
                )

        if output.kind == "proposal" and output.proposal_identity:
            self._proposers[output.proposal_identity] = agent_id or stamp.agent_id

        stamped = Stamped(output=output, output_hash=output.hash(), stamp=stamp)
        self._record(
            role_key=str(role_key),
            agent_id=agent_id,
            step=stamp.step,
            input_hash=stamp.input_hash,
            output_hash=stamped.output_hash,
            outcome="stamped",
        )
        return stamped

    # -- the only way out --------------------------------------------------

    def publish(self, *, stamped: Stamped | None, audience: str) -> Published:
        """An external output needs the gate's stamp, on the bytes being sent."""

        if not isinstance(stamped, Stamped) or stamped.stamp.id not in self._issued:
            self._record(
                role_key=getattr(getattr(stamped, "stamp", None), "role", ""),
                agent_id="",
                step=getattr(getattr(stamped, "stamp", None), "step", ""),
                input_hash="",
                output_hash="",
                outcome="refused",
                code=EXTERNAL_OUTPUT_WITHOUT_STAMP,
            )
            raise RosterRefusal(
                EXTERNAL_OUTPUT_WITHOUT_STAMP,
                "an external output left without a stamp the gate minted",
            )
        if stamped.output.kind != "narrative" or not stamped.output.external:
            raise RosterRefusal(
                EXTERNAL_OUTPUT_WITHOUT_STAMP,
                f"{stamped.output.kind!r} is not an external output this gate publishes",
            )
        if stamped.output.hash() != stamped.output_hash:
            raise RosterRefusal(
                STAMP_DOES_NOT_MATCH_OUTPUT,
                "the output changed after it was stamped; the stamp is for other bytes",
            )
        pack = stamped.output.pack_hash()
        for claim in stamped.output.claims:
            if claim.verdict == UNKNOWN:
                if not str(claim.gap or "").strip():
                    raise RosterRefusal(
                        UNKNOWN_WITHOUT_A_NAMED_GAP,
                        f"claim {claim.id!r} is UNKNOWN and names no gap: what could not be "
                        "determined is part of the record, not a silence",
                    )
                continue
            verification = stamped.output.verification
            if verification is None or verification.claim_identity != claim.id:
                raise RosterRefusal(
                    CLAIM_WITHOUT_INDEPENDENT_VERIFICATION,
                    f"claim {claim.id!r} is {claim.verdict} and no verification names it: "
                    "a wrong claim can be a false negative as much as a false positive",
                )
            if verification.verdict != claim.verdict:
                raise RosterRefusal(
                    CLAIM_WITHOUT_INDEPENDENT_VERIFICATION,
                    f"claim {claim.id!r} is {claim.verdict} and its verification says "
                    f"{verification.verdict!r}",
                )
            if verification.evidence_hash != pack:
                raise RosterRefusal(
                    CLAIM_WITHOUT_INDEPENDENT_VERIFICATION,
                    f"claim {claim.id!r} was verified against another evidence pack",
                )
            if verification.verifier == stamped.stamp.agent_id:
                raise RosterRefusal(
                    CLAIM_WITHOUT_INDEPENDENT_VERIFICATION,
                    f"claim {claim.id!r} was verified by {verification.verifier!r}, which "
                    "is the agent that built it: another role is not another agent",
                )
        self._record(
            role_key=stamped.stamp.role,
            agent_id=stamped.stamp.agent_id,
            step=stamped.stamp.step,
            input_hash=stamped.stamp.input_hash,
            output_hash=stamped.output_hash,
            outcome="published",
        )
        return Published(
            text=stamped.output.text,
            output_hash=stamped.output_hash,
            stamp_id=stamped.stamp.id,
            audience=audience,
        )


class Agent:
    """An agent acts through the gate and has no other road out.

    There is no `publish`, no `write` and no `emit_external` here on purpose:
    the only object that can publish is the gate, and it publishes nothing but a
    stamped narrative.
    """

    def __init__(self, gate: Gate, role_key: str, agent_id: str) -> None:
        self.gate = gate
        self.role = role(role_key)
        self.agent_id = agent_id

    def act(
        self,
        *,
        permission: Permission | None,
        scope: Scope | None,
        step: str,
        policy_sentence: str | None,
        input_identity: str | None,
        payload: Any = "",
        engine: Callable[[], Any] | None = None,
    ) -> tuple[Stamp, Any]:
        """Enter, then run the step. A refusal at the door means the step never runs."""

        stamp = self.gate.enter(
            role_key=self.role.key,
            permission=permission,
            scope=scope,
            step=step,
            policy_sentence=policy_sentence,
            input_identity=input_identity,
            input_payload=payload,
            agent_id=self.agent_id,
        )
        result = engine() if engine is not None else None
        return stamp, result

    def emit(self, *, stamp: Stamp, output: Output) -> Stamped:
        return self.gate.leave(stamp=stamp, role_key=self.role.key, output=output, agent_id=self.agent_id)


# --------------------------------------------------------------------------
# Distributing the agents that exist onto the roles that exist
# --------------------------------------------------------------------------

ACTIVE = "active"
STOPPED_WITH_OPEN_WORK = "stopped_with_open_work"
STATUSES: tuple[str, ...] = (ACTIVE, STOPPED_WITH_OPEN_WORK)


@dataclass(frozen=True)
class AgentCard:
    """One existing agent: its identity, the role it is given, and its state.

    `role` is None for an agent that has no role yet, and None stays None: the
    distribution never invents a role. `acknowledged_by` names the record that
    acknowledged an agent stopped with open work before it was moved.
    """

    id: str
    role: str | None = None
    status: str = ACTIVE
    acknowledged_by: str = ""
    also: tuple[str, ...] = ()


@dataclass(frozen=True)
class Distribution:
    cards: tuple[AgentCard, ...]

    def by_role(self) -> dict[str, tuple[str, ...]]:
        grouped: dict[str, list[str]] = {key: [] for key in ROLE_KEYS}
        for card in self.cards:
            if card.role is not None:
                grouped[card.role].append(card.id)
        return {key: tuple(ids) for key, ids in grouped.items()}

    def unassigned(self) -> tuple[str, ...]:
        return tuple(card.id for card in self.cards if card.role is None)

    def stopped(self) -> tuple[AgentCard, ...]:
        return tuple(card for card in self.cards if card.status == STOPPED_WITH_OPEN_WORK)

    def held(self, role_key: str) -> tuple[str, ...]:
        """The agents that hold a role, whether as their own or as an extra."""

        holders = []
        for card in self.cards:
            if card.role == role_key or role_key in card.also:
                holders.append(card.id)
        return tuple(holders)

    def owners(self) -> dict[str, str]:
        """The first holder of each role, or "" where the role has no owner yet."""

        return {key: (self.held(key)[0] if self.held(key) else "") for key in ROLE_KEYS}

    def counts(self) -> dict[str, int]:
        counts = {"agents": len(self.cards), "unassigned": len(self.unassigned())}
        counts["stopped_with_open_work"] = len(self.stopped())
        for key, ids in self.by_role().items():
            counts[key] = len(ids)
        return counts


#: What is still missing before the roster can be called live. These are named
#: states rather than refusals: the roster is not live yet, and saying which
#: condition is unmet is more useful than refusing to build it.
LIVE_CONDITIONS: dict[str, str] = {
    "incident_recorder_unowned": "the incident recorder must be owned by an existing agent "
    "before the roster goes live, and the gate's automatic record is not an owner",
    "narrative_writer_unowned_provider_decision": "the narrative writer waits for the model "
    "provider decision, and that wait is correct rather than a gap to close",
}


def ready_for_live(distribution: Distribution) -> tuple[str, ...]:
    """The named conditions that are not met yet. Empty means the roster can go live."""

    owners = distribution.owners()
    unmet = []
    if not owners.get("incident_recorder"):
        unmet.append("incident_recorder_unowned")
    if not owners.get("narrative_writer"):
        unmet.append("narrative_writer_unowned_provider_decision")
    # The named requirement for wiring the framework to a provider: the mint has to
    # live in a coordinator outside the agent's process, because a callable in the
    # same process cannot refuse the caller.
    unmet.append("grant_mint_outside_the_agent_process")
    return tuple(unmet)


def distribute(cards: Sequence[AgentCard]) -> Distribution:
    """Place the agents that exist onto the roles that exist, or refuse.

    Three rules, and each one is a refusal rather than a convention: a role that
    is not in the roster, a state that is not one of the two, and an agent
    stopped with open work being moved without the record that acknowledges it.
    An agent with no role stays unassigned - the count is reported, not filled.
    """

    seen: set[str] = set()
    for card in cards:
        if card.id in seen:
            raise RosterRefusal(AGENT_DUPLICATE, f"agent {card.id!r} appears twice")
        seen.add(card.id)
        if card.status not in STATUSES:
            raise RosterRefusal(STATUS_UNKNOWN, f"agent {card.id!r} has status {card.status!r}")
        for extra in card.also:
            if extra not in _BY_KEY:
                raise RosterRefusal(ROLE_UNKNOWN, f"agent {card.id!r} is given role {extra!r}")
        roles_held = set(card.also) | ({card.role} if card.role else set())
        if "incident_recorder" in roles_held and "executor" in roles_held:
            raise RosterRefusal(
                RECORDER_IS_THE_EXECUTOR,
                f"agent {card.id!r} would record the incidents it causes: the incident "
                "recorder may not be an executor",
            )
        if card.role is not None:
            if card.role not in _BY_KEY:
                raise RosterRefusal(ROLE_UNKNOWN, f"agent {card.id!r} is given role {card.role!r}")
            if card.status == STOPPED_WITH_OPEN_WORK and not card.acknowledged_by.strip():
                raise RosterRefusal(
                    STOPPED_AGENT_MOVED_SILENTLY,
                    f"agent {card.id!r} is stopped with open work and was moved to "
                    f"{card.role!r} with no acknowledgement; it stays where it is",
                )
    return Distribution(cards=tuple(cards))
