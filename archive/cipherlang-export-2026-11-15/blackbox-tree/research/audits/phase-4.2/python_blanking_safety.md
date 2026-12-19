# Python Blanking Safety (Phase 4.2)

**Unit:** `_blank_python_comments()` in `adapters/base.py` (tokenize-based). Method: cases below run as `tests/test_phase42_blanking_quality.py` (12 tests, all pass).

| Case | Length | Newlines | Strings intact | Note |
|------|--------|----------|----------------|------|
| single-line | ✓ | ✓ | ✓ | inline `# comment` → spaces |
| **multiline/triple** | ✓ | ✓ | ✓ | `# not a comment` inside `"""…"""` retained |
| raw string `r"# not"` | ✓ | ✓ | ✓ | retained |
| escaped-quote string `"a \" # still string"` | ✓ | ✓ | ✓ | retained (string-aware tokenizer) |
| `"#"` hash-in-string | ✓ | ✓ | ✓ | retained |
| CRLF | ✓ | ✓ (`\r\n` kept) | ✓ | replaced only `# c` text |
| Unicode (`héllo # wörld`, `Über`) | ✓ | ✓ | ✓ | string Unicode retained; comment Unicode blanked (char offsets, same length) |
| empty / newline-only | ✓ | ✓ | — | passthrough |
| syntax error | ✓ | ✓ | — | passthrough (no tokenizer crash → original) |
| parse equivalence | ✓ | ✓ | AST ground truth (`ast.walk`) == symbols before/after | location lines identical |

**Verdict:** no length/location/UTF-8/string corruption found. One shell-quoting false alarm during audit (test input mis-decoded) was resolved with file-based fixtures — no engine bug.
