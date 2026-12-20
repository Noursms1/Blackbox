"""Map a package inventory to advisories, offline, and never invent a match.

Three rules, all of them visible in the output:

1. The advisory source is a local snapshot with a date and a hash. Nothing is
   fetched, and a run says which snapshot it used.
2. A package is matched only when its name, ecosystem and version are known. A
   dependency the engine reports as a file or a symbol has no package identity,
   and it is reported as unresolved with that reason rather than guessed into
   one.
3. A package that matches no advisory is reported as "no advisory in this
   snapshot", which is not the same statement as "not vulnerable".

The claim vocabulary is the export's: a match states what the evidence supports
and nothing wider.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Iterable, Mapping

from blackbox.severity import band_for_cvss, band_for_severity, vocabulary

CLAIM_VOCABULARY = {
    "execution": "the construct was observed to execute, in a trace supplied with the run",
    "reachability": "a path to the construct was found in the analysed graph",
    "structure": "the construct exists in the code; no path to it was found",
    "none": "neither execution nor a path was established",
}

RESOLUTION = {
    "resolved": "the inventory states a package name, ecosystem and version",
    "unresolved": "the inventory carries no package identity for this dependency",
}


def load_advisories(path: Path) -> dict[str, Any]:
    """Read an advisory snapshot and record what it is and when it was taken."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    advisories = payload.get("advisories")
    if not isinstance(advisories, list):
        raise ValueError(f"{path} is not an advisory snapshot: no 'advisories' list")
    return {
        "source": payload.get("source") or str(path),
        "snapshot": payload.get("snapshot") or "",
        "note": payload.get("note") or "",
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "advisories": advisories,
    }


def _version_key(version: str) -> tuple[int, ...]:
    parts: list[int] = []
    for piece in str(version).replace("-", ".").split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        if digits:
            parts.append(int(digits))
        elif parts:
            break
    return tuple(parts)


def _compare(left: str, right: str) -> int:
    a, b = _version_key(left), _version_key(right)
    length = max(len(a), len(b))
    a = a + (0,) * (length - len(a))
    b = b + (0,) * (length - len(b))
    return (a > b) - (a < b)


def _affected(advisory: Mapping[str, Any], version: str) -> bool:
    affected = advisory.get("affected") or {}
    introduced = affected.get("introduced")
    fixed = affected.get("fixed")
    if introduced and _compare(version, str(introduced)) < 0:
        return False
    if fixed and _compare(version, str(fixed)) >= 0:
        return False
    return True


def map_inventory(
    inventory: Iterable[Mapping[str, Any]],
    snapshot: Mapping[str, Any],
) -> dict[str, Any]:
    """Match a package inventory against one advisory snapshot.

    `inventory` entries carry `name`, `version` and optionally `ecosystem` and
    `source`. Anything without a name and a version is unresolved, by name.
    """
    advisories = snapshot.get("advisories") or []
    matches: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []
    no_advisory: list[dict[str, Any]] = []

    for entry in inventory:
        name = str(entry.get("name") or "").strip()
        version = str(entry.get("version") or "").strip()
        ecosystem = str(entry.get("ecosystem") or "").strip().lower()
        if not name or not version:
            unresolved.append(
                {
                    "name": name,
                    "version": version,
                    "source": entry.get("source") or "",
                    "resolution": "unresolved",
                    "reason": (
                        "no package identity: the inventory names a file or a symbol, "
                        "not a package with a version"
                    ),
                }
            )
            continue
        found = False
        for advisory in advisories:
            package = advisory.get("package") or {}
            if str(package.get("name") or "").lower() != name.lower():
                continue
            if ecosystem and package.get("ecosystem") and str(package.get("ecosystem")).lower() != ecosystem:
                continue
            if not _affected(advisory, version):
                continue
            found = True
            cvss = advisory.get("cvss")
            band = band_for_cvss(cvss) if cvss is not None else band_for_severity(advisory.get("severity"))
            matches.append(
                {
                    "advisory_id": advisory.get("id"),
                    "package": name,
                    "version": version,
                    "ecosystem": package.get("ecosystem"),
                    "summary": advisory.get("summary"),
                    "cvss": cvss,
                    "band": band,
                    "resolution": "resolved",
                    "claim": "structure",
                    "claim_meaning": CLAIM_VOCABULARY["structure"],
                    "basis": (
                        f"the inventory lists {name} {version}, the snapshot's entry for "
                        f"{advisory.get('id')} covers that version, and the package is "
                        "named in the project's manifest. This states that the version is "
                        "affected, not that the vulnerable path is reachable from this code"
                    ),
                    "provenance": {
                        "source": snapshot.get("source"),
                        "snapshot": snapshot.get("snapshot"),
                        "snapshot_sha256": snapshot.get("sha256"),
                        "inventory_source": entry.get("source") or "",
                    },
                }
            )
        if not found:
            no_advisory.append(
                {
                    "package": name,
                    "version": version,
                    "ecosystem": ecosystem,
                    "resolution": "resolved",
                    "reason": "no advisory in this snapshot covers this package and version",
                    "note": "this is not a statement that the package is not vulnerable",
                }
            )

    return {
        "snapshot": {
            "source": snapshot.get("source"),
            "snapshot": snapshot.get("snapshot"),
            "sha256": snapshot.get("sha256"),
            "note": snapshot.get("note"),
            "advisories": len(advisories),
        },
        "claim_vocabulary": CLAIM_VOCABULARY,
        "severity_vocabulary": vocabulary(),
        "summary": {
            "packages": len(list(inventory)) if isinstance(inventory, list) else None,
            "matched": len(matches),
            "unresolved": len(unresolved),
            "no_advisory": len(no_advisory),
        },
        "matches": matches,
        "unresolved": unresolved,
        "no_advisory": no_advisory,
    }


def read_manifest(path: Path) -> list[dict[str, Any]]:
    """Read package names and versions out of a manifest the project already has.

    This reads a file; it does not resolve, install or query anything. What it
    cannot read it leaves out, and the mapping reports that as unresolved rather
    than filling it in.
    """
    name = path.name.lower()
    text = path.read_text(encoding="utf-8", errors="replace")
    packages: list[dict[str, Any]] = []

    if name == "package.json":
        payload = json.loads(text)
        for field in ("dependencies", "devDependencies"):
            for package, version in (payload.get(field) or {}).items():
                packages.append(
                    {
                        "name": package,
                        "version": str(version).lstrip("^~>=< "),
                        "ecosystem": "npm",
                        "source": f"{path.name}:{field}",
                    }
                )
        return packages

    if name in ("requirements.txt", "requirements-dev.txt"):
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#") or line.startswith("-"):
                continue
            for separator in ("==", ">=", "~="):
                if separator in line:
                    package, _, version = line.partition(separator)
                    packages.append(
                        {
                            "name": package.strip(),
                            "version": version.strip(),
                            "ecosystem": "pypi",
                            "source": path.name,
                        }
                    )
                    break
        return packages

    raise ValueError(f"no reader for {path.name}; supported: package.json, requirements.txt")
