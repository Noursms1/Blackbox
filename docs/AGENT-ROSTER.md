# The agent roster: ten roles, one gate, and what each may not do

The owner's rule for this page: an army without a roster is a number, and a
roster without a gate is names. So this is a contract first. It states what each
role owns, what it may not touch and what it emits; it states the one gate every
agent passes in both directions; and it names the tests that fail when the
contract is broken. The code is `blackbox/roster.py` and the guards are
`tests/test_v179_the_roster_is_a_contract_and_a_gate.py`. The reference is the
approved contract, and the test runs against it: a test that passes a behaviour the
contract forbids is the defect, and a test that fails a behaviour the contract requires
is the defect too. Changing the contract is the owner's decision, not the test's.

## Where this sits

The framework these roles belong to sits **above the engine**, is **optional**,
is **off by default**, and is **outside the measurement path**. Its job is a
natural-language query over the evidence index and the narrative of a report;
it is never a source of truth. Nothing in this repository is wired to it, and
nothing here should be wired to it before the owner chooses a model provider:
that decision is his and is still open. For the isolated government build the
rule is a **local model or no model**, because a cloud provider breaks the
isolation however clean the framework is.

`blackbox/roster.py` therefore imports no agent framework, no telemetry path and
no network module, and opens no file. `test_the_roster_imports_no_agent_framework_and_no_telemetry`
holds that as a property of the source, because a document that says "do not
import the devtools package" is a note, not a guard, and a note is the trap
rather than the fix.

## The ten roles

| Role | يملك | ممنوع يلمس | مخرجه |
| --- | --- | --- | --- |
| Scope registrar (`scope_registrar`) — مسجل النطاق | the program file, the authorised handles and the policy sentence for each step | the user's account and session; widening the scope | a site scope with its hashes |
| Planner (`planner`) — المخطط | splitting the task into steps, each step with its policy sentence | any execution; any network connection | a numbered step plan |
| Executor (`executor`) — المنفذ | executing one approved step in an isolated environment | a step without a policy sentence; modifying code; leaving the scope | a trace and a result with an exit status |
| Evidence collector (`evidence_collector`) — جامع الأدلة | hashes, times, captures, and binding each piece of evidence to its step | interpretation; judgement | an evidence pack with its identities |
| Claim builder (`claim_builder`) — باني الادعاء | wording a claim and binding it to its evidence | a claim without evidence; turning UNKNOWN into a success | a claim with its three-state verdict |
| Independent verifier (`independent_verifier`) — المتحقق المستقل | reproducing the claim or refusing it | modifying the claim so that it passes | an acceptance or a named refusal |
| Narrative writer (`narrative_writer`) — كاتب السرد | Arabic and English narrative from structured facts | a number of its own; a verdict of its own; secret bytes | text where every sentence is bound to evidence |
| Remediation proposer (`remediation_proposer`) — مقترح الإصلاح | a remediation intent only | a literal replacement string; applying anything | a proposal with its identity |
| Applier (`applier`) — المطبق | applying a verified proposal inside the sandbox | applying without a verification bound to the identity | a result or a named refusal |
| Incident recorder (`incident_recorder`) — مسجل الحوادث | failures, refusals and violations | hiding the record; rewriting the record | an append-only record |

Each row is a `Role` in `blackbox/roster.py`, with the same three fields as the
table, and `test_the_document_and_the_module_name_the_same_roles` fails if this
page and the module stop naming the same ten.

## The one gate, in both directions

### Entering

Four things are required before anything moves: **a permission, a scope, a
policy sentence, and an input identity**. Missing any one is a named refusal,
raised before the step runs - `test_an_executor_without_a_policy_sentence_never_reaches_the_engine`
passes a spy as the step's engine and asserts it was never called.

The policy sentence is not the agent's own words: it must be the sentence the
scope carries for that step, so an agent cannot write itself permission. A
permission names one role and one scope; a permission for another role or
another scope is refused rather than stretched.

The permission names the **agent** it is for and the **session** it was minted against,
and both are checked. A permission minted against a string rather than a session the gate
issued is refused as `minting_identity_not_a_capability`; a permission whose minting
session belongs to the agent it is given to is refused as `self_granted_permission`,
compared on the agent identity, because the same agent can wear two roles and a role
comparison would miss exactly the case that matters; a permission for another agent is
refused as `permission_not_for_this_agent`.

That check names a **declared** self-grant: the session says who minted, and the
permission says who it is for. It does not catch a permission carrying a disguised
minting identity - a session opened for another agent, or a capability obtained from
one - and no run of it establishes the absence of a self-grant.

On success the gate mints a **stamp** carrying the role, the step, the scope's
digest, the policy sentence, the input identity, the input hash and the time. A
stamp built by hand has the right fields and is still refused, because the gate
accepts only the stamps it minted - `stamp_not_issued`.

### Leaving

Every exit condition is a check, and every check has a name:

| Check | Refusal |
| --- | --- |
| every number a reader sees came from the engine before the model saw it | `number_not_from_the_engine` |
| a claim carries one of the three states | `verdict_unknown_state` |
| a claim that says SUPPORTED or REFUTED cites evidence | `claim_without_evidence` |
| every citation is an item in the pack | `evidence_not_in_pack` |
| model prose is never evidence | `model_prose_is_not_evidence` |
| UNKNOWN is never counted as a success | `unknown_turned_into_success` |
| UNKNOWN stays visible in the output | `unknown_hidden` |
| every narrative sentence cites evidence | `sentence_without_evidence` |
| no secret bytes appear in any output | `secret_in_output` |
| a proposal carries a replacement kind, never replacement text | `replacement_not_a_kind` |
| an apply carries a SUPPORTED verification bound to the proposal's identity | `apply_without_bound_verification` |
| the applier is not the agent that proposed that same proposal | `proposer_is_the_applier` |
| the gate has the proposal on its record, so a different proposer can be shown | `proposer_not_recorded` |
| an external output carries the gate's stamp | `external_output_without_stamp` |
| the stamp covers the bytes actually published | `stamp_does_not_match_output` |
| the record is appended, never edited | `record_is_append_only` |
| a judged claim leaves with a verification by another agent | `claim_without_independent_verification` |
| an UNKNOWN claim names no gap | `unknown_without_a_named_gap` |
| the permission is for another agent | `permission_not_for_this_agent` |
| a permission's minting party is a string, not a session | `minting_identity_not_a_capability` |
| a step entered before any plan was sealed | `plan_not_sealed` |
| a step entered that the sealed plan does not contain | `step_not_in_the_sealed_plan` |

The secret check is **known values, not patterns**: the gate is constructed with the
secret byte sequences it must never publish and refuses any output that contains one.
Its false negative is a secret the gate was never given, which passes. Its false
positive is a registered value that occurs innocently, which is refused. A gate built
on patterns has the opposite shape - a secret matching no pattern passes, and a pattern
hit that is not a secret is refused rather than redacted - and neither shape detects a
secret nobody has seen before.

The refusal set is closed: `roster.REFUSALS` is a `frozenset`, and
`test_every_refusal_in_the_closed_set_is_raised_by_a_fixture` fails when a code
has no fixture that raises it, or when a fixture raises a different code. A rule
nobody can trigger is a rule nobody can check.

### The proposer and the applier are two agents

An independent verifier protects against a wrong proposal. It does not protect
against a biased application, and the real risk is that whoever proposed is
whoever executes their own proposal. So the gate remembers which agent stamped
each proposal identity, and an applier stamping a result for that identity is
refused as `proposer_is_the_applier` when the two are the same agent. If the
gate has no stamped proposal under that identity, the difference cannot be
shown, and that is `proposer_not_recorded` rather than a pass.

An agent may be an executor and a proposer - the roles are per step, and the
same agent may act under either. What it may not do is apply its own proposal.
`test_an_executor_may_propose_and_another_agent_applies` holds the permitted
direction, and `test_an_applier_cannot_apply_its_own_proposal` holds the
refused one.

### Out

An external output leaves through `Gate.publish` and nowhere else. `Agent` has
no `publish`, no `send`, no `write` and no `emit_external`, and
`test_an_agent_has_no_road_out_of_the_roster` asserts their absence rather than
trusting the prose. A publication that is not a stamped, external narrative, or
whose bytes changed after the stamp, is refused.

A **judged** claim carried in a published narrative needs an independent verification,
and judged means both directions: a wrong claim can be a false negative as much as a
false positive, so `REFUTED` is verified like `SUPPORTED`. The `Verification` binds the
claim's identity, the verdict it reached and the evidence pack's hash, and its
`verifier` is an agent identity rather than a role, because the same agent may wear two
roles and a verifier that is the builder under another role has verified nothing.
Anything else is `claim_without_independent_verification`. An `UNKNOWN` claim is not a
judgement: it leaves without a verification and with its gap named
(`unknown_without_a_named_gap` when it names none).
`test_a_judged_claim_needs_a_verification_by_another_agent` holds both verdicts, the
same agent under another role, a verdict that disagrees and a pack that does not match,
and `test_a_cannot_determine_claim_publishes_with_its_gap_named` holds the other side.

### The record

Every entrance, every stamp and every publication is recorded with the role, the
agent's identity, the step, the input hash, the output hash and the time; a
refusal is recorded with its code. There is no `rewrite` and no `delete`:
`Gate.rewrite` exists only to raise `record_is_append_only`, so "the record
cannot be rewritten" is a property of the object rather than a promise in this
page.

The record is also a **hash chain**: each entry carries the digest of the entry
before it, and `Gate.verify_record()` walks the chain and raises
`record_chain_broken` at the entry that does not link. A function that refuses an edit
only helps someone who calls it; a chain shows the edit in the data, so an entry
rewritten by reaching the store - not by calling the gate - still fails to verify.
`test_the_record_is_a_hash_chain_and_an_edit_breaks_it` edits an entry in place and
proves the chain breaks, and names the entry it broke at.

What the chain proves is that no entry was **edited**. What it does not prove is that
no entry was **left out**: an agent that bypasses the gate leaves absence, not a line
saying it bypassed, and a record that is internally consistent can be missing the
entrance that matters. Two things close the absence, and both need something from
outside the record:

- **a plan sealed before the first step.** `Gate.seal_plan(steps)` seals the plan and
  its hash before anything runs, and `Gate.enter` refuses a step that is not in it
  (`step_not_in_the_sealed_plan`) or any step before a plan exists (`plan_not_sealed`).
  `verify_record` compares the entrances against the sealed plan in both directions: a
  plan step with no entrance is `step_without_entrance`, and an entrance the plan does
  not contain is `step_not_in_the_sealed_plan`.
  `test_a_step_with_no_entrance_is_named_against_the_sealed_plan` seals a two-step plan,
  enters one step and proves the other is named.
- **an external anchor taken on the plan and on the head.** `Gate.anchor()` returns the
  sealed plan's hash, the entry count and the record head to publish outside the
  process, into the run record. Taken on both, because a head written at the end by the
  same process proves the final chain and reveals nothing that was deleted before it was
  written; the plan was sealed first, so a deleted step is still named by it. A record
  truncated at the tail still verifies on its own; against the anchor it fails as
  `record_anchor_mismatch`.
  `test_the_anchor_is_taken_on_the_sealed_plan_and_the_record_head` removes the tail and
  proves the chain still verifies and the anchor does not, and that an anchor from
  another plan is refused too.

## Refusal denominators

One table, one partition: 41 codes, and every one of them is raised and fixtured in this
repository, so the other three groups are empty here and the total is their sum.
`test_the_refusal_table_is_a_partition` fails when this page and the sets disagree, when
a code sits in two groups, or when the total stops being the sum of the groups.

- total: 41
- raised and fixtured here: 41
- shared applier codes not raised here: 0
- waiting on an agent inventory: 0
- refused upstream by the policy reader: 0

| group | codes | count | of the total |
| --- | --- | --- | --- |
| raised and fixtured in this repository | `roster.REFUSALS` | 41 | 41 |
| the applier's four, not raised here | none: `replacement_not_a_kind`, `apply_without_bound_verification`, `proposer_is_the_applier`, `proposer_not_recorded` are all raised here | 0 | 41 |
| waiting on an agent inventory | none: `status_unknown`, `agent_duplicate`, `stopped_agent_moved_silently` are raised here by `distribute()` | 0 | 41 |
| refused upstream by the policy reader | none: `policy_sentence_not_in_scope` is raised here by the scope check | 0 | 41 |

The other repository is the one with groups it cannot raise: it has no applier and no
agent inventory, so four shared codes and three more are declared unraised there with
their reasons. This page states its own denominator rather than borrowing that one.

## The acceptance tests

| The owner's condition | The test |
| --- | --- |
| an executor moved without a policy sentence | `test_an_executor_without_a_policy_sentence_never_reaches_the_engine` |
| a narrative writer emitted a number that was not in its input | `test_a_narrative_writer_emits_a_number_that_was_not_in_its_input` |
| a claim was published without evidence | `test_a_claim_published_without_evidence_is_refused` |
| a secret appeared in any output | `test_a_secret_in_any_output_is_refused_without_repeating_it` |
| the devtools package was imported | `test_the_roster_imports_no_agent_framework_and_no_telemetry` |
| an external output left without the gate's stamp | `test_an_external_output_without_a_stamp_is_refused`, `test_an_agent_has_no_road_out_of_the_roster` |
| every action recorded with identity, input hash, output hash and time | `test_every_action_is_recorded_with_identity_hashes_and_time` |
| an applier applied its own proposal | `test_an_applier_cannot_apply_its_own_proposal` |
| an entry was rewritten after it was recorded | `test_the_record_is_a_hash_chain_and_an_edit_breaks_it` |

## Distributing the agents that exist

The owner's numbers: **18 agents exist, 8 have no role yet, and 3 are stopped
with open work.** The rules that follow from his sentence are mechanisms in
`distribute()`:

- an agent with no role stays unassigned, and the count is reported rather than
  filled - `test_the_unassigned_stay_unassigned_and_the_count_is_reported`;
- an agent stopped with open work is not moved into a role without the record
  that acknowledges it - `stopped_agent_moved_silently`, and
  `test_a_stopped_agent_with_open_work_is_not_moved_silently` holds both
  directions;
- a role outside the roster, a status outside the two, and a duplicate identity
  are refused by name.

Two assignments are settled and one is deliberately open:

- **The incident recorder must be owned by an existing agent before the roster
  goes live, and never by an executor.** The gate records automatically, but
  somebody has to own reading the record and closing incidents, and the agent
  whose step caused an incident cannot be the one who decides it is closed.
  `distribute()` refuses an agent that holds both roles as
  `recorder_is_the_executor`, and `ready_for_live()` names
  `incident_recorder_unowned` while the role has no owner.
- **The narrative writer waits for the model-provider decision.** `ready_for_live()`
  reports `narrative_writer_unowned_provider_decision`, and that wait is correct
  rather than a gap to close: assigning the role before the provider is chosen
  would decide the provider by accident.

What this page does not carry is the eighteen names. They live in the agent
framework's own tree, not in this repository, and a list typed here from memory
would be a claim with no evidence behind it - which is the thing this roster
exists to refuse. The distribution is fed from a registry of `AgentCard`s and
its counts are computed; filling that registry is the step that needs the
framework's own inventory, and until then the roster says 18/8/3 because that is
what the owner said, not because this file counted them.

## What this gate is, and what it is not

Said plainly, because a page that implies a sandbox is worse than no page:

**This is mechanics inside a Python process.** An agent that can write code can
go around every check here - it can import the module and not call it, build its
own stamp-shaped object, write its own record, or open a socket in one line.

**The permission is minted by a callable in this process.** A role that imports this
module can construct a `Permission` and open a session for itself, so the check cannot
stop a self-grant that arrives that way. What it stops is the permission that is
forgotten, borrowed, minted against a string, or whose minting session belongs to the
agent it is given to. That last one is a **declared** self-grant: a session opened for
another agent, or a capability obtained from one, is a disguised minting identity and
this check does not catch it, and no run of it establishes the absence of a self-grant.
Until the mint lives in a coordinator process outside the agent's process, a permission
is a record of who stood behind it, not a boundary. That coordinator is the named
requirement for wiring the framework to a provider, and `ready_for_live()` reports
`grant_mint_outside_the_agent_process` until it exists.

What the roster prevents is **accidental transgression**: the step that forgot its
policy sentence, the narrative that invented a number, the claim with no evidence, the
secret pasted into an output, the agent applying its own proposal. What it does is
**name the transgression that passes through it**: an action that reaches the gate and
breaks a rule is refused by name and recorded, and the chain makes an edited entry
visible in the data. A bypass that never calls the gate leaves no line at all - absence,
not a confession - and that is what the sealed plan and the anchor exist to reveal. It
does not stop the agent.

**Real isolation comes from process boundaries and permissions**, not from this
module: separate processes, separate filesystems, a container, an operating
system user with no rights beyond its job, and credentials that carry only what
the task needs. Tonight's demonstration was the other direction: an
admin-scoped token in the vault did what its scope allowed, and no rule in this
page would have stopped it. The gate's job is to make the ordinary path the
safe one and to name the transgression that passes through it; the boundary's job is to
make the bypass impossible, and the boundary is not this file.

## What this does not do

- It does not call a model, choose a provider, or deploy an agent. The provider
  is the owner's decision and the roster is written so that decision does not
  block it.
- It does not prove anything about a provider that has not been chosen. What it
  proves is that the contract holds inside this repository: the roles are the
  ten, the gate refuses by name, and the refusals are testable before an agent
  exists to break them.
- It does not close the OTEL question. The seal measured on the sidecar - a code
  property, not an environment variable - is a separate guard on the sidecar's
  own source; this page only keeps the roster module from acquiring the import.
- Two readings this page had to make, stated so they can be corrected rather
  than discovered: the number rule scans the text of a narrative, a claim, a
  verification and a result, because a plan's step numbers and a trace's
  counters are the structure of the artefact rather than a figure a reader takes
  as measured; and "stopped with open work" is a status, not a role, so a
  stopped agent with no role is counted as unassigned as well as stopped.
