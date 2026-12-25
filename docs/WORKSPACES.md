# Workspaces and systems

Status: written 25 December 2026 against `10ed8332`, after the design was
accepted as the working basis. The two questions marked **owner** below are open
and are not decided by anything in this repository.

This is item 1 of section two of `docs/PROGRAMME.md`, and it settles five things
the item asks for. What it is not: a capability. The layer exists as a schema and
an adoption path, with no workspace surface, no service enforcing a permission
and no second system read, so the enterprise gate is exactly where it was.

## 1. What a workspace is

A tenancy and lifecycle boundary. It holds an identity, a label that keeps its
history, its members, and the systems it contains. It holds no findings, no file
rows, no counts, no denominators and no baseline: every number a reader calls a
number lives in evidence, and the workspace reaches it by traversal.

Rejected: a workspace as a scan target, which is what `projects` is today. It
collapses the container into the evidence, makes "two systems in one workspace"
impossible without re-scanning both, and gives item 8 a container whose identity
is the thing being deleted.

Rejected: one database file per workspace. It fragments the audit log of item 3
into one log per file, makes an install-wide restore a multi-file transaction,
and buys nothing for tamper evidence, since whoever holds the file holds the log.

The store is one database per install and `workspace_id` on every row that
belongs to a workspace (migration 7 in `blackbox/storage.py`). A deletion or an
export for one workspace is a filtered operation with a completeness count over
the thirteen tables a deletion has to reach.

The word was already taken twice: `blackbox repo add` creates a "repository
workspace" under `BLACKBOX_HOME/workspaces/`, and `projects.workspace_path` is
that checkout. The checkout keeps its behaviour and its help text changes to
"repository source"; "workspace" is the container.

## 2. How a system is identified

A system is the subject: one boundary, one owner, one or more sources, and a
language set that is measured rather than declared. Its id is assigned
(`sys_` plus 32 hex characters) and derived from nothing that can change.

Three identity keys exist in the tree, and each fails differently:

- **the project name.** `projects.name` is unique, and `get_or_create_project`
  overwrites `root_path` when the name matches, so a move is absorbed silently
  while a rename makes a second project. The name is also inside the frozen
  evidence: `Baseline.body()` hashes `project` into `baseline_id`, so a rename
  changes the id of every baseline taken under the old name, and
  `_refuse_if_not_comparable` refuses the pair with `different_project`.
- **the path hash.** Owner facts are stored against `sha256(resolve(path))[:16]`
  (`blackbox/ownerfacts.py`), so a move orphans every answer.
- **the tree digest.** A snapshot, not a subject: it moves on every commit.

Rejected: identity as the name, and identity as the path, and identity as any
content hash. Each is one of the three failures above.

What survives, in code: a rename writes an alias row and touches nothing else
(`rename_system`); a move closes the source row and opens a new one, keeping the
old (`move_source`). Owner facts must be re-bound to the system id by a recorded
act and are never re-hashed; an answer nobody re-binds stays unanswered and is
printed as NOT PROVIDED.

**Owner, open.** A baseline's comparability rule is decision 20, and it compares
two project names. Narrowing it so that a binding to the same system decides
comparability is the owner's, and until he rules a rename produces a false
refusal that is a known and stated defect rather than something worked around
here. Nothing in this layer changes `blackbox/delta.py`.

## 3. Who can see a workspace

The invariant: **a system belongs to exactly one workspace.** It is a column, not
a join table, so there is no way to put a system in two. Under it, workspace
membership is enough to prove gate 6's exit condition, because no system is
shared and therefore no path crosses from one workspace into another. Everything
inside a workspace is visible to its viewers.

Three permissions: `read`, `run`, `administer`. Three role bundles: viewer,
runner, admin. Answering an owner fact sits with `administer`, because a fact
moves the impact level a report prints; whether it deserves its own permission is
open and reversible in one line.

Principals are rows (`user` or `service`), not free text, because item 2 binds
every action to an identity, item 3 needs an actor that is not an empty string,
item 4 needs a scheduler that runs as a principal, and item 8 needs an authority
to delete. An action with no identity is refused by name (`no_identity`), never
run as a default user.

**Owner, open.** SSO needs an outbound connection to an identity provider, and
constitution rule 5 forbids an outbound connection by default in every edition.
The requirement, with no vendor named: authenticate a human against an external
IdP; carry a stable external subject that maps to exactly one principal; prove the
mapping is 1:1 and that no local password exists for a federated principal; map
claims or groups to the three roles with a default of deny; and treat the IdP
connection as the one configured, documented, switch-off-able exception, with the
destination written into the run's record. Whether that exception is acceptable,
and what the isolated edition does with no network, are the owner's. No provider
is named here and `principals.external_ref` is null until he rules.

## 4. The boundary between a workspace and a scan

A scan is evidence: one execution over a snapshot of a source, belonging to that
source and never to a workspace. The chain is workspace, system, source,
snapshot, run, evidence, and a baseline is a frozen run and stays immutable. A
scan may exist with no workspace at all, so the single-user CLI and the isolated
edition carry no container they do not need; such evidence is `unbound` and is
never shown as though it belonged to a workspace.

Rejected: a workspace as a group of scans (a container whose identity is a list
of runs cannot survive a run being deleted, and retention becomes circular).
Rejected: a scan that must name a workspace (it forces tenancy on a run that has
none).

The refusals this layer names:

| Refusal | When |
| --- | --- |
| `cross_system_comparison` | the two sides belong to different systems. Today's `different_project`; the identity that survives a rename is what makes it fire only on a real difference |
| `denominators_differ` | the same system read under two contracts or two denominator bases (`different_source_kind` already refuses the first half) |
| `system_total_not_defined` | a request to add up sources whose bases are not the same |
| `workspace_delete_incomplete` | a deletion that could not remove everything it enumerated (item 8's refusal, stated here because the container is what a deletion targets) |
| `evidence_already_bound` | one baseline, report, export or SBOM bound to a second system |
| `permission_denied`, `no_identity` | an action without the permission, or without a principal |

## 5. The evidence already produced

Four shapes, adopted without being rewritten:

1. **The database.** Migration 7 is additive only: `principals`, `workspaces`,
   `workspace_aliases`, `memberships`, `systems`, `system_aliases`,
   `system_sources`, `evidence_bindings`. No column above it is altered and no
   existing row changes meaning. A system carries `legacy_project_id`, unique, so
   one project is one system.
2. **Baselines on disk.** Bound by `baseline_id` and the file's sha256. The body
   is not touched, so the id is not touched, and `Baseline.load`'s refusal of a
   body that does not match its id is what makes adoption a check.
3. **Reports, exports and SBOMs.** Bound by sha256, never by
   `analysis.project_path`, which is an absolute host path and not an identity.
4. **The demo's job directories.** Not adopted: keyed by a token, with no actor
   and no tree identity, so adopting them would manufacture provenance.

Adoption is an act by an admin, recorded in the audit log, idempotent, and it
refuses a second binding of one evidence id. A project nobody adopts is
`unadopted` and reported as unadopted; nothing is auto-assigned to a default
workspace, because that writes an attribution nobody made.

Rejected: rewriting baselines to carry a system id (it breaks decision 16 and
invalidates every earlier comparison). Rejected: a default workspace at migration
time. Rejected: starting clean (a baseline that cannot be compared with anything
is not a migration).

## What is built, and what is not

Built: migration 7, `blackbox/workspaces.py` (principals, workspaces,
memberships, systems, aliases, sources, adoption, the permission check), and
`tests/test_v166_workspaces.py` (17 cases), which includes the four assertions
the series owes: no pre-existing row changes, both baseline ids are what they
were, the delta between two adopted baselines is unchanged, and every legacy
project is either adopted or named unadopted.

Not built, and not started: a workspace surface, a service enforcing a
permission, per-system access control, retention or deletion, a scheduler, SSO,
and items 2 to 10 of section two. The layer writes no row of the engine's own
tables and changes no analyser, so no count in `docs/CAPABILITY-BASELINE.md`
moves.
