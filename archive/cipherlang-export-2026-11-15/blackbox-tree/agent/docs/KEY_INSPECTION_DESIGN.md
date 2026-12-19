# KEY INSPECTION DESIGN — P1-Spec (Design Only)

**Mission lineage:** BLACKBOX-P1-SPEC-001 · **Baseline:** `6143350` · **Status:** PROPOSED spec (doc only) · **Gate 5:** CLOSED  
**Implementation/runtime:** NONE. Read-only descriptive inspection **only**; never shows secret material.

> **Authority rule.** Design only; requires ENC-V1 (`ENC_V1_SPEC.md`) and identity model (`SECURE_IDENTITY_MODEL.md`). Inspection grants no decrypt/share rights. **Code and canonical docs win on conflict.**

## 1. Purpose
Owner-only health/rotation view for keys under ENC-V1: inventory, freshness, rotation due, failure counts — **metadata only**.

## 2. Fields (per key)
- `key_id`, `alg`, `created_at`, `expires_at`, `holder: owner_id`, `purpose/scope`, `status {active|rotating|revoked|expired}`, `last_inspection`, `failure_count`, `fingerprint` (non-reversible, e.g. truncated SHA-256 of public key material only).
- **Never displayed:** raw secret/key bytes, plaintext, decrypted content, tokens.

## 3. Operations
- **Read-only** inspect/list/verify metadata; rotate/revoke require separate owner authorization + audit.
- Disabled/unavailable state when ENC-V1 absent (no fake “healthy”).

## 4. Tests (design targets, P2+)
Negative: secret bytes never appear in any inspection output/log (grep-proof); unauthorized role ⇒ denied; expired key flagged, not silently usable.
