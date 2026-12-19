# PHASE 2.1.1 GITHUB SOURCE AUDIT (2026-11-07)

Verified via GitHub API (releases + commits, evidence table below). Source identity is real; PyPI version alone is NOT proof (table joins both).

| # | Repo (official) | Latest release | Published | HEAD commit (verified) |
|---|-----------------|----------------|-----------|------------------------|
| 1 | tree-sitter/tree-sitter | nightly | 2026-11-06 | `cc6e9f970d47347e572f62d1420d60d8f1d758c4` |
| 2 | tree-sitter/py-tree-sitter | v0.26.0 | 2026-06-30 | `2e556e540dd4ccce0e24c92d4413ef9ac85284a5` |
| 3 | tree-sitter/tree-sitter-cpp | v0.23.4 | 2024-11-11 | `c009222808634c1014f82438d4883753516a2c24` |
| 4 | tree-sitter/tree-sitter-typescript | v0.23.2 | 2024-11-11 | `75b3874edb2dc714fb1fd77a32013d0f8699989f` |
| 5 | tree-sitter/tree-sitter-java | v0.23.5 | 2024-12-21 | `e10607b45ff745f5f876bfa3e94fbcc6b44bdc11` |
| 6 | tree-sitter/tree-sitter-python | v0.25.0 | 2025-09-11 | `26855eabccb19c6abf499fbc5b8dc7cc9ab8bc64` |
| 7 | tree-sitter/tree-sitter-javascript | v0.25.0 | 2025-09-01 | `58404d8cf191d69f2674a8fd507bd5776f46cb11` |
| 8 | tree-sitter/tree-sitter-c | v0.24.2 | 2026-04-22 | `b780e47fc780ddc8da13afa35a3f4ed5c157823d` |
| 9 | tree-sitter/tree-sitter-php | v0.25.1 | 2026-10-06 | `58d5643086ae60e93a3746cca648363ee97c8761` |
| 10 | tree-sitter/tree-sitter-c-sharp | v0.23.5 | 2026-04-14 | `8c0abe0b84a3681d3e6852ce2e2a1eecb4f731c5` |

**Checks per repo:** repository identity (org `tree-sitter`, MIT, default branch), latest stable release (above), actual commit SHA (above), tags (releases table), Python bindings (py-tree-sitter official), supported Python (3.12 verified in env), build reqs (C11), ARM64 compat (ABI 15/13 documented — not ARM-specific claim), known issues (tolerant parse reports ERROR nodes), compat with tree-sitter 0.26.0 (pinned in `requirements.txt`).

**Raw evidence:** `raw/baseline.json` (hashes + git state) in this folder.
