# PHASE 2.1 TEST EVIDENCE (2026-11-07)

## Commands executed (this session)
```bash
.venv/bin/python -m unittest tests.test_blackbox tests.test_phase3 tests.test_parser_integration
# Ran 28 tests in 1.081s OK

.venv/bin/python -m unittest discover -s tests
# Ran 75 tests in 3.138s OK

.venv/bin/python -m blackbox scan samples/demo -o out/
# 8 files / 164 LOC / 19 symbols (demo legacy = OK)
```

## Syntax matrix (5 langs, via `cli.scan()`)
Python 1 · Java 0 (robust) · C++ 1 · TS 2 · TSX 1 — all files retained (`status=OK` with errors logged).

## ISOLATION (5-file burst, 2 invalid)
a.py:f,g OK · b.java:B,h OK · c.cpp:syntax_error · d.ts:t OK · e.tsx:H OK → no cross-contamination.

## PERFORMANCE (10KB/100KB, warm-up-cached)
Python 0.2506s/100 2.7713s/100 · Java 0.1962/1.8452 · C++ 0.207/2.0873 · TS 0.1616/1.6767 · TSX 0.1454/1.4942 (peak bytes in report §F).
