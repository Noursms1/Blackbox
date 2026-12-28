# BLACKBOX CHANGELOG

Release tags and test counts live here. Per-change entries, in plain language
with the commit each landed in, are in `/CHANGELOG.md` at the repository root.

| Version | Tag | Commit | Headline feature | Test count | Notes |
|---------|-----|--------|------------------|------------|-------|
| v0.1.0 | — | — | Legacy scan baseline | — | Initial release |
| v0.2.0 | — | — | Generic heuristic adapter | — | AdapterRegistry baseline |
| v0.3.0 | — | — | Scan + ledger + update_items | — | v0.3 storage/schema |
| v0.4.0 | — | — | SEC-SECRET detection / mapping | — | v0.4 ledger reasons |
| v0.5.0 | v0.5.0 / v0.5.1 | 3847db3 / 71c7555 | External repositories (gitrunner workspace, allowlist, archive zip-slip/bomb, safe path collector, schema v3) | 59 | Hardening fix 71c7555 (core.symlinks=false, process-group timeout kill) |
| v0.6.0 | v0.6.0 | dca61aa | Propose/verify sandbox (no apply) | 72 | Schema v4; sandbox temp copy; redacted patches; fingerprint diff verify |
| v0.7.0 | v0.7.0 | 7a24de8 | SEC-SECRET indirection whitelist + Java adapter (tree-sitter) | 94 | Schema Option A (no v5); SEC-SECRET fix in mapping.py; Java adapter via tree-sitter-java |
| v0.8.0 | v0.8.0 | 671cea7 | `repo apply` (operational, audited, reversible) + `repo propose`/`verify` CLI wiring | 138 | Schema v5 (applied_proposals); apply/rollback service; gitrunner allowlist wrapper; `--verify-timeout` |
| v0.8.1 | v0.8.1 | 3b6f559b | Patch: version alignment (0.8.1), propose/verify CLI, applied_id output, hooks test hardening | 147 | No schema change |
| v0.8.2 | v0.8.2 | 284ac0b | Docs-only: fix CHANGELOG v0.8.1 row (tag, test count) | 147 | Docs-only release. No code, schema, or test changes. |
| v0.8.3 | v0.8.3 | a1db839 | Bugfix: Sandbox writable by default + rollback tests writable + pytest pythonpath | 147 | Non-root test fixes; no changes to apply/rollback logic. |
| v0.8.4 | v0.8.4 | acb5da8 | Root guard: fail-fast on root env to prevent chmod false positives (tests-only) | 152 | Test-only; no production code. |


| v0.8.6 | v0.8.6 | 9c2c61b | Configuration examples are read (`.env.example`, `*.json.example`, `.env`); env-var credential names with a qualifier now match | 500 collected, 489 passing | Eleven failures on this checkout, all present before this change: the report-equivalence, ledger and regression goldens were recorded under /tmp/bb-repo and embed that path; `test_version_consistency` needs installed package metadata; `test_v113_phase0::test_write_sbom_refuses_a_document_the_validator_rejects` raises in sbom.py; `test_v110_changelog` requires a product commit since the last tag and so cannot pass at a tag |
| v0.8.7 | — | pending | The provenance contract: every number in the report carries one of four states, the measurement's identity is the analyser digest rather than the engine commit, and the capability matrix's numbers are classified by the same rule | 961 collected, 959 passing | Unreleased. Two failures on the checkout this was measured on, both present before the change: `test_version_consistency` needs installed package metadata, and the SBOM test needs the `sbom` extra. Measured on Python 3.10.12, outside the declared range. |

Test counts are totals (passed + skipped): v0.8.3 = 134 passed + 13 skipped; v0.8.4 = 139 passed + 13 skipped. All counts verified on non-root (Termux, Python 3.14).

v0.8.6 is the current release. All v0.8.x tags must not be modified. All v0.8.x tags must not be modified.
