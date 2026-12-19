# BLACKBOX

BLACKBOX is a local-first legacy system intelligence and modernization engineering platform.

## Status: not complete

BLACKBOX is not a finished product and this README does not claim it is. Every
report it produces carries a criterion-status block that marks each of the six
criteria met, partial or not met, with the measured reason.

At v0.8.5 the likelihood criterion is **partial**: a path in the structure is not
evidence that the path is taken, and the analysis collects no trace and no log,
so a theoretical path never becomes an execution probability without evidence.
Business impact, priority and the justification for it are partial wherever a
finding sits outside every risk: those rows say UNKNOWN and give the reason.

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

The current version does not modify source files.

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

## Test

    pytest

## Generated files

- report.json
- files.csv
- dependencies.csv
- risks.csv
- report.html

## Support maturity

Most language adapters in v0.1 use evidence-backed heuristic analysis. A detected file is not proof of complete language support. Parser-backed adapters and behavioral equivalence testing will be added in later gates.
