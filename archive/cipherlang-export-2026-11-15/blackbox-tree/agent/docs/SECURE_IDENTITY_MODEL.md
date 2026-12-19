# SECURE IDENTITY MODEL — P1-Spec (Design Only)

**Mission lineage:** BLACKBOX-P1-SPEC-001 · **Baseline:** `6143350` · **Status:** PROPOSED spec (doc only) · **Gate 5:** CLOSED  
**Runtime/keys/migration/implementation:** NONE in this phase.

> **Authority & privacy rule.** This spec governs identity **design only**. It grants no execution rights and creates no identity. No PII, keys, or secrets are stored by this document. **Code and canonical docs win on conflict.**

## 1. Owner identity (decided)
- **Primary `owner_id` = UUIDv7, random, opaque, immutable.** Not derived from name/email/phone. Assigned once at owner enrollment. Stable across email/phone changes and rotations.
- **Email/phone are contacts, not identity.** Stored **encrypted at rest** (see `ENC_V1_SPEC.md`), access **owner-only**, every read audit-logged. No email/phone in `owner_id`, logs, audit payloads, or reports.
- `role_for`/permission derived from **membership/authorization records** (levels 0–4), never from identifier shape.

## 2. Lookup/derivation alternatives (decided)
| Approach | Use | Decision |
|---|---|---|
| **UUIDv7 (`owner_id`)** | Primary identity everywhere | **APPROVED (design)** |
| **HMAC-SHA256-server-secret(normalized email)** | Optional *sub-key lookup* for account matching (e.g. login email → owner) | Allowed only as auxiliary lookup; secret is server-side, rotated per policy, compared constant-time; **never** used as `owner_id`, never logged, never exported |
| **SHA256(email) raw** | — | **REJECTED** (low-entropy, dictionary/rainbow, permanent re-identification). Must never be used as identity or lookup key. |
| Email as identifier | — | **REJECTED** |

## 3. Privacy & retention
- Normalize email only for lookup (`strip().lower()`); keep original only inside encrypted contact record with owner purpose.
- Audit entries reference `owner_id` only (never email/phone/derived hashes).
- Contact changes (email/phone rotation, SIM-swap) never change `owner_id`; require email-verified change flow (per `OWNER_IDENTITY_DESIGN.md` intent, still DESIGN_ONLY).
- Retention/deletion: encrypted contact fields follow owner-set TTL + explicit delete; no silent retention beyond purpose.

## 4. Threat acceptance (documented)
- UUID compromise ⇒ re-issuance is disruptive; mitigate via enrollment controls + audit.
- HMAC sub-key compromise ⇒ lookup oracle risk; mitigate via secret rotation, rate-limit, constant-time compare, no logging.
- This spec does **not** authorize implementing identity stores, crypto, or auth changes. **MISSING implementation** until P2-equivalent identity phase is separately approved.
