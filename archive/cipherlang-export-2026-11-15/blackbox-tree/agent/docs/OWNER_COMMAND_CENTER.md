# OWNER_COMMAND_CENTER

Mission: AGENT-UNIVERSAL-DIRECTION-001 | Baseline `6143350` | DESIGN ONLY

## 1. Purpose

Single owner-controlled interface for directing missions end-to-end, exposing
nothing to ordinary subscribers: owner controls, workspaces and private missions
stay private.

## 2. Owner Capabilities (mission §10)

| Capability | Backing module |
|---|---|
| select / search participant | ParticipantRegistry.query() |
| recommend recipient | CommandRouter capability matching, with reasons |
| generate custom prompt | PromptEngine |
| edit prompt | PromptEngine.versioned_edit (new version, old retained) |
| save mission draft | MissionRegistry.draft() |
| approve / reject mission | MissionRegistry.approve/reject (signed record) |
| dispatch via verified channel | CommunicationAdapters.deliver |
| copy prompt for manual delivery | PromptEngine.export_text |
| track execution | ExecutionTracker (state jsonl live view) |
| inspect responses | ResultCollector inbox |
| compare submitted work vs mission | IndependentVerifier.report_comparison |
| request revision | new prompt version on same mission |
| cancel eligible missions | MissionRegistry.cancel (lifecycle rules) |
| approve integration / release | Level 3/4 approval flow only |
| unified mission history | MissionRegistry.timeline |

## 3. Shape (design target)

- v1: CLI over `agent/data/` + optionally the existing BLACKBOX web/app surface with
  owner session gating (existing owner-session pattern in web/app machinery).
- UI must not expose: other participants' credential material, other-subscriber
  data, internal agent workspace paths beyond owner's own, raw audit secrets
  (already none).
- Every owner action appends an audit entry (actor=owner).

## 4. Approval Records (forge-resistant)

`{mission_id, decision, level, scope_hash, approved_at, owner_sig}`
— appended to mission records + audit chain; approval cannot be fabricated by any
later automated step because the chain references the owner-authored record.

## 5. Non-Goals

- No multi-tenant features / no subscriber exposure.
- No autonomous mission approval by the AGENT under any configuration.
- No direct production control without the Level-4 gate being opened by the owner
  (it is CLOSED now by mission order).
