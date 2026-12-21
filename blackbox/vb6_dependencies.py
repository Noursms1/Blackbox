"""What a VB6 tree says its dependencies are, and nothing it does not say.

A VB6 project declares its dependencies in the project file, and the machine
holds them as binaries and registry entries. This module reads the declarations
and the artefacts it can see in the tree, and gives each dependency one identity
with the source of every field.

Three things are deliberately never produced:

- A version or a vendor that no source states. A `.vbp` reference usually gives
  a type library GUID and a version, and gives no vendor at all; a `.dll` in the
  tree gives a file name and, without reading a PE version resource, no version.
  An empty field here means "no source stated it", never "unknown" and never a
  guess.
- A claim that a dependency is installed. A project reference says the project
  needs the component; it says nothing about the machine the project runs on.
- A claim that a dependency is reachable at run time. Nothing in a project file
  says which references are actually called.

Both of those are recorded as `NOT_PROVEN` on every row rather than left out, so
a reader cannot fill the gap by assuming.

Presence is a separate fact from identity. `presence` says whether the artefact
this row names is in the analysed tree; `resolution_status` says how much of the
identity the sources gave. A component can be fully identified and still absent
from the tree, which is what a reference to a system DLL looks like.
"""

from __future__ import annotations

import re
from typing import Any, Iterable, Mapping

GUID_RE = re.compile(r"\{[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}\}")

BINARY_SUFFIXES = (".dll", ".ocx", ".tlb", ".olb")
PROJECT_SUFFIXES = (".vbp", ".vbg")
SETUP_SUFFIXES = (".msi", ".iss", ".msm")

REFERENCE_RE = re.compile(r"(?im)^Reference=(.+)$")
OBJECT_RE = re.compile(r"(?im)^Object=(.+)$")
PROJECT_RE = re.compile(r"(?im)^Project=(.+)$")
ISS_SOURCE_RE = re.compile(r"""(?im)^Source:\s*"([^"]+)"(.*)$""")
REG_CLASS_RE = re.compile(r"(?im)^\[HKEY_CLASSES_ROOT\\([^\\\]\r\n]+)(?:\\CLSID)?\]\s*$")
REG_CLSID_VALUE_RE = re.compile(r"""(?im)^@="{?(\{[0-9A-Fa-f-]{36}\})"?\s*$""")

IDENTIFIED = "IDENTIFIED"
PARTIALLY_IDENTIFIED = "PARTIALLY_IDENTIFIED"
UNRESOLVED = "UNRESOLVED"
NOT_PRESENT = "NOT_PRESENT"

PRESENT = "PRESENT_IN_TREE"
ABSENT = "NOT_IN_TREE"


_METHOD = (
            "Each dependency is one row with the source of every field. A version or a "
            "vendor appears only when a source states it. installation and "
            "runtime_reachability are NOT_PROVEN on every row: a project reference is "
            "not proof of installation and not proof of a call at run time. presence "
            "says whether the artefact is in this tree, which is not the same as "
            "installed on the machine the project runs on."
        )


def _basename(value: str) -> str:
    cleaned = value.replace("\\", "/").strip().strip('"')
    return cleaned.rsplit("/", 1)[-1]


def _split_reference(raw: str) -> dict[str, str]:
    """A `.vbp` reference, split into the fields it actually carries.

    `Reference=*\\G{GUID}#2.0#0#C:\\Windows\\System32\\stdole2.tlb#OLE Automation`
    carries a GUID, a version, an LCID, a path and a description. The description
    is a human label, not a vendor field, so it is kept as `description`.
    """

    body = raw.strip()
    if body.startswith("*"):
        body = body[1:]
    if body.startswith("\\G"):
        body = body[2:]
    elif body.startswith("G"):
        body = body[1:]

    parts = body.split("#")
    guid_match = GUID_RE.search(parts[0]) if parts else None
    fields = {
        "guid": guid_match.group(0).upper() if guid_match else "",
        "version": "",
        "path": "",
        "description": "",
    }
    if len(parts) > 1 and re.fullmatch(r"\d+(?:\.\d+)*", parts[1].strip()):
        fields["version"] = parts[1].strip()
    if len(parts) > 3:
        fields["path"] = parts[3].strip()
    if len(parts) > 4:
        fields["description"] = "#".join(parts[4:]).strip()
    return fields


def _split_object(raw: str) -> dict[str, str]:
    """`Object={GUID}#2.0#0; MSCOMCTL.OCX` - the name is after the semicolon."""

    body = raw.strip()
    left, _, right = body.partition(";")
    parts = left.split("#")
    guid_match = GUID_RE.search(parts[0]) if parts else None
    fields = {
        "guid": guid_match.group(0).upper() if guid_match else "",
        "version": "",
        "name": right.strip().strip('"'),
        "path": "",
    }
    if len(parts) > 1 and re.fullmatch(r"\d+(?:\.\d+)*", parts[1].strip()):
        fields["version"] = parts[1].strip()
    return fields


def _status(name: str, version: str, guid: str, prog_id: str, present: bool) -> str:
    """How much of the identity the sources gave, in one of four states.

    The rule is stated once so it can be argued with: a row is IDENTIFIED when it
    has a name, a version and an identifier (GUID or ProgID) and its artefact is
    in the tree; PARTIALLY_IDENTIFIED when it has a name and something else but
    not all three; NOT_PRESENT when it has a name and nothing more and the
    artefact is absent; UNRESOLVED when not even a name was read.
    """

    if not name:
        return UNRESOLVED
    complete = bool(version) and bool(guid or prog_id)
    if complete and present:
        return IDENTIFIED
    if version or guid or prog_id:
        return PARTIALLY_IDENTIFIED
    return PARTIALLY_IDENTIFIED if present else NOT_PRESENT


def _row(
    *,
    identity_type: str,
    name: str,
    source_file: str,
    line: int | None,
    excerpt: str,
    confidence: float,
    present: bool,
    version: str = "",
    version_source: str = "",
    guid: str = "",
    prog_id: str = "",
    vendor: str = "",
    vendor_source: str = "",
    path: str = "",
    name_is_identity: bool = False,
) -> dict[str, Any]:
    return {
        "identity_type": identity_type,
        "name": name,
        "vendor": vendor,
        "vendor_source": vendor_source,
        "version": version,
        "version_source": version_source if version else "",
        "guid": guid,
        "prog_id": prog_id,
        "path": path,
        "source_file": source_file,
        "evidence": {"line": line, "excerpt": excerpt},
        "confidence": confidence,
        "resolution_status": (
            IDENTIFIED
            if name_is_identity and name and present
            else _status(name, version, guid, prog_id, present)
        ),
        "presence": PRESENT if present else ABSENT,
        # Not gaps to be filled in later by assumption: facts this file cannot
        # establish, stated on every row.
        "installation": "NOT_PROVEN",
        "runtime_reachability": "NOT_PROVEN",
    }


def _line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _excerpt(text: str, offset: int, limit: int = 160) -> str:
    start = text.rfind("\n", 0, offset) + 1
    end = text.find("\n", offset)
    if end == -1:
        end = len(text)
    return " ".join(text[start:end].split())[:limit]


def _index_artefacts(files: Iterable[str]) -> dict[str, list[str]]:
    index: dict[str, list[str]] = {}
    for path in files:
        name = _basename(path).lower()
        if name.endswith(BINARY_SUFFIXES) or name.endswith(SETUP_SUFFIXES):
            index.setdefault(name, []).append(path)
    return index


def build_dependency_identities(files: Mapping[str, str]) -> dict[str, Any]:
    """One row per dependency a VB6 tree declares or carries, with its evidence."""

    project_dirs = {
        path.replace("\\", "/").rsplit("/", 1)[0] if "/" in path else ""
        for path in files
        if path.lower().endswith(PROJECT_SUFFIXES)
    }
    if not project_dirs:
        return {
            "method": _METHOD,
            "stats": {
                "row_count": 0,
                "by_status": {
                    state: 0
                    for state in (IDENTIFIED, PARTIALLY_IDENTIFIED, UNRESOLVED, NOT_PRESENT)
                },
                "by_identity_type": {},
                "present_in_tree": 0,
                "with_version": 0,
                "with_vendor": 0,
                "vb6_project_count": 0,
            },
            "dependencies": [],
        }

    artefacts = _index_artefacts(files)
    rows: list[dict[str, Any]] = []

    for path in sorted(files):
        text = files[path]
        lower = path.lower()

        if lower.endswith((".vbp", ".vbg")):
            for match in REFERENCE_RE.finditer(text):
                fields = _split_reference(match.group(1))
                name = fields["description"] or _basename(fields["path"])
                present = _basename(fields["path"]).lower() in artefacts if fields["path"] else False
                rows.append(
                    _row(
                        identity_type="com_reference",
                        name=name,
                        source_file=path,
                        line=_line_of(text, match.start(1)),
                        excerpt=_excerpt(text, match.start(1)),
                        confidence=0.9,
                        present=present,
                        version=fields["version"],
                        version_source="vbp reference line" if fields["version"] else "",
                        guid=fields["guid"],
                        path=fields["path"],
                    )
                )
            for match in OBJECT_RE.finditer(text):
                fields = _split_object(match.group(1))
                present = _basename(fields["name"]).lower() in artefacts
                rows.append(
                    _row(
                        identity_type="com_component",
                        name=fields["name"],
                        source_file=path,
                        line=_line_of(text, match.start(1)),
                        excerpt=_excerpt(text, match.start(1)),
                        confidence=0.85,
                        present=present,
                        version=fields["version"],
                        version_source="vbp object line" if fields["version"] else "",
                        guid=fields["guid"],
                        path=fields["name"],
                    )
                )
            for match in PROJECT_RE.finditer(text):
                name = _basename(match.group(1))
                rows.append(
                    _row(
                        identity_type="project",
                        name=name,
                        source_file=path,
                        line=_line_of(text, match.start(1)),
                        excerpt=_excerpt(text, match.start(1)),
                        confidence=0.95,
                        present=name.lower() in {_basename(item).lower() for item in files},
                        name_is_identity=True,
                    )
                )

        elif lower.endswith(".iss"):
            for match in ISS_SOURCE_RE.finditer(text):
                name = _basename(match.group(1))
                rows.append(
                    _row(
                        identity_type="setup_payload",
                        name=name,
                        source_file=path,
                        line=_line_of(text, match.start(1)),
                        excerpt=_excerpt(text, match.start(1)),
                        confidence=0.8,
                        present=name.lower() in artefacts,
                    )
                )

        elif lower.endswith(".reg"):
            seen_prog_ids: dict[str, dict[str, Any]] = {}
            for match in REG_CLASS_RE.finditer(text):
                prog_id = match.group(1).strip()
                if not prog_id or prog_id.upper() in {"CLSID", "INTERFACE", "TYPELIB"}:
                    continue
                tail = text[match.end() : match.end() + 400]
                guid_match = REG_CLSID_VALUE_RE.search(tail)
                guid = guid_match.group(1).upper() if guid_match else ""
                existing = seen_prog_ids.get(prog_id.lower())
                if existing is not None:
                    # The same ProgID appears once for its class key and once for
                    # its CLSID key; the second carries the GUID. One dependency,
                    # one row, with the GUID it can prove.
                    if guid and not existing["guid"]:
                        existing["guid"] = guid
                        existing["resolution_status"] = _status(
                            existing["name"], "", guid, prog_id, True
                        )
                    continue
                row = _row(
                    identity_type="registry_prog_id",
                    name=prog_id,
                    source_file=path,
                    line=_line_of(text, match.start()),
                    excerpt=_excerpt(text, match.start()),
                    confidence=0.8,
                    present=True,
                    guid=guid,
                    prog_id=prog_id,
                )
                seen_prog_ids[prog_id.lower()] = row
                rows.append(row)

        elif lower.endswith(BINARY_SUFFIXES):
            directory = path.replace("\\", "/").rsplit("/", 1)[0] if "/" in path else ""
            if directory not in project_dirs:
                continue
            rows.append(
                _row(
                    identity_type="binary",
                    name=_basename(path),
                    source_file=path,
                    line=None,
                    excerpt="",
                    confidence=0.9,
                    present=True,
                    name_is_identity=True,
                )
            )

        elif lower.endswith(SETUP_SUFFIXES):
            rows.append(
                _row(
                    identity_type="setup_package",
                    name=_basename(path),
                    source_file=path,
                    line=None,
                    excerpt="",
                    confidence=0.9,
                    present=True,
                    name_is_identity=True,
                )
            )

    rows.sort(
        key=lambda row: (
            row["identity_type"],
            row["name"].lower(),
            row["source_file"],
            row["evidence"]["line"] or 0,
        )
    )

    stats = {
        "row_count": len(rows),
        "vb6_project_count": sum(
            1 for path in files if path.lower().endswith(PROJECT_SUFFIXES)
        ),
        "by_status": {
            state: sum(1 for row in rows if row["resolution_status"] == state)
            for state in (IDENTIFIED, PARTIALLY_IDENTIFIED, UNRESOLVED, NOT_PRESENT)
        },
        "by_identity_type": {},
        "present_in_tree": sum(1 for row in rows if row["presence"] == PRESENT),
        "with_version": sum(1 for row in rows if row["version"]),
        "with_vendor": sum(1 for row in rows if row["vendor"]),
    }
    for row in rows:
        key = row["identity_type"]
        stats["by_identity_type"][key] = stats["by_identity_type"].get(key, 0) + 1

    return {
        "method": _METHOD,
        "stats": stats,
        "dependencies": rows,
    }
