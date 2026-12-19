# BIDIRECTIONAL ENGINE REPORT

_Cycle 2026-11-08T00:52:54Z (scheduler-driven)._

## Matrix (live execution)

| Language | Modernization | Compile | SHA-256 (modernized) | Status |
|---|---|---|---|---|
| Python | ✓ | py_compile PASS | 7f00633b…426b (prev) / latest in cycle | **PASS** |
| JS | ✓ | node --check PASS | d6f351ef…043(prev) | **PASS** |
| TS | ✓ | tsc --noEmit PASS | 353fd591…a_od (prev) | **PASS** |
| Java | ✓ | javac PASS | (see cycle-latest.json) | **PASS** |
| PHP | ✓ | php -l PASS | — | **PASS** |
| Rust | ✓ | rustc PASS | — | **PASS** |
| Go | ✓ | go vet PASS | — | **PASS** |

## Full JSON (authoritative per-cycle)
`


```json
{
 "ts": "2026-11-08T01:16:50Z",
 "mem_mb": 2381,
 "floor": 800,
 "results": {
  "python": {
   "language": "python",
   "blackbox_rc": 0,
   "modernized": true,
   "compile": "PASS",
   "sha256": "7f00633b661d27f40ac1b0c8530359735fb021d9901c1c070cc463b8311b426b",
   "status": "PASS"
  },
  "js": {
   "language": "js",
   "blackbox_rc": 0,
   "modernized": true,
   "compile": "PASS",
   "sha256": "d6f351ef19760e0a44faba7c937cb0949daa4efe57603948572d8f0de429b043",
   "status": "PASS"
  },
  "ts": {
   "language": "ts",
   "blackbox_rc": 0,
   "modernized": true,
   "compile": "PASS",
   "sha256": "353fd59195db0b4e70fa595b6929931de4176de23e758d14271891f9817a96da",
   "status": "PASS"
  },
  "java": {
   "language": "java",
   "blackbox_rc": 0,
   "modernized": true,
   "compile": "PASS",
   "sha256": "54da5d0f16e68df00575b170caa343c910865dc52b2c89ba18098cc1bc6c9535",
   "status": "PASS"
  },
  "php": {
   "language": "php",
   "blackbox_rc": 0,
   "modernized": true,
   "compile": "PASS",
   "sha256": "c2636b77b5c7504351a66958f14d4c02abf503b7cdf5328aeedc1d8e502541eb",
   "status": "PASS"
  },
  "rust": {
   "language": "rust",
   "blackbox_rc": 0,
   "modernized": true,
   "compile": "PASS",
   "sha256": "617871f77136567b9f430b7ab50613ff37a71873e8c19be497330f85a5d9af94",
   "status": "PASS"
  },
  "go": {
   "language": "go",
   "blackbox_rc": 0,
   "modernized": true,
   "compile": "PASS",
   "sha256": "2b8ae0d1d718ad60c9d97d7ffca2c327a01e5951fc3d33cbd88a3523770bc620",
   "status": "PASS"
  }
 },
 "regressions": [],
 "status": "PASS",
 "key": "manual",
 "sig": {
  "sig_prefix": "05a5b1ebca500a5e",
  "audit_i": 5524
 }
}
```
