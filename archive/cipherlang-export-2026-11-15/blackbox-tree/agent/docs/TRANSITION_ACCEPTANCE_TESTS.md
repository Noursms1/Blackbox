# TRANSITION ACCEPTANCE TESTS — P1-Spec (Design Only)

**Mission lineage:** BLACKBOX-P1-SPEC-001 · **Baseline:** `6143350` · **Status:** PROPOSED test design (doc only) · **Gate 5:** CLOSED  
**Tests execution:** NONE in this phase; design targets for P2+ (isolated/tempdir, no protected writes, no external network).

> **Authority rule.** Test **design only**. Passing criteria become gates for P2+. **Code and canonical docs win on conflict.**

## 1. Families (positive + negative, each mandatory)
| Family | Positive | Negative (must deny/block) |
|---|---|---|
| Identity/privacy | UUID lookup; contact change keeps `owner_id`; HMAC-subkey mismatch denied | SHA256(email) rejected; email in logs/audit rejected; cross-owner lookup denied |
| Isolation (workspace/web) | traversal blocked; cross-tenant 403/404; anon 401 (existing) | symlink/TOCTOU escape; cross-project context leakage |
| ENC-V1 | AEAD round-trip; rotation re-wrap; tamper/wrong-key rejected | no raw key/plaintext in logs/workspace; replayed nonce rejected |
| Key Inspection | metadata list/fingerprint correct | secret bytes in output/log (zero tolerance) |
| Excerpt sharing | minimized+redacted excerpt + consent ⇒ allowed+audited | no-consent ⇒ denied; full-file/bulk export rejected; external LLM without separate consent rejected |
| Rollback | ENC/key rollback restores prior readable state; workspace manifest integrity holds | partial rollback cannot expose secrets or silently downgrade |
| Regression | existing **7 agent tests green**; HEAD/baseline preserved; no Fabric POST from UI | any regression blocks merge/P2 |
| Gate/audit | `COMPLETED!=VERIFIED`; Gate≠open; append-only chain verify passes | auto-open/approval escalation via prompt; history rewrite attempt blocked |

## 2. Evidence & verdicts
Each family reports `PASS/FAIL` with command output/hashes; no expectation-only PASS. **No runtime/dispatch tests** until substrate (P5/UP-U) is separately approved.
