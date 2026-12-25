# The agent roster: ten roles, one gate, and what each may not do

The owner's rule for this page: an army without a roster is a number, and a
roster without a gate is names. So this is a contract first. It states what each
role owns, what it may not touch and what it emits; it states the one gate every
agent passes in both directions; and it names the tests that fail when the
contract is broken. The code is `blackbox/roster.py` and the guards are
`tests/test_v179_the_roster_is_a_contract_and_a_gate.py`. Where the two disagree
the test is wrong, because the test is what runs.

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
| an external output carries the gate's stamp | `external_output_without_stamp` |
| the stamp covers the bytes actually published | `stamp_does_not_match_output` |
| the record is appended, never edited | `record_is_append_only` |

The refusal set is closed: `roster.REFUSALS` is a `frozenset`, and
`test_every_refusal_in_the_closed_set_is_raised_by_a_fixture` fails when a code
has no fixture that raises it, or when a fixture raises a different code. A rule
nobody can trigger is a rule nobody can check.

### Out

An external output leaves through `Gate.publish` and nowhere else. `Agent` has
no `publish`, no `send`, no `write` and no `emit_external`, and
`test_an_agent_has_no_road_out_of_the_roster` asserts their absence rather than
trusting the prose. A publication that is not a stamped, external narrative, or
whose bytes changed after the stamp, is refused.

### The record

Every entrance, every stamp and every publication is recorded with the role, the
agent's identity, the step, the input hash, the output hash and the time; a
refusal is recorded with its code. There is no `rewrite` and no `delete`:
`Gate.rewrite` exists only to raise `record_is_append_only`, so "the record
cannot be rewritten" is a property of the object rather than a promise in this
page.

## The acceptance tests

| The owner's condition | The test |
| --- | --- |
| an executor moved without a policy sentence | `test_an_executor_without_a_policy_sentence_never_reaches_the_engine` |
| a narrative writer emitted a number that was not in its input | `test_a_narrative_writer_emits_a_number_that_was_not_in_its_input` |
| a claim was published without evidence | `test_a_claim_published_without_evidence_is_refused` |
| a secret appeared in any output | `test_a_secret_in_any_output_is_refused_without_repeating_it` |
| the devtools package was imported | `test_the_roster_imports_no_agent_framework_and_no_telemetry` |
| an agent bypassed the gate for an external output | `test_an_external_output_without_a_stamp_is_refused`, `test_an_agent_has_no_road_out_of_the_roster` |
| every action recorded with identity, input hash, output hash and time | `test_every_action_is_recorded_with_identity_hashes_and_time` |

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

What this page does not carry is the eighteen names. They live in the agent
framework's own tree, not in this repository, and a list typed here from memory
would be a claim with no evidence behind it - which is the thing this roster
exists to refuse. The distribution is fed from a registry of `AgentCard`s and
its counts are computed; filling that registry is the step that needs the
framework's own inventory, and until then the roster says 18/8/3 because that is
what the owner said, not because this file counted them.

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
