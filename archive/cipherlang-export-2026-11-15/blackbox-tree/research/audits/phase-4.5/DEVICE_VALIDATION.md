# Device Validation — Handset Command (Phase 4.5 closure)

**Environment check first (on Termux):**
```bash
uname -m; python3 --version; ls /data/data/com.termux/files/usr/bin/python3
# expect aarch64 + 3.12.x + real Termux binary
```

**Full matrix (one command):**
```bash
python3 scripts/termux_validate.py
# writes:
#   research/audits/phase-4.4/raw/device_environment.json  (fingerprint + gates)
#   research/audits/phase-4.4/raw/device_benchmark.json    (10KB/100KB/1MB + 100/1000 files)
#   research/audits/phase-4.4/raw/device_quality.json      (SHA-256 / byte offsets / hash)
#   research/audits/phase-4.4/raw/device_security.json     (traversal/symlink/malformed)
```

**Expected classification (do not force PASS):**
- `VERIFIED` → matrix runs (results land in 4.4 raw).
- `ENVIRONMENT_UNVERIFIED` → env mismatch, matrix blocked (informational).
- `FAIL (spoof)` → env spoofing detected; exit 2.

**Collectors to paste back for the gate:** the four JSONs above (or `sha256sum` + a `--strict --timeout 15` demo scan).

## Results taxonomy (per spec)
| Lens | On this container | On Termux (handset) |
|------|-------------------|---------------------|
| Environment | NOT PERFORMED | (pending) |
| Runtime/deps | PASS (3.12.3 + ABI 0.26.0 + 8 grammars) | (pending) |
| Functional (Unicode/CRLF/malformed) | PASS | (pending) |
| Performance | PASS (100 files 0.36s; 1000 files 7.79s) | (pending) |
| Security | PASS (Container) | (pending) |
| Regression | PASS (64/64) | (pending) |
