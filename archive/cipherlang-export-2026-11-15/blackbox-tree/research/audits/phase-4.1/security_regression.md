# Security Regression (Phase 4.1)

Re-ran post-optimization, post-blanking, post-js-alias tree:

- `tests/test_phase4_security.py` (now incl. `test_comment_heavy_fast_after_fix` + updated timeout harness): traversal/symlink/deep/binary/encoding/large/timeout/provenance all OK.
- `tests/test_phase3.py` (15 incl. traversal/symlink): OK.
- Comment blanking: tokenizer-based (string-aware); quality negatives (`fake` in string, `ghost` in comment) still exact → no logic weakening.
- No new `eval/exec`/`__import__` of scanned content; outputs confined to `outdir`.

**Result: no regression; fixes did not weaken caps, confinement, or static-only invariant.** Total `discover`: 34/34 OK.
