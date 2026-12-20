# Blackbox demo service

The small web service that runs at the public demo: token-protected upload of a
project zip, a background scan, and the report served back.

## Where this came from

Imported unmodified from the running deployment on 2026-12-20. Before this
import it existed only as five untracked files in a working directory and as the
image Railway built from them, so this directory is now the only durable copy of
the source.

| File | sha256 of the imported copy |
| --- | --- |
| `app.py` | `7300a126073c9a27c04daef0b77f4e7164b4efd00ea64b8ca5f40096a57c01ad` |
| `Dockerfile` | `abddbbfa2b9d05f71f91929cccfbd7c4c706cb9534f18f72c8074d2b7cbe0d24` |
| `requirements.txt` | `d8f59be18f5cda664733db3901b8aa9a825ea6531d5a25f7479b6709fbba3111` |
| `.dockerignore` | `0e8f9f122bb9d321058bf1aa63a4c747fa9bedf8f3f037b9f80563d28675be23` (now at the repository root, since that is the build context) |
| `build_commit.txt` | `fa53a95a5d73b56219df21363942860faed7719a753dfd137d4bd552b0b78f86` |

`build_commit.txt` read `8c8ef01f` at import, which is what the live service
reported at `/healthz` at that moment, so the imported app.py is the version
that was serving.

After the import, `build_commit.txt` names the last commit that changed the
engine (`blackbox/`), because that is what the image actually contains. It is
updated in a commit that contains nothing else, so the stamp can be trusted.

The Dockerfile is the one change to the imported files: it now lives at the
repository root and copies the service from `demo/` (`COPY demo/app.py
./app.py`), because the build context moved from a scratch directory to this
repository. Railway builds a Dockerfile at the root of what it is given, which
is what the previous deploys did; nothing in the service's Railway settings
changed.

## Running it

```
pip install -r demo/requirements.txt
AUTH_TOKEN=dev DATA_DIR=/tmp/blackbox-demo COOKIE_SECURE=0 \
  uvicorn app:app --app-dir demo --port 8080
```

`DATA_DIR` is where jobs and the upload log live. The service needs the engine
installed (`pip install -e .` at the repository root) because it scans by
running `python -m blackbox`.

## Tests

```
python -m pytest demo/tests
```

The tests skip themselves when `fastapi` is not installed, so the engine's own
suite does not depend on the demo's dependencies.

## What the page promises

**Sizes.** `_human()` picks the unit from the value, so a 411-byte upload reads
`411 B` and a 2.2 MB one reads `2.2 MB`. No file that has bytes can read `0.0`
of anything, and the exact byte count sits in the cell's `title`. The limits
line uses the same formatter, so "zips up to 60 MB" and the size in a row can
never disagree about units.

**Status.** `/job/<token>/status.json` is the single answer to "is it done".
The scanning page asks it every 400 ms and replaces itself the moment `done`
is true; the meta refresh on that page is a 30-second fallback for clients that
run no JavaScript, not the mechanism. The job record is written atomically
(temporary file, then `os.replace`), so a reader never sees half a document and
never gets "no such job" for a job that exists. A file that is on disk is served
whatever the record still says, so a finished report cannot answer 404 behind a
status field that has not caught up.

Both are held by `demo/tests/test_demo_fixes.py`, including an end-to-end scan
that asserts the invariant the old page broke: at the instant the status says
done, the page shows the summary and the report answers 200.

## Operating limits, and why they are these numbers

The page used to advertise 5,000 files. That number was never tested and is not
achievable: the container is killed long before it. The limits are now the sizes
this demo has actually been run at on the deployed build, measured on
2026-12-20:

| Archive | Result |
| --- | --- |
| 120 files, 25 KB | finished, 2.1 s |
| 200 files, 55 KB | finished, 11.3 s |
| 250 files, 68 KB | finished, 15.1 s |
| 250 files, 1.0 MB | finished, 7.4 s |
| 250 files, 2,560,096 bytes (2.4 MB) | finished, 42.2 s |
| 300 files, 84 KB | killed, no report |
| 350 files, 98 KB | killed, no report |
| 400 files, 112 KB | killed, no report |
| 600 files, 164 KB | killed, no report |
| 3,000 files, 829 KB | killed, no report |

So the file count is what binds, not the bytes: 250 files of 2.4 MB finishes
while 300 files of 84 KB dies. `MAX_FILES` is 250 and `MAX_UNCOMPRESSED_BYTES`
is the largest archive tested (2,560,096). An archive over either limit is
refused before a scan starts, with a message that says which limit it crossed,
instead of starting a job that is known to crash the service.

The real fix is the memory work: these limits are the honest statement of what
works today, not the goal.
