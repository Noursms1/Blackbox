# CipherLang export, 2026-11-15

This is a preserved export of the repository `Noursms1/CipherLang`, taken on
15 November 2026 and archived here on 19 December 2026, before that repository
was deleted.

**It is an archive. It is not built, not tested, not maintained, and nothing in
this folder is wired into the current BLACKBOX code.** Do not import from it, do
not add it to packaging, and do not treat its documents as current
documentation.

## Where it came from

`Noursms1/CipherLang` held no source tree. Its entire content was a single
archive, `blackbox_current.zip`, uploaded in one commit on 15 November 2026,
plus a handful of report documents at the repository root. The zip is not kept
here: its contents are extracted in full below.

The repository had six commits, all within one hour on 15 November 2026, one
branch, no tags and no releases. There is no history worth preserving.

## What is in here

- `blackbox-tree/` — the extracted contents of `blackbox_current.zip`, 400 files.
  This is BLACKBOX as it stood before the 0.8.x rewrite: an earlier engine with
  the transpiler, `knowledge_base/`, `ir.py`, `languages.py` and `extract.py`,
  plus four things the current repository does not contain at all:
  - `web/` — a FastAPI web layer with Google OAuth, a SaaS router, approvals,
    Google Drive storage, a terminal stream and per-project workspaces.
  - `agent/` — 55 files, including 40 design documents for a multi-agent
    system: prompt engine, permission guard, LLM council, agent factory,
    authorization model. Design only; none of it was wired to the CLI.
  - `research/` — 145 files of research notes and audits.
  - `samples/` — a demo corpus in six legacy languages, and `scripts/` with the
    Termux validation harness that produced the 46/46 and 64/64 figures quoted
    in the old reports.
- `repo-root/` — the 12 files that sat at the root of the CipherLang repository:
  the readiness and phase reports, `INTEGRATIONS.md`, the fix-track report,
  `export_to_zip.py` (the script that built the zip), `rdb`, `.blarc`, the CI
  workflow, `LICENSE` and `.gitignore`.

## What this archive is not

Bytecode caches (`__pycache__/`, `*.pyc`) were excluded; they are build output.
Everything else is byte-for-byte as it was in the export.

The report documents in `repo-root/` are the author's own assessments from
November 2026. They are claims made at the time, not verified measurements, and
they do not describe the current code.
