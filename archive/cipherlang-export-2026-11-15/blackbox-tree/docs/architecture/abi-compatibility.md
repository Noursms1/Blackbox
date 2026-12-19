# ABI Compatibility Policy (C6)

## Mechanism (verified by docs + local run)
`py-tree-sitter 0.26.0` reports `LANGUAGE_VERSION=15`, `MIN_COMPATIBLE=13`. Per official docs: the library is "generally backwards-compatible with languages generated using older CLI versions, but is not forwards-compatible." A grammar built by a newer CLI than the runtime will fail. Pinned set (see `requirements.txt`):

```
tree-sitter==0.26.0  + 8 grammars (python 0.25.0, javascript 0.25.0, typescript 0.23.2,
php 0.25.1, java 0.23.5, c 0.24.2, cpp 0.23.4, c-sharp 0.23.5)
```

## Implementation (`blackbox/adapters/`)
- `abi_status()` returns `{ok, runtime_version, language_version, min_compatible, grammars{…}, error, detail}` — never throws. Used by tests (T5) and as the startup preflight.
- `grammar_id(lid)` → `ts-python@0.25.0/TSTree@0.26.0` (or `regex-cobol@v3`) is recorded on every fact (`adapter_id`) and in every report row.

## Failure policy (C6)
1. **Detect:** import-time failure sets `TS=False` + `_TS_ERROR`; per-parse exception is caught in `collect_facts`.
2. **Log:** `logger.warning("abi/parse failure … lang=… grammar=… cause=…")` with grammar name + version + cause (never silent).
3. **Record:** `parser_errors=[{grammar, version, cause, kind}]` + `parser_status` ∈ {FALLBACK, STRICT_BLOCKED, PARSE_ERROR, UNPARSED}.
4. **Fallback only when policy allows:** `strict=False` (default) → `FALLBACK` with Regex facts + note. `strict=True` or `allow_fallback=False` → `STRICT_BLOCKED`, zero symbols, file **retained**.
5. **Surface:** CLI summary prints method/status breakdowns; Markdown has "أخطاء المحلل / fallback" section; JSON carries `parser_errors` per file.

## Termux note
`pip check` passes in `.venv`; `LANGUAGE_VERSION=15, MIN=13`, `pip list` matches `requirements.txt` exactly (verified 2026-11-06). ARM wheel availability must be re-checked on the actual handset; if a wheel is missing, `TS` goes false and every file falls back loudly (policy above) — not a crash.

## Strict mode
`blackbox scan --strict` (or `--strict` before `scan`) runs the same scan with `strict=True`. Legacy COBOL/VB6/ASP/Delphi files then return `STRICT_BLOCKED` with `n_symbols=0` while modern Python parses `OK` — verified in `tests/test_phase3.py::StrictTests` and CLI smoke.
