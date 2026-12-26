# Remediation policy

Status: core design, adopted. Nothing in this document widens what the tool
may do today. It states the rule the code must satisfy, and where the code
already satisfies it.

The product is legacy system intelligence: discovery, migration risk
assessment, a modernization roadmap, evidence for every conclusion, and
business impact. Automatic code conversion and system rebuilds are out of
scope for 0.8.5.

## The rule

Six stages, in this order. A stage may not run before the one it depends on.

| Stage | What it does | Permission |
| --- | --- | --- |
| Detect | Read the system and record what it found, with evidence | automatic |
| Propose | Write a candidate patch outside the source tree | automatic |
| Isolate | Copy the source to a sandbox and apply the candidate there | automatic |
| Validate | Re-analyse the sandbox and compare before and after | automatic |
| Approve | A named person accepts this exact patch against this exact base | mandatory approval |
| Apply | Change the original source | mandatory approval |

Rollback is a governed, logged action. It is not a fourth kind of permission;
it is an apply in the reverse direction and it is recorded the same way.

Analysis, detection, patch proposal and isolated validation are automatic.
Modifying the original source and applying a fix both require approval.

**Passing tests does not grant the right to apply a change.** A green suite is
evidence for the approver, never authority for the tool.

## Engines

Three engines, separate on purpose: analysis may never write, remediation may
never decide, and governance may never analyse. A single module that could do
two of these would collapse the boundary the permissions depend on.

### Analysis engine

`detector.py`, `adapters/`, `dependencies.py`, `symbols.py`,
`compatibility.py`, `graph.py`, `risks.py`, `quality.py`, `system.py`,
`priorities.py`, `modernization.py`, `reports.py`, `scanner.py`, `scan.py`,
and the ledger's read side (`ledger/store.py`, `ledger/engine.py`,
`ledger/mapping.py`, `ledger/reasons.py`, `ledger/export.py`,
`ledger/fingerprint.py`).

It reads only. `scanner.py` records `source_execution_performed: false` in
every report and the tool never imports the analysed code.

### Remediation engine

`repo/propose.py` (candidate patch), `repo/sandbox.py` (copy and isolation),
`repo/verify.py` (re-analysis of the sandbox), `repo/apply.py` (apply and
rollback), with `repo/workspace.py`, `repo/gitrunner.py`, `repo/archive.py`,
`repo/precheck.py` and `repo/service.py` as support.

It never decides whether a change is allowed. It asks governance, and
governance answers from a record.

### Governance engine

Today this is not a module. It is `ledger/state.py` (the allowed state
transitions), the `audit_log`, `proposals`, `verifications` and
`applied_proposals` tables in `storage.py`, and the confirmation flags in
`cli.py`. That is a state machine and an audit trail, not an approval system.

The governance engine must become its own module before the first apply path
is trusted with anything that matters.

## Capability today

Grounded in the code, not in intent.

| Capability | State | Where | What is actually true |
| --- | --- | --- | --- |
| Detect | exists | `scanner.py`, `detector.py`, `compatibility.py`, `risks.py`, `quality.py`, `system.py`, `graph.py` | Files, languages, symbols, dependencies, compatibility signatures, risk register, system overview, all with file and line evidence |
| Propose | exists | `repo/propose.py`, `proposals.evidence_json` (migration 9) | Writes a candidate patch outside the source tree, with the evidence an approver needs beside it: the files the patch touches, what the analysis says depends on them (resolved from the scan's own dependency rows, with the rows that name no file in the project counted rather than dropped), the base commit and the input contract, and the verification plan, including what that plan does not do. A real line edit only for `SEC-SECRET` items; every other reason code produces a template proposal with no code change. A `SEC-SECRET` proposal stores the intent, never a patch: migration 13 adds `source_path`, `source_line` and `source_sha256`, and `patch_path` is empty, so no file carries the value. The replacement is a kind from a closed enum, rendered per language and context only where a fixture shows the edited file still parses, and refused as `replacement_not_expressible` everywhere else - `docs/REMEDIATION-RENDERING.md` carries the matrix and the finding it exists for. Patch paths are validated; patch content is not reviewed |
| Isolate | exists | `repo/sandbox.py` | Source copied to a temporary tree, optionally read-only, symlinks not followed, source hash compared before and after. The copy is read under the same input contract as the source - a plain directory stays a plain directory, a working tree stays one - and the sandbox records which, so a caller can check it rather than assume it |
| Validate | exists | `repo/verify.py`, `baseline.py`, `delta.py` | Both sides are `baseline.from_tree` - the analyser, the tree, the items and what was not read - and the difference between them is `delta.compare`, the same baseline and delta that produce every other comparison in the product. The result is `fixed`, `not_fixed` or `regressed` from the delta's own labels, or `refused` when the comparison cannot be made (a different source kind, a changed analyser, an incomplete run, an item the comparison cannot place), with the reason recorded and never a pass. `repo/apply.py` refuses anything that is not `fixed`. It does not run the project's tests: a green suite is evidence for an approver, never authority for the tool |
| Approve | exists | `blackbox/governance.py`, `approvals` (migration 8) | A row naming the person, the patch digest, the base revision, the project and an expiry, written append-only with an `audit_log` row per decision; `--yes` remains the interactive confirmation and is no longer sufficient on its own |
| Apply | partial | `repo/apply.py` | Applies on a new branch `blackbox/apply/p<id>-i<item>-<sha8>` inside the workspace, records base sha, patch digest and source hashes in `applied_proposals`, and writes an `audit_log` row. Since migration 8 it refuses without an approval row that matches the patch digest and the base revision, and refuses before anything is written. Since migration 10 a verification records the proposal it verified and the patch digest, so the apply's lookups find a real row instead of only the ones a test wrote by hand, and a verification of a different patch is not counted as evidence for this one. It does not touch the original source tree and does not merge. A `SEC-SECRET` proposal has no patch file: the patch is materialised from the live file at validate and apply time, a file whose bytes no longer match the recorded digest refuses `stale_source` with no search for a nearby line, the detector runs again on the span, and the apply is atomic - a failure writes the original bytes back and refuses with `apply_failed_and_the_tree_was_not_restored` when the tree does not hash to what it hashed to before the mutation |
| Rollback | partial | `repo/apply.py` | `git reset --hard` to the recorded base sha on the apply branch, logged as `repo.rollback.applied`. Nothing re-verifies the resulting state |
| Audit trail | exists | `storage.py` `audit_log` | Every apply and rollback writes a row with actor, action, from and to values, and detail |
| Approval record | exists | `approvals` (migration 8), `blackbox/governance.py` | The table below, append-only, with the six rules enforced in `governance.require()` and a refusal reason per failure: `approval_missing`, `approval_patch_mismatch`, `approval_base_mismatch`, `approval_expired`, `approval_rejected`, `approval_not_an_identity` |

## The intent, and why no patch is stored

A patch for a secret carries the secret. A file is an artefact: it gets copied, backed up,
indexed, attached to a ticket, and read by whatever crawls the workspace next. So a proposal
for a `SEC-SECRET` item stores the **intent** instead - the replacement kind, its reference,
and the source it was made against - and the patch is built at validate and apply time from
the file as it is then, held in memory, and fed to `git apply` on stdin.

`blackbox/repo/intent.py` is the one place that builds it, and propose, verify and apply all
call it, so what is written and what is checked cannot drift apart. In order, it refuses:

- `stale_source` - the file's bytes no longer match the digest the proposal recorded. There
  is no search for a nearby line: a line that moved is a file that changed, and guessing
  which line was meant is how a tool edits the wrong one.
- `source_line_out_of_range` - the recorded line is not a line of this file.
- `secret_not_found` - the detector, run again on the span, finds no secret there. The
  proposal's word is not the check.
- `multiple_secrets_in_span` - the span holds more than one value; one intent replaces one
  value, and leaving the others behind would look like a fix.
- `replacement_not_expressible` - the (language, context) cell is not proved
  (`docs/REMEDIATION-RENDERING.md`).
- `output_does_not_parse` - the edited file does not parse in its own language.
- `proposal_patch_mismatch` - the materialised patch is not the patch the proposal's digest
  names.

The digest an approval names is the digest of the materialised patch, so an approval covers
exactly the bytes that will be applied. A masked view - the same change with the value
replaced - is what `--out` writes and what a report may show; it is not a patch, and verify
refuses it by name (`proposal_is_an_intent`).

What this does not do: a proposal that records a patch path is still read from that file, so
a caller who writes a patch by hand keeps the path it had. The tool no longer writes one.

## The approval record

Before an apply path exists, the shape of an approval is defined here so it
cannot be bolted on afterwards.

An approval is a row that says: this person accepted this exact patch, against
this exact base revision, for this project, and it is still valid.

```
approvals
  id
  created_at        when the approval was recorded
  project_id        which project
  action            apply | rollback
  target_type       proposal | applied_proposal
  target_id         the proposal or applied record the approval covers
  patch_sha256      the digest of the exact patch that was approved
  base_sha          the commit the patch was validated against
  scope             JSON: paths touched and item ids covered
  requested_by      the actor that produced the patch
  approved_by       the identity that accepted it
  decision          approved | rejected | expired
  decided_at
  expires_at
  note
```

Rules the apply path must enforce, in this order:

1. No approved row, no apply. A missing approval is a refusal, not a prompt.
2. The approval must match the patch digest and the base revision being
   applied. A changed byte or a moved base voids it.
3. An expired approval is a refusal.
4. `approved_by` is an identity from a governed source, not an environment
   variable and not the OS user of the process that happens to run apply.
5. Approvals are append-only. A decision is never edited; a new row supersedes.
6. Every decision writes an `audit_log` row with actor, action, from, to and
   the approval id.

The table exists from migration 8 and the apply path reads it. What is still not
governed: `approved_by` is an identity the caller supplies, and there is no directory
of governed identities yet, so the rule that it comes from a governed source is
enforced only negatively - a role, a placeholder, the environment and the process user
are refused.

## The tool's own output is part of the threat surface

Detection success and protection failure are two different results. An
artifact that finds secrets must not become the channel that leaks them.

A scan that finds a credential and then writes it into `report.json` has
succeeded at detection and failed at protection. Both results must be
recorded separately, and the second is the one that harms the client, because
the report is the file that gets emailed.

Therefore:

- Every emitted artefact is redacted at the point of writing, not at the point
  of detection: `report.json`, `report.html`, the CSVs, the dependency graph,
  the mermaid graph and the evidence index.
- The finding is kept with its file and line; the value is not. Hiding the
  fact to hide the value would be a second failure.
- A test fails if a known secret appears in any emitted file. That test is the
  control, not the intention.
- The same rule applies to any future artefact: a roadmap, a work item, a
  patch proposal, a log line. If the tool can put a secret in it, the writer
  redacts it.

This is the same family as the approval rule: the tool's own output is part of
the threat surface, and a control that is not enforced at the point of writing
is not a control.

## Business impact

The business impact of a risk is reported in three classes and never mixed:
what the analysis proved, what was inferred and the facts it rests on, and what
is unknown until the owner supplies it. Cost and downtime are never estimated.
`docs/BUSINESS_IMPACT.md` states the classes, the wording rules and the limit of
what "proven" means.
