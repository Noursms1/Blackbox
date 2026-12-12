# BLACKBOX

BLACKBOX is a local-first legacy system intelligence and modernization engineering platform.

## Current capabilities

- Safe, read-only project discovery
- Legacy technology detection
- File inventory
- Heuristic dependency extraction
- Symbol extraction
- Business-rule candidate extraction
- Compatibility signal detection
- Evidence-backed risk assessment
- Technology-specific modernization planning
- JSON, CSV and HTML reports

## Safety

BLACKBOX does not execute imported source code, scripts or binaries.

Scanning, proposing, and verifying do not modify the source project. Applying a
verified proposal with `blackbox repo apply` modifies the managed workspace
source only after explicit `--yes` or interactive confirmation, and creates a
dedicated apply branch. BLACKBOX does not automatically merge that branch or
push changes to a remote.

## Installation

Windows PowerShell:

    py -3.11 -m venv .venv
    .venv\Scripts\Activate.ps1
    python -m pip install --upgrade pip
    pip install -e ".[dev]"

## Run

    blackbox "C:\Projects\LegacyERP" --out "C:\blackbox-output"

Alternative:

    python -m blackbox "C:\Projects\LegacyERP" --out "C:\blackbox-output"

## Testing

Run the test suite as a non-root user:

    python -m pytest -q

Tests abort when run as root because root can bypass chmod-based protections.
In CI containers, set `BLACKBOX_ALLOW_ROOT=1` to override the guard at your
own risk; running as a non-root user is preferred.

## Generated files

- report.json
- files.csv
- dependencies.csv
- risks.csv
- report.html

## Support maturity

Most language adapters in v0.1 use evidence-backed heuristic analysis. A detected file is not proof of complete language support. Parser-backed adapters and behavioral equivalence testing will be added in later gates.
