# Installation (RC1)

## Prerequisites
Python ≥3.12. No native toolchain required for the static engine (tree-sitter wheels prebuilt).

## Steps
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m blackbox scan samples/demo -o out/
```
Equivalent steps for Termux live in `docs/TERMUX_RUNBOOK.md`.

## Verify
```bash
.venv/bin/python -m unittest discover -s tests   # 64 tests
```
