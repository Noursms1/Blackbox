# SECURITY REVIEW (Phase 4.4.1)

| Vector | Assessment |
|--------|-----------|
| Path traversal | Tool only writes constant filenames under `mkdir(parents=True)` → confined. Input dirs are `mkdtemp`, never user paths. ✓ |
| Symlink escape | Smoke test creates a symlink to `/etc/hosts` *intentionally* and asserts exclusion — good pattern; no following (`followlinks=False` in `collect()`). ✓ |
| Temp files | `mkdtemp` dirs never cleaned → **minor leak** (disk accumulation over many runs on the phone). Needs `shutil.rmtree` in `finally`. |
| Cleanup / child termination | No subprocess launched by the tool, so nothing to terminate — but the docstring *claims* hung-subprocess coverage it does not execute. **Claim vs code mismatch** (tool must either run `collect_facts_timeouted` or stop claiming it). |
| Permissions | Files written default `0o644` (project-default). Baselines used `0o600` for raw JSON — tool should match (`0o600` recommended). |
| Resource limits | `bench(2048)` exceeds the 2MB scan cap (vacuous); unbounded `proj(1000)` + no wall-clock guard on Termux → device hang has no kill path inside the tool. Needs per-bench timeout. |
