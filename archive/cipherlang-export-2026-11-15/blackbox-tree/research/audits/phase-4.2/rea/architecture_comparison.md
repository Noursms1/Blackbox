# Architecture Comparison — REA Sizing (Phase 4.2)

REA as a piece of work splits into 4 logical units (mapped to REA code):

1. **File Identification + Metadata + SHA-256** (`file_detector.py` + `evidence_collector.py`): magic-bytes + sha256 + size/mime — ships today, zero new deps.
2. **Strings + Sections + Dependencies** (`binary_analyzer.py` strings/sections): stdlib-only fallback gives printable-strings + header bytes; full parse needs `lief`/`pefile`.
3. **Symbol Analysis + Static Control Flow** (`binary_analyzer.py` syms, `capstone` disasm): needs `lief`/`capstone`; on Termux will be capped (see Security Model).
4. **APK/DEX Structural** (`apk_analyzer.py`+`androguard`): degrades to zip listing + manifest grep if `androguard` missing.

Per capability: today only (1) is fully dependency-free. (2–4) are **staged**: ship (1) everywhere, (2) with `lief`/`pefile` where installed, (3–4) as explicit `NOT_SUPPORTED (dep missing)` rather than faked — this preserves REA's existing degrade policy.
