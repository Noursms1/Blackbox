# Integration Decision (Phase 4.2)

## Decision: **GO (design-approved, not yet implemented)** — with scope lock

**Approved scope (MVP):** Adapter protocol + `rea-file_detector` stdlib plugin only (identification + SHA-256 + strings + sections). Heavy analyzers (`lief`/`pefile`/`capstone`/`androguard`) lazy + `NOT_SUPPORTED` evidence. Read-only, confined, timeout-isolated (existing policy).

**Why GO is still conditional:** this report approves the **design** (Plugin/Adapter per `integration_design.md`); implementation requires the design review to pass, and Termux ARM validation of any native dep before it lands. No code has been copied, imported, or vendored.

**NO-GO triggers (any one kills the integration):** a requirement to execute analyzed artifacts; a requirement to upload blobs externally; extending scope to Graph/APK-behaviour claims without new evidence; adding native deps without ARM verification.

**Explicit non-goals this phase:** no Graph, no new languages, no APK behaviour claims, no sandbox claims, no Phase-4.1 result changes (baseline untouched).
