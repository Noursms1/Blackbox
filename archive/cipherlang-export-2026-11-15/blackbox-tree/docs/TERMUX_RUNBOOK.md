# Termux Runbook —BLACKBOX (دقيقة واحدة)

## 1) Prerequisites
```bash
pkg install -y python3
python3 --version                 # must be 3.12+
cd ~/BLACKBOX # (عيّن مسار مشروعك)
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -c "import tree_sitter; print(tree_sitter.__version__)"
```

## 2) Run the hardened validator
```bash
python3 scripts/termux_validate.py
# ON Termux: writes research/audits/phase-4.4/raw/device_*.json
# Off Termux: ENVIRONMENT_UNVERIFIED (honest; matrix never starts)
cat research/audits/phase-4.4/raw/device_environment.json  # fingerprint + statuses
# size matrix, edge provenance (SHA-256/UTF-8/byte offsets), security smoke
```

## 3) Check False PASS protections
```bash
PREFIX=/data/data/com.termux/files/usr python3 scripts/termux_validate.py
# expected: FAIL (spoof) + exit 2 — matrix MUST NOT start
```
If you see numbers without a phone, it's a bug —AÇÃOreport it.

## 4) Scan a real project (opt-in strict/timeout)
```bash
python3 -m blackbox scan ~/projects/MyLegacy -o ~/BLACKBOX/out --strict --timeout 15
# --strict: only TREE_SITTER facts count; --timeout 15: hung files killed+retained
```
