# TERMUX REPRODUCTION (package for the phone)

Run on a real Termux:

```bash
pkg install -y python3
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
python3 scripts/termux_validate.py
# writes research/audits/phase-4.4/raw/device_*.json (schema intact; timestamps recorded)
```

TERMUX_REQUIREMENTS.txt mirrors `requirements.txt` (exact pins; cross-check with `pip check`).
TERMUX_INSTALL.sh: (same as above; no other steps).
TERMUX_VALIDATE.py: `scripts/termux_validate.py` hardened in 4.4.2 (corroborated env gate).
TERMUX_VALIDATION_REPORT.md: see `phase-4.4/termux_device_acceptance.md` (NOT PERFORMED until phone run).

No destructive ops; no IR changes; results land as JSON with `environment_fingerprint`.
