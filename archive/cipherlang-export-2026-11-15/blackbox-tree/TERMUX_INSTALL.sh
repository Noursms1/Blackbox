#!/system/bin/sh
# Termux install (no engine modification; mirrors docs/TERMUX_RUNBOOK.md)
set -e
pkg install -y python3
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
echo "OK: $(.venv/bin/python -c 'import tree_sitter; print(tree_sitter.__version__)')"
