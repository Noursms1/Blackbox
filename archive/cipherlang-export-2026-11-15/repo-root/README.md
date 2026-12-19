
## ⚠️ Hardening Notice
This tree is hardened in-place (Counter-REA shields injected into app/, scripts/, static/).
- Do NOT run `npx bla-agents harden` again — it will double-inject.
- To re-harden: start from a clean branch, or `git revert` the harden commit first.
- `uploads/` is intentionally NOT hardened — user-uploaded (third-party) content.
- Baseline test count: 260 passed, 1 skipped.
- Run the server from the project root: `.venv/bin/python -m uvicorn app.main:app`
