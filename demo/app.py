"""Blackbox demo service: authenticated upload, background scan, report serving.

Every route requires the shared token (bearer header or HTTP basic password).
Each job gets its own unguessable path token. Scans run in a background thread,
so the upload request returns at once and the job page reports progress.
"""

from __future__ import annotations

import base64
import hmac
import html
import json
import os
import secrets
import shutil
import resource
import subprocess
import sys
import threading
import time
import traceback
import zipfile
from pathlib import Path

from fastapi import FastAPI, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse

# The version this service reports is the engine it runs, read from the
# installed package instead of restated here. The two drifted once - this file
# said 0.8.5 while the engine beside it was 0.8.6 - and a demo that misstates
# its own version is worse than one that says nothing.
try:
    from blackbox import __version__ as APP_VERSION
except Exception:  # the image installs the engine; this is a fallback, not a default
    APP_VERSION = "unknown"

# What this process is actually running, and where the answer came from.
#
# `build_commit.txt` is a manual convention: it names the last commit that
# changed the engine, and a human updates it. That is a useful fact and it is
# not the deployed commit - the image can be built from a later master whose
# engine did not change, and the file would still name the older commit, so a
# service reporting it as its build cannot answer "which code am I running".
#
# Railway stamps every build with the commit it built in
# RAILWAY_GIT_COMMIT_SHA. That value is the deployment, not a convention, so it
# is read first and named as the source. The file stays as the fallback for a
# local run, and both are reported with the field they came from so a reader is
# never left guessing which kind of fact they are looking at.
DEPLOY_COMMIT = os.environ.get("RAILWAY_GIT_COMMIT_SHA", "").strip()
try:
    STAMPED_BUILD = Path(__file__).with_name("build_commit.txt").read_text(encoding="utf-8").strip()
except Exception:
    STAMPED_BUILD = ""
if DEPLOY_COMMIT:
    ENGINE_BUILD = DEPLOY_COMMIT
    ENGINE_BUILD_SOURCE = "railway_git_commit_sha"
elif STAMPED_BUILD:
    ENGINE_BUILD = STAMPED_BUILD
    ENGINE_BUILD_SOURCE = "build_commit.txt (the last commit that changed the engine, not the deployed commit)"
else:
    ENGINE_BUILD = "unknown"
    ENGINE_BUILD_SOURCE = "unknown"
AUTH_TOKEN = os.environ.get("AUTH_TOKEN", "").strip()
DATA_DIR = Path(os.environ.get("DATA_DIR", "/data")).resolve()
JOBS_DIR = DATA_DIR / "jobs"
ATTEMPTS = DATA_DIR / "uploads.jsonl"
# The operating limits are the sizes this demo has actually been run at, not a
# target. Measured on the deployed build on 2026-12-20: 250 files totalling
# 2,560,096 bytes (2.4 MB) finished in 42 s; 300 files totalling 84 KB was
# killed for lack of memory. Size is not what binds - the file count is - so the
# byte limit is only the largest archive tested, not a second working point. The file limit is the tested one; the byte limit is the largest
# archive tested. Anything larger is refused before a scan starts.
MAX_ZIP_BYTES = int(os.environ.get("MAX_ZIP_BYTES", str(5 * 1024 * 1024)))
MAX_UNCOMPRESSED = int(os.environ.get("MAX_UNCOMPRESSED_BYTES", str(2560096)))
MAX_FILES = int(os.environ.get("MAX_FILES", "250"))
SCAN_TIMEOUT = int(os.environ.get("SCAN_TIMEOUT_SECONDS", "600"))

app = FastAPI(title="Blackbox demo", docs_url=None, redoc_url=None, openapi_url=None)


def _human(n: int) -> str:
    """A size a person can read. Never "0.0 MB" for a file that has bytes.

    The unit is chosen from the value, so a 411-byte upload reads "411 B" and a
    2.2 MB one reads "2.2 MB". One decimal place is kept only where it carries
    information: 60 MB, not 60.0 MB.
    """
    n = int(n)
    if n < 1024:
        return f"{n} B"
    if n < 1024 ** 2:
        return f"{_trim(n / 1024)} KB"
    if n < 1024 ** 3:
        return f"{_trim(n / 1024 ** 2)} MB"
    return f"{_trim(n / 1024 ** 3)} GB"


def _trim(value: float) -> str:
    text = f"{value:.1f}"
    return text[:-2] if text.endswith(".0") else text


def _size_cell(n: int) -> str:
    """The readable size, with the exact byte count one hover away."""
    return f'<td title="{int(n)} bytes">{_human(n)}</td>'


def _log(message: str) -> None:
    print(f"[demo] {message}", flush=True)


def _record_attempt(name: str, size: int, outcome: str, reason: str = "", token: str = "") -> None:
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with ATTEMPTS.open("a", encoding="utf-8") as handle:
            handle.write(
                json.dumps(
                    {
                        "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                        "name": name,
                        "bytes": size,
                        "outcome": outcome,
                        "reason": reason,
                        "token": token,
                    }
                )
                + "\n"
            )
    except Exception:
        pass
    _log(f"upload name={name!r} bytes={size} outcome={outcome} reason={reason!r}")


def _recent_attempts(limit: int = 12) -> list[dict]:
    if not ATTEMPTS.is_file():
        return []
    rows = []
    for line in ATTEMPTS.read_text(encoding="utf-8", errors="replace").splitlines()[-200:]:
        try:
            rows.append(json.loads(line))
        except Exception:
            continue
    return list(reversed(rows))[:limit]


def _authorised(request: Request) -> bool:
    if not AUTH_TOKEN:
        return False
    header = request.headers.get("authorization", "")
    lowered = header.lower()
    if lowered.startswith("bearer "):
        return hmac.compare_digest(header[7:].strip(), AUTH_TOKEN)
    if lowered.startswith("basic "):
        try:
            decoded = base64.b64decode(header[6:].strip()).decode("utf-8", "replace")
        except Exception:
            return False
        _, _, password = decoded.partition(":")
        return hmac.compare_digest(password, AUTH_TOKEN)
    return False


def _unauthorised(request: Request):
    """A 401 the browser can show. Same basic-auth challenge, readable body."""
    wants_html = "text/html" in request.headers.get("accept", "")
    headers = {"WWW-Authenticate": 'Basic realm="Blackbox demo"'}
    if wants_html:
        body = _page(
            "Password required",
            "<h1>This demo is private</h1>"
            '<p class="sub">It needs the access password. Your browser should ask for it: '
            "any username, and the demo password in the password field.</p>"
            '<p class="sub">If no prompt appeared, open this page in your normal browser '
            "(not inside a chat app), or reload it.</p>",
        )
        return HTMLResponse(body.body, status_code=401, headers=headers)
    return JSONResponse({"error": "unauthorised"}, status_code=401, headers=headers)


COOKIE_NAME = "blackbox_demo"
COOKIE_MAX_AGE = 12 * 3600
COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "1") != "0"


def _cookie_value() -> str:
    nonce = secrets.token_hex(8)
    sig = hmac.new(AUTH_TOKEN.encode(), nonce.encode(), "sha256").hexdigest()[:32]
    return f"{nonce}.{sig}"


def _cookie_ok(value: str | None) -> bool:
    if not value or "." not in value or not AUTH_TOKEN:
        return False
    nonce, _, sig = value.partition(".")
    expected = hmac.new(AUTH_TOKEN.encode(), nonce.encode(), "sha256").hexdigest()[:32]
    return hmac.compare_digest(sig, expected)


@app.get("/enter")
def enter(t: str = ""):
    """The one-tap front door: the link carries the token once, this sets the
    session cookie and lands on the app without leaving the token anywhere."""
    if not AUTH_TOKEN or not hmac.compare_digest(t, AUTH_TOKEN):
        return _unauthorised(_HtmlRequest())
    landing = HTMLResponse(
        """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="referrer" content="no-referrer">
<meta http-equiv="refresh" content="0;url=/">
<title>Blackbox demo</title><style>body{font:15px -apple-system,Segoe UI,Roboto,sans-serif;background:#0f1115;color:#e6e8ee;padding:40px}</style>
</head><body><p>Opening the demo… <a href="/">Continue</a></p>
<script>location.replace("/");</script></body></html>""",
        status_code=200,
        headers={"Referrer-Policy": "no-referrer", "Cache-Control": "no-store"},
    )
    landing.set_cookie(
        COOKIE_NAME, _cookie_value(), max_age=COOKIE_MAX_AGE,
        httponly=True, samesite="lax", secure=COOKIE_SECURE, path="/",
    )
    return landing


class _HtmlRequest:
    """Minimal stand-in so the 401 page renders as HTML from /enter."""

    headers = {"accept": "text/html"}


@app.middleware("http")
async def require_token(request: Request, call_next):
    if request.url.path == "/enter":
        return await call_next(request)
    if not _authorised(request) and not _cookie_ok(request.cookies.get(COOKIE_NAME)):
        return _unauthorised(request)
    return await call_next(request)


STYLE = """
body{font:15px/1.5 -apple-system,Segoe UI,Roboto,sans-serif;margin:0;background:#0f1115;color:#e6e8ee}
main{max-width:900px;margin:0 auto;padding:32px 20px 64px}
h1{font-size:22px;margin:0 0 4px}h2{font-size:16px;margin:28px 0 8px}
p.sub{color:#98a1b3;margin:0 0 24px}
table{width:100%;border-collapse:collapse;font-size:14px}
td,th{text-align:left;padding:7px 8px;border-bottom:1px solid #232733;vertical-align:top}
th{color:#98a1b3;font-weight:600}
a{color:#7cc4ff}code,pre{background:#1a1e27;padding:2px 6px;border-radius:4px}
pre{padding:12px;overflow:auto;font-size:12px}
form{margin:18px 0;padding:16px;border:1px solid #232733;border-radius:10px;background:#141821}
input[type=file]{color:#e6e8ee}
button{background:#2563eb;color:#fff;border:0;padding:9px 16px;border-radius:8px;font-size:14px;cursor:pointer}
.notice{border:1px solid #6b2b2b;background:#1e1214;color:#ffb4b4;padding:12px 14px;border-radius:8px;margin:16px 0}
.ok{color:#8ce99a}.warn{color:#ffd43b}.bad{color:#ff8787}
.caps{color:#98a1b3;font-size:13px}
"""


def _page(
    title: str, body: str, refresh: int | None = None, script: str = ""
) -> HTMLResponse:
    """One page shell.

    `refresh` is a fallback for clients that run no JavaScript. Pages that can
    ask the server for their own state pass `script` and a long fallback, so the
    visible state follows the real one instead of a fixed timer.
    """
    meta = f'<meta http-equiv="refresh" content="{refresh}">' if refresh else ""
    tail = f"<script>{script}</script>" if script else ""
    return HTMLResponse(
        f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">{meta}
<title>{html.escape(title)}</title><style>{STYLE}</style></head>
<body><main>{body}</main>{tail}</body></html>"""
    )


_POLL_SCRIPT = """
(function () {{
  var token = "{token}";
  var started = Date.now();
  var state = document.getElementById("state");
  var elapsed = document.getElementById("elapsed");
  function tick() {{
    var seconds = Math.round((Date.now() - started) / 1000);
    if (elapsed) {{ elapsed.textContent = "Waiting " + seconds + " s."; }}
    fetch("/job/" + token + "/status.json", {{cache: "no-store"}})
      .then(function (r) {{ return r.ok ? r.json() : null; }})
      .then(function (job) {{
        if (job && job.done) {{ location.replace("/job/" + token + "/"); return; }}
        setTimeout(tick, 400);
      }})
      .catch(function () {{ setTimeout(tick, 1500); }});
  }}
  setTimeout(tick, 250);
}})();
"""


def _caps_line() -> str:
    return (
        f'<p class="caps">Limits: zip up to {_human(MAX_ZIP_BYTES)}, '
        f'up to {_human(MAX_UNCOMPRESSED)} once unzipped, up to {MAX_FILES} files, '
        f'scan timeout {SCAN_TIMEOUT} s. These are the largest archives this demo '
        f'has been tested with: {MAX_FILES} files and {_human(MAX_UNCOMPRESSED)} '
        "finish; a larger archive is refused before the scan starts, because it "
        "would run the container out of memory.</p>"
    )


def _scope_note() -> str:
    """What this demo does not do, printed wherever it presents itself.

    The product claims it says what a proposed change affects and where the
    analysis is incomplete. This demo does the second and cannot do the first,
    and half a claim presented as the whole one is the thing this paragraph
    exists to prevent.
    """

    return (
        '<h2>What this demo does not do</h2>'
        '<p class="sub">It analyses <strong>one tree at a time</strong>. There is no '
        "base revision to compare against, so it cannot tell you what a proposed "
        "change would affect - that needs a before and an after, and this demo has "
        "one upload. It also states <strong>no business impact</strong>: impact comes "
        "from the owner, not from the code, so every finding carries it as UNKNOWN. "
        "What it does say is what it read, what it could not read, and where the "
        "analysis is incomplete.</p>"
    )


def _job_dirs():
    if not JOBS_DIR.is_dir():
        return []
    return sorted(
        (p for p in JOBS_DIR.iterdir() if (p / "job.json").is_file()),
        key=lambda p: (p / "job.json").stat().st_mtime,
        reverse=True,
    )


def _load_job(token: str) -> dict | None:
    if not token.isalnum() or len(token) != 32:
        return None
    path = JOBS_DIR / token / "job.json"
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _save_job(token: str, job: dict) -> None:
    """Write the job record atomically.

    A reader that lands mid-write must never see half a JSON document: it would
    look like a job that does not exist. The record is written to a temporary
    file and renamed over the old one in a single step.
    """
    path = JOBS_DIR / token / "job.json"
    tmp = path.with_name("job.json.tmp")
    tmp.write_text(json.dumps(job, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def _reconcile_interrupted_jobs() -> int:
    """Close every record a dead container left open, before anything is served.

    A scan runs in a thread of this process. If the process stops, the thread
    stops with it and nothing writes the final record, so the file on disk says
    "queued" or "running" forever and the demo reports a job that no longer
    exists as if it were still working. This runs once at startup: any record
    still in a non-final state belongs to a process that is not this one, and it
    is closed with the reason, not left to look alive.

    It is safe to run again: a record already closed is not in a non-final
    state, so a second pass finds nothing to do.
    """
    closed = 0
    for job_dir in _job_dirs():
        path = job_dir / "job.json"
        try:
            job = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        was = job.get("status")
        if was not in ("queued", "running"):
            continue
        job.update(
            status="failed",
            interrupted=True,
            exit_code=None,
            finished=time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
            stderr=(
                f"the container restarted while this scan was {was}, so the scan did not "
                "finish: no report was written and this job will not resume"
            ),
        )
        _save_job(job_dir.name, job)
        closed += 1
    if closed:
        _log(f"startup: closed {closed} job(s) a previous process left unfinished")
    return closed


_reconcile_interrupted_jobs()


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    """The front door, and it names no job and links to none.

    It used to list every job on the service with a link to its report, which
    published one client's report to every other client holding the shared
    password: a random token in a URL is only a boundary while the service does
    not print it on a page anyone can open. The uploader is sent to their own job
    by the scan redirect, and the token in that address is the only way in.
    """

    body = f"""<h1>Blackbox {APP_VERSION}</h1>
<p class="sub">Legacy system intelligence. Upload a project zip; the report is written to the mounted volume and kept after the scan.</p>
<form action="/scan" method="post" enctype="multipart/form-data">
<input type="file" name="file" required>
<button type="submit">Scan</button>
</form>
{_caps_line()}
{_scope_note()}"""
    return _page("Blackbox demo", body)


def _safe_extract(archive: zipfile.ZipFile, target: Path) -> int:
    total = 0
    count = 0
    for info in archive.infolist():
        name = info.filename
        if name.endswith("/"):
            continue
        if name.startswith("/") or ".." in Path(name).parts or (len(name) > 1 and name[1] == ":"):
            raise ValueError(f"the zip contains an unsafe path: {name}")
        count += 1
        if count > MAX_FILES:
            raise ValueError(
                f"this archive holds {len([i for i in archive.infolist() if not i.filename.endswith('/')])} "
                f"files and the demo scans up to {MAX_FILES}. It is refused before a scan "
                "starts: 300 files was tested and ran the container out of memory"
            )
        total += info.file_size
        if total > MAX_UNCOMPRESSED:
            raise ValueError(
                f"this archive expands to more than {_human(MAX_UNCOMPRESSED)}, which is "
                "the largest this demo has been tested with"
            )
        destination = target / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        with archive.open(info) as source, destination.open("wb") as sink:
            while True:
                chunk = source.read(65536)
                if not chunk:
                    break
                sink.write(chunk)
    return count


def _run_scan(token: str, job_dir: Path, source_dir: Path, out_dir: Path) -> None:
    started = time.time()
    job = _load_job(token) or {}
    try:
        job["status"] = "running"
        _save_job(token, job)
        env = dict(os.environ)
        env["HOME"] = str(job_dir)
        env["PYTHONUNBUFFERED"] = "1"
        completed = subprocess.run(
            [sys.executable, "-m", "blackbox", str(source_dir), "--out", str(out_dir), "--unlabeled"],
            cwd=str(Path(__file__).resolve().parent),
            env=env,
            capture_output=True,
            text=True,
            timeout=SCAN_TIMEOUT,
        )
        duration = round(time.time() - started, 1)
        # Peak RSS of the scan process. RUSAGE_CHILDREN is the maximum over every
        # child this container has reaped, so it is the peak of the heaviest scan
        # the container has run, which is what the memory limit has to survive.
        peak_rss_mb = round(
            resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024
        )
        report_path = out_dir / "report.json"
        if completed.returncode != 0 or not report_path.is_file():
            job.update(
                status="failed",
                engine_build=ENGINE_BUILD,
                engine_build_source=ENGINE_BUILD_SOURCE,
                app_version=APP_VERSION,
                duration_seconds=duration,
                peak_rss_mb=peak_rss_mb,
                exit_code=completed.returncode,
                finished=time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
                stdout=completed.stdout[-4000:],
                stderr=completed.stderr[-4000:],
            )
            _log(f"scan failed token={token} exit={completed.returncode}")
        else:
            report = json.loads(report_path.read_text(encoding="utf-8"))
            job.update(
                status="ok",
                engine_build=ENGINE_BUILD,
                engine_build_source=ENGINE_BUILD_SOURCE,
                app_version=APP_VERSION,
                duration_seconds=duration,
                peak_rss_mb=peak_rss_mb,
                # The exit code is recorded on the success path too. Without it
                # the record of a completed run says a report exists and never
                # says the process that wrote it exited zero, which is the
                # difference between "a file is there" and "the run finished".
                exit_code=completed.returncode,
                finished=time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
                report_bytes=report_path.stat().st_size,
                summary=report.get("summary", {}),
                coverage=report.get("coverage", {}),
                product_version=(report.get("product") or {}).get("version"),
                files=sorted(p.name for p in out_dir.iterdir() if p.is_file()),
                cli_stdout=completed.stdout[-4000:],
            )
            _log(f"scan ok token={token} seconds={duration} files={job['summary'].get('total_files')}")
    except subprocess.TimeoutExpired:
        job.update(status="failed", stderr=f"the scan did not finish within {SCAN_TIMEOUT} s")
        _log(f"scan timeout token={token}")
    except Exception:
        job.update(status="failed", stderr=traceback.format_exc()[-4000:])
        _log(f"scan error token={token}")
    finally:
        _save_job(token, job)
        # The uploaded source and the zip are not kept: only the report survives.
        shutil.rmtree(source_dir, ignore_errors=True)
        try:
            (job_dir / "upload.zip").unlink()
        except FileNotFoundError:
            pass


@app.post("/scan")
async def scan(request: Request, file: UploadFile):
    name = file.filename or "upload.zip"
    payload = await file.read()
    size = len(payload)

    if not payload:
        _record_attempt(name, size, "rejected", "the upload was empty")
        return _page("Empty upload", "<h1>Empty upload</h1>"
                     '<p class="sub">The file arrived empty. Pick a .zip and try again.</p>'
                     f"{_caps_line()}<p><a href=\"/\">Back</a></p>", refresh=5)
    if size > MAX_ZIP_BYTES:
        reason = f"your file is {_human(size)}; this demo accepts zips up to {_human(MAX_ZIP_BYTES)}"
        _record_attempt(name, size, "rejected", reason)
        return _page("Too large", f"<h1>Not scanned: the file is too large</h1>"
                     f'<div class="notice">{html.escape(name)} is {_human(size)}. '
                     f'This demo accepts zips up to {_human(MAX_ZIP_BYTES)}.</div>'
                     f"{_caps_line()}<p><a href=\"/\">Back</a></p>", refresh=5)

    token = secrets.token_hex(16)
    job_dir = JOBS_DIR / token
    source_dir = job_dir / "src"
    out_dir = job_dir / "out"
    source_dir.mkdir(parents=True, exist_ok=True)
    zip_path = job_dir / "upload.zip"
    zip_path.write_bytes(payload)

    try:
        with zipfile.ZipFile(zip_path) as archive:
            count = _safe_extract(archive, source_dir)
    except (zipfile.BadZipFile, ValueError) as exc:
        shutil.rmtree(job_dir, ignore_errors=True)
        message = (
            "the file is not a readable zip archive"
            if isinstance(exc, zipfile.BadZipFile)
            else str(exc)
        )
        _record_attempt(name, size, "rejected", message)
        return _page("Rejected", f"<h1>Not scanned: the archive was rejected</h1>"
                     f'<div class="notice">{html.escape(name)}: {html.escape(message)}.</div>'
                     f"{_caps_line()}<p><a href=\"/\">Back</a></p>", refresh=5)

    job = {
        "token": token,
        "name": name,
        "bytes": size,
        "files_in_zip": count,
        "created": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
        "status": "queued",
    }
    _save_job(token, job)
    _record_attempt(name, size, "accepted", f"{count} files in the zip", token)
    threading.Thread(target=_run_scan, args=(token, job_dir, source_dir, out_dir), daemon=True).start()
    return RedirectResponse(f"/job/{token}/", status_code=303)


def _coverage_cell(value: object) -> str:
    """One coverage value as text. A structure is not printed as a Python dict."""
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


def _inventory_line(coverage: dict) -> str:
    """Which boundary the numbers above came from, and the six states if there are any.

    A reader of a coverage table should not have to guess whether the total is
    the manifest's subject or the walk's, so the page says it under the table.
    """
    contract = coverage.get("input_contract") or {}
    if not contract:
        return ""
    if contract.get("boundary") == "manifest":
        line = (
            "Inventory: the input manifest of a working tree at "
            f"<code>{html.escape(str(contract.get('head') or '')[:12])}</code>, "
            f"subject <code>{html.escape(str(contract.get('subject_hash') or '')[:16])}</code>."
        )
    else:
        line = "Inventory: a directory walk. " + html.escape(
            str(contract.get("note") or "")
        )
    six = coverage.get("six_state") or {}
    states = six.get("states") or {}
    if states:
        line += " " + ", ".join(
            f"{html.escape(str(name))} {html.escape(str(count))}"
            for name, count in states.items()
        )
        line += f"; denominator {html.escape(str(six.get('denominator')))}"
        if six.get("pending_count"):
            line += f", {html.escape(str(six['pending_count']))} pending"
    return f'<p class="sub">{line}</p>'


@app.get("/job/{token}/", response_class=HTMLResponse)
def job_page(token: str) -> HTMLResponse:
    job = _load_job(token)
    if job is None:
        # A token that names no job is not a page: it is a 404, so a wrong or
        # guessed token cannot be told apart from one that never existed by the
        # status it answers with.
        return HTMLResponse(
            _page(
                "Not found",
                '<h1>Not found</h1><p class="sub">No such job.</p>'
                '<p><a href="/">Back</a></p>',
            ).body,
            status_code=404,
            headers={"X-Robots-Tag": "noindex"},
        )
    status = job.get("status")
    summary = job.get("summary") or {}
    coverage = job.get("coverage") or {}

    if status in ("queued", "running"):
        body = f"""<h1>{html.escape(job.get('name', 'job'))}</h1>
<p class="sub" id="state">Scan in progress. This page follows the job, so it changes the moment the scan finishes.</p>
<div class="notice">The scan is running on the host. A small project takes seconds; a large one can take a few minutes.</div>
<p class="caps">Uploaded <span title="{int(job.get('bytes') or 0)} bytes">{_human(int(job.get('bytes') or 0))}</span>, {job.get('files_in_zip', '?')} files, started {html.escape(job.get('created', ''))}.</p>
<p class="caps" id="elapsed"></p>
<p><a href="/">Back</a></p>"""
        # The fallback reload is long: the poll below is what actually moves the
        # page, and it moves it as soon as the server says the scan is done.
        return _page("Scanning", body, refresh=30, script=_POLL_SCRIPT.format(token=token))

    if status != "ok":
        detail = (job.get("stderr") or job.get("stdout") or "")[-2500:]
        body = f"""<h1>Scan failed</h1>
<p class="sub">{html.escape(job.get('name', 'job'))}</p>
<div class="notice">The engine could not finish this archive. The reason it gave is below.</div>
<pre>{html.escape(detail) or 'no output'}</pre>
<p><a href="/">Back</a></p>"""
        return _page("Scan failed", body)

    rows = "".join(
        f"<tr><td><a href=\"/job/{token}/files/{html.escape(name)}\">{html.escape(name)}</a></td></tr>"
        for name in job.get("files", [])
    )
    metrics = "".join(
        f"<tr><th>{html.escape(str(key))}</th><td>{html.escape(str(value))}</td></tr>"
        for key, value in summary.items()
    )
    languages = summary.get("languages") or {}
    if languages:
        lang_line = ", ".join(f"{html.escape(str(k))} ({v})" for k, v in languages.items())
    else:
        lang_line = "none recognised"
    legacy = summary.get("legacy_files", 0)
    if legacy:
        legacy_note = f'<p class="sub">{legacy} file(s) in a legacy language were analysed.</p>'
    else:
        legacy_note = (
            '<p class="sub"><strong>No legacy-language files were found in this archive.</strong> '
            "The engine reports what it did analyse below; a JavaScript, web or configuration "
            "project comes back with zero legacy files, which is a result, not a failure.</p>"
        )
    body = f"""<h1>{html.escape(job.get('name', 'job'))}</h1>
<p class="sub">Engine {html.escape(str(job.get('product_version')))} &middot; build {html.escape(str(job.get('engine_build') or 'not recorded'))} &middot; scanned in {job.get('duration_seconds')} s
&middot; {job.get('files_in_zip', '?')} files in the zip &middot; {html.escape(job.get('created', ''))}</p>
<p class="sub">Languages detected: {lang_line}</p>
{legacy_note}
<p><a href="/job/{token}/files/report.html">Open the report</a></p>
{_scope_note()}
<h2>Summary</h2><table>{metrics}</table>
<h2>Coverage</h2><table>{''.join(f"<tr><th>{html.escape(str(k))}</th><td>{html.escape(_coverage_cell(v))}</td></tr>" for k, v in coverage.items() if not isinstance(v, (dict, list)))}</table>
{_inventory_line(coverage)}
<h2>Files</h2><table>{rows}</table>
<p><a href="/">Back</a></p>"""
    return _page(job.get("name", "Job"), body)


@app.get("/job/{token}/status.json")
def job_status(token: str):
    """What the job page polls. One source of truth for "is it done yet"."""
    job = _load_job(token)
    if job is None:
        return JSONResponse({"error": "not found"}, status_code=404)
    status = job.get("status")
    summary = job.get("summary") or {}
    return JSONResponse(
        {
            "status": status,
            "done": status in ("ok", "failed"),
            "files_in_zip": job.get("files_in_zip"),
            "total_files": summary.get("total_files"),
            "risks": summary.get("risks"),
            "duration_seconds": job.get("duration_seconds"),
            "peak_rss_mb": job.get("peak_rss_mb"),
            "report_bytes": job.get("report_bytes"),
            "exit_code": job.get("exit_code"),
            "created": job.get("created"),
        },
        headers={"Cache-Control": "no-store"},
    )


@app.get("/job/{token}/files/{name}")
def job_file(token: str, name: str):
    job = _load_job(token)
    if job is None:
        return JSONResponse({"error": "not found"}, status_code=404)
    # Serve a file that exists, whatever the status field still says: a result
    # that is on disk must never answer 404 because the record lags it.
    out_dir = (JOBS_DIR / token / "out").resolve()
    path = (out_dir / name).resolve()
    if path.parent != out_dir or not path.is_file():
        return JSONResponse({"error": "not found"}, status_code=404)
    media = "text/html" if name.endswith(".html") else "application/octet-stream"
    return FileResponse(path, media_type=media, headers={"X-Robots-Tag": "noindex"})


@app.get("/healthz")
def healthz():
    return {"ok": True, "engine": APP_VERSION, "build": ENGINE_BUILD,
            "build_source": ENGINE_BUILD_SOURCE, "data_dir": str(DATA_DIR),
            "limits": {"zip_bytes": MAX_ZIP_BYTES, "uncompressed_bytes": MAX_UNCOMPRESSED,
                       "files": MAX_FILES, "timeout_seconds": SCAN_TIMEOUT}}
