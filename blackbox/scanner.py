from __future__ import annotations

import hashlib
import platform
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from blackbox.business_rules import extract_business_rules
from blackbox.compatibility import analyse_compatibility
from blackbox.dependencies import extract_dependencies
from blackbox.detector import detect_file
from blackbox.models import FileRecord, serialise
from blackbox.modernization import create_plan
from blackbox.reader import read_text
from blackbox.risks import assess_risks
from blackbox.symbols import extract_symbols

IGNORED_DIRECTORIES = {
    ".git",
    ".svn",
    ".hg",
    ".idea",
    ".vs",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    "bin",
    "obj",
    "dist",
    "build",
}

def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()

    with path.open("rb") as source:
        while block := source.read(1024 * 1024):
            digest.update(block)

    return digest.hexdigest()

def analyse_project(project_path: Path) -> dict[str, object]:
    project_path = project_path.resolve()

    if not project_path.exists():
        raise FileNotFoundError(f"Project path does not exist: {project_path}")

    if not project_path.is_dir():
        raise NotADirectoryError(f"Project path is not a directory: {project_path}")

    files = []
    dependencies = []
    symbols = []
    rules = []
    compatibility = []
    unreadable = []
    analysis_errors = []

    paths = sorted(
        (
            path
            for path in project_path.rglob("*")
            if path.is_file()
            and not any(part in IGNORED_DIRECTORIES for part in path.parts)
        ),
        key=lambda value: str(value).lower(),
    )

    for path in paths:
        relative = path.relative_to(project_path).as_posix()

        try:
            detection = detect_file(path)
            record = FileRecord(
                path=relative,
                extension=str(detection["extension"]),
                language=str(detection["language"]),
                category=str(detection["category"]),
                size_bytes=path.stat().st_size,
                legacy=bool(detection["legacy"]),
                binary=bool(detection["binary"]),
                maturity=str(detection["maturity"]),
                sha256=sha256_file(path),
            )
            files.append(record)

            if record.binary or record.language == "Unknown":
                continue

            text, error = read_text(path)

            if error:
                unreadable.append({"path": relative, "error": error})
                continue

            dependencies.extend(
                extract_dependencies(relative, record.language, text)
            )
            symbols.extend(
                extract_symbols(relative, record.language, text)
            )
            rules.extend(
                extract_business_rules(relative, record.language, text)
            )
            compatibility.extend(
                analyse_compatibility(relative, record.language, text)
            )

        except OSError as exc:
            unreadable.append({"path": relative, "error": str(exc)})
        except Exception as exc:
            analysis_errors.append(
                {
                    "path": relative,
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                }
            )

    risks = assess_risks(
        files=files,
        dependencies=dependencies,
        compatibility=compatibility,
        unreadable=unreadable,
    )

    language_counts = Counter(item.language for item in files)
    maturity_counts = Counter(item.maturity for item in files)

    report = {
        "product": {
            "name": "BLACKBOX",
            "version": "0.1.0",
            "owner": "Nour Samir Mohamed El-Sayed Omar",
            "mode": "read-only static analysis",
        },
        "analysis": {
            "project_path": str(project_path),
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "host_platform": platform.platform(),
            "source_execution_performed": False,
        },
        "summary": {
            "total_files": len(files),
            "legacy_files": sum(1 for item in files if item.legacy),
            "binary_files": sum(1 for item in files if item.binary),
            "unknown_files": sum(
                1 for item in files if item.language == "Unknown"
            ),
            "dependencies": len(dependencies),
            "symbols": len(symbols),
            "business_rule_candidates": len(rules),
            "compatibility_findings": len(compatibility),
            "risks": len(risks),
            "unreadable_files": len(unreadable),
            "analysis_errors": len(analysis_errors),
            "languages": dict(language_counts.most_common()),
            "adapter_maturity": dict(maturity_counts.most_common()),
        },
        "files": serialise(files),
        "dependencies": serialise(dependencies),
        "symbols": serialise(symbols),
        "business_rules": serialise(rules),
        "compatibility": serialise(compatibility),
        "risks": serialise(risks),
        "modernization": create_plan(files),
        "unreadable_files": unreadable,
        "analysis_errors": analysis_errors,
        "limitations": [
            "Language support in v0.1 is primarily heuristic.",
            "Binary Oracle Forms, Reports and FoxPro artefacts require authorised exports for deep analysis.",
            "Business-rule findings are candidates, not verified business facts.",
            "Dependencies extracted by regular expressions may contain false positives or omissions.",
            "No behavioural equivalence claim is made.",
            "No source code was executed or modified.",
        ],
    }

    return report
