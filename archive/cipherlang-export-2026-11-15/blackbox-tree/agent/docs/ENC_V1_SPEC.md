# ENC-V1 SPEC — P1-Spec (Design Only)

**Mission lineage:** BLACKBOX-P1-SPEC-001 · **Baseline:** `6143350` · **Status:** PROPOSED spec (doc only) · **Gate 5:** CLOSED  
**Implementation/keys/migration:** NONE. No keys generated or stored.

> **Authority rule.** Envelope/management **design only**. No ciphertext, keys, or secrets are produced by this document. **Code and canonical docs win on conflict.**

## 1. Format (envelope, versioned)
```text
ENC-V1 { version:"1", alg:"AES-256-GCM | ChaCha20-Poly1305" (AEAD only),
         nonce (unique per record), salt (optional KDF), key_id,
         aad: { owner_id, purpose, scope, doc_id }, ciphertext, tag }
```
- AEAD only; no unauthenticated modes. `aad` binds ciphertext to `owner_id`/purpose/scope.
- **Versioned**: `version`, `key_id` for rotation/re-wrap; migrations are explicit, audited, owner-approved (none in P1).

## 2. Keys
- 256-bit random DEKs; HKDF from master key **only** via approved KDF; `key_id` opaque identifier (no raw key in metadata).
- Master key lives in owner-only local store (OS keychain/keyring preferred); **never** in `agent/data/`, `agent/workspace/`, logs, reports, or network.
- Rotation: new `key_id` + re-wrap; old key retired per policy; audit records `key_id` changes without secret material.
- Password-derived keys (if ever) require Argon2id/scrypt with per-credential salt; no double/weak KDF.

## 3. Local decrypt & excerpt sharing (owner-consent gated)
- Decrypt **locally on-device** within owner session; key never leaves device.
- Sharing = **minimum excerpt only** (file/scope narrowed) + secrets/PII redaction + **explicit owner consent per share** (per LLM/recipient/scope); default deny.
- External LLM/recipient = non-local channel ⇒ separate explicit consent + retention/use policy; no full-file or bulk export by default.
- Audit (append-only): `owner_id, key_id, purpose, scope, excerpt fingerprint, destination class, timestamp` — **never** raw plaintext/secrets/keys.

## 4. Prohibitions
No keys/secrets in `agent/workspace/`; no keys in logs/reports; no sharing without consent+scope; no silent re-encryption/migration without owner approval. **MISSING implementation** until P2 is separately approved.
