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

### With an execution trace

If you have a run log, an access log or a profiler trace, convert it to the
`blackbox-trace v1` format and pass it in:

    python -m blackbox "C:\Projects\LegacyERP" --out "C:\blackbox-output" --trace run.trace

A finding the trace records is then reported as `execution, observed in the
trace`; everything the trace does not mention keeps the claim its static evidence
supports. Without a trace nothing changes. The format and the refusal rules are
in `docs/PROBABILITY_MODEL.md`.

## What is proven, and what is not

`docs/CAPABILITY-BASELINE.md` records what BLACKBOX proves today, capability by
capability, with the limit of each one beside it. It is the baseline any later
claim is measured against, and `tests/test_v129_capability_baseline.py` fails
when a claim in it drifts beyond what is proven.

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
