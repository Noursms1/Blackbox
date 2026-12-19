# Benchmark Methodology (Phase 4)

- **Warm-up required:** one `collect_facts("warm.py", "python", "def w(): pass")` before timing (amortizes `grammar_id` import cost ≈0.15s once per process).
- **Single-file sizes:** N functions + comment padding to target bytes (10KB/100KB/1MB). Comment padding is deliberate: it exposes the tree-sitter comment superlinearity; binary-search bisect path is exercised. Timed in-process except 1MB which uses `collect_facts_timeouted(15s)` (records timeout as the result).
- **Project sizes:** M identical small files via `cli.scan` (end-to-end: collect + adapters + IR + graph + score + reports). 100-file baseline measured; 1k/10k NOT PERFORMED (handset/time budget, recorded explicitly).
- **Metrics:** wall-clock `perf_counter`, `tracemalloc` peak, `files/sec`, `symbols`, `parser_status` histogram. Raw JSON always saved to `research/audits/phase-4/raw/benchmark.json`.
- **Known approximation:** tracemalloc counts Python allocations, not native tree-sitter memory; native RSS would be higher for large trees. Peak bytes are therefore lower bounds.
