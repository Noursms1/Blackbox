# APPROACH COMPARISON — BLACKBOX AI Agent (2026-11-07)

| Option | Architecture | Deps | Cost / Benefit | Decision |
|--------|-------------|------|---------------|----------|
| **A. Standalone `blackbox/agent/` package (chosen)** | 5 thin agents + Evidence Validator + Report | 0 new runtime deps (redscoperule-only Python) | honest copy; IR untouched; validator gates every summary | **Adopted** |
| B. Inline into `base.py/registry.py` (today's parser) | agents inside adapter monolith | same tree-sitter | conflates Grammar repair with interpretation; breaks IR boundary | Rejected |
| C. External AI provider (OpenAI/Gemini…) | API client per agent | network + keys + per-token cost | disproportional; privacy/consent risk; Termux offline worse | Deferred (needs consent + cost model) |
| D. On-device LLM (llama.cpp / Ollama-Termux) | download quantized model | ~GB download + RAM | premature for evidence-validation (a validator needs no LLM) | Deferred |

**Why A wins:** only A preserves IR 1.0.0-phase3 + grammar honesty + local-first without new deps.
