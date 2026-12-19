# Termux Device Acceptance (Phase 4.4)

**Status: PRE-FLIGHT ONLY.** No device run has occurred. Per spec: no PASS before real handset results; Desktop numbers are never presented as Termux.

## Tooling (verified present)
- `scripts/termux_validate.py` — full matrix runner (env + 10KB/100KB/1MB/2MB + 100/1000 files + edge UTF-8/Unicode/CRLF + security traversal/symlink/malformed). Off-Termux it writes `NOT PERFORMED` honestly (verified just now).
- `requirements.txt` present; `.venv/bin/python -c "import tree_sitter"` check passes in this container.

## Termux execution (on the real phone — commands to paste)
```bash
# in Termux, inside the project dir:
pkg install -y python3
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
python3 scripts/termux_validate.py
# expectations:
cat research/audits/phase-4.4/raw/device_environment.json  # uname, Python, ABI, grammars
cat research/audits/phase-4.4/raw/device_benchmark.json    # 10KB..2MB, 100+1000 files (times, methods, mem)
cat research/audits/phase-4.4/raw/device_quality.json     # SHA-256, byte offsets, unicode/crlf, evidence
cat research/audits/phase-4.4/raw/device_security.json    # traversal/symlink/malformed/cleanup
```
No network, no uploads; outputs are local JSON only.

## Raw evidence (this session — pre-flight)
| File | Status |
|------|--------|
| `raw/device_environment.json` | NOT PERFORMED (container run; on-Termux run pending) |
| `raw/device_benchmark.json` | NOT PERFORMED |
| `raw/device_quality.json` | NOT PERFORMED |
| `raw/device_security.json` | NOT PERFORMED |

## Security checklist mapping (to execute on device — documented, not run here)
Path traversal (symlink → outside), malformed/hung subprocess (timeout kill + cleanup), temp-file hygiene, read-only reads. All re-runnable via the tool; results land in `device_security.json`.

## Final gate (device perspective)
| Check | Status |
|-------|--------|
| Real device run | NOT PERFORMED |
| Benchmark on device | NOT PERFORMED |
| Edge provenance on device | NOT PERFORMED |
| Security on device | NOT PERFORMED |
| **Device acceptance** | **NOT PERFORMED — no PASS claimed** |

Without the four files filled from a real Termux run, **the overall Release Gate stays B (CONDITIONALLY READY)**. This report explicitly does not lift it.
