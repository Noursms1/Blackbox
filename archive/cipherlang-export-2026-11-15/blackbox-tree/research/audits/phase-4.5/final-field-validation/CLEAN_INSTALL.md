# CLEAN INSTALL (Final Field — 2026-11-07)

Source: extracted RC1 (`/tmp/opencode/rc1-extract/Blackbox`) isolated from the workspace `.venv`.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt   # PASS
.venv/bin/python -m unittest tests.{test_blackbox,test_phase3}  # PASS 21/21
.venv/bin/python -m unittest discover -s tests  # PASS 64/64
.venv/bin/python -m blackbox scan samples/demo -o /tmp/opencode/rc1-out  # PASS 8 files/19 symbols
```

**Status: PASS (production-credible install path, container-grade — Termux ARM64 pending phone run).**
