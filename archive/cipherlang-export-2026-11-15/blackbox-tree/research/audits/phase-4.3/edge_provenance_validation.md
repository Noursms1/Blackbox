# Edge Provenance Validation (Phase 4.3, A-minimal)

**Implementation:** additive 10 fields on `ir.Symbol` + `ir.Dependency` (`source_id, content_hash, source_path, start_byte, end_byte, start_line, end_line, evidence_type, parser_name, parser_version`) — all optional, backward-compatible. `source_id` includes `content_hash` (edit-sensitive on purpose); node ids never used as identity.

| Case | Result |
|------|--------|
| Byte offsets (ASCII) | ✓ line-start == exact byte count |
| UTF-8 / Unicode | ✓ multibyte counted in bytes, `def` at expected byte |
| CRLF/LF | ✓ `\r\n` preserved, offsets byte-exact |
| Empty / missing | ✓ empty offs 0; scan retains file |
| Modified source | ✓ hash + source_id change; downstream offset shifts by +1 |
| Duplicate / overlap | ✓ identical spans → identical ids; overlapping → distinct |
| Parser errors / invalid range | ✓ errors preserved; `validate_*` rejects `end<start` |
| Backward compat | ✓ old constructors (defaults `None`) validate; 54-suite green |
| Scan integration | ✓ CLI populates evidence per symbol/import; demo scan unchanged (19 symbols, same tiers) |

**Proof it doesn't change behavior:** `scan(samples/demo)` before/after A-minimal is byte-identical in counts/tiers (see `performance_report.md`).
