# MISSION_CONTEXT_MANAGEMENT

Mission: AGENT-UNIVERSAL-DIRECTION-001 | Baseline `6143350` | DESIGN ONLY

## 1. Purpose

Retain useful mission context without confusing unrelated work, and control context
flow so that recipients receive exactly the context they need — never private data,
credentials or other projects' information.

## 2. Context Store (per project)

Persistent, project-scoped records stored under `agent/data/context/<project_id>/`:

| Record | Content |
|---|---|
| architecture | verified summaries (maps to PROJECT_MAP/ARCHITECTURE docs) |
| participants | capability snapshot per project association |
| mission_decisions | accepted/rejected changes with rationale |
| outstanding_tasks | live subtask index |
| known_failures | failure families + learnings |
| test_results | latest verified test evidence per suite |
| integration_status | verified channel matrix |
| owner_approvals | approval records (signed, hashed) |
| restrictions | project-specific hard rules |

Derived only from verified state or owner-authored content, not from raw chat.

## 3. ContextResolver (proposed module)

`ContextResolver.for_mission(mission) -> MissionContext` — pulls only records relevant
to `{project_id, participants, capability tags}`. Views are computed lazily and
cached per mission. Cross-project retrieval returns DENIED (PermissionGuard), not
empty results, so the failure is visible.

## 4. Isolation Rules (mission §11)

- No cross-project data leakage → per-project directories, path checks analogous to
  `factory._safe_workspace` (resolve + relative_to).
- No unauthorized agent reuse → participant capability grants are project-scoped.
- No cross-organization task execution → scope_hash bound into mission envelope.
- Company project independence: mission belongs to exactly one project id or one
  explicitly authorized global id; "global" projects require separate approval.

## 5. Redaction Boundary (before anything leaves)

What may leave the project to a recipient: mission brief, public/allowed technical
context, task-relevant file lists and hashes.
What may never leave: credentials/tokens/private notes, other projects' data,
owner identity internals (per OWNER_IDENTITY_DESIGN), unapproved escalations.
Redaction final pass on every outbound prompt + envelope (registry redaction list
reused: password, token, secret, otp, api_key + path-based rules).

## 6. Memory Hygiene

Outstanding tasks reference mission records by id (no copy drift). Retired context
is archived, not silently deleted (append-only discipline).
