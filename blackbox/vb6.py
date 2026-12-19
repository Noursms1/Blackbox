from __future__ import annotations

import re
from typing import Iterable, Mapping

from blackbox.models import Dependency, Evidence
from blackbox.reader import excerpt_at, line_number

VB6_CODE_LANGUAGES = frozenset(
    {
        "Visual Basic 6 Module",
        "Visual Basic Class",
        "Visual Basic 6 Form",
        "Visual Basic 6 Control",
    }
)

PROJECT_ITEM_KEYS = (
    "Form",
    "Module",
    "Class",
    "UserControl",
    "PropertyPage",
    "UserDocument",
    "Designer",
    "RelatedDoc",
)

_PROJECT_ITEM_RE = re.compile(
    r"(?im)^(?:" + "|".join(PROJECT_ITEM_KEYS) + r")=(.+)$"
)
_OBJECT_RE = re.compile(r"(?im)^Object=(.+)$")
_REFERENCE_RE = re.compile(r"(?im)^Reference=(.+)$")

_PROCEDURE_RE = re.compile(
    r"(?im)^[ \t]*(?:Public[ \t]+|Global[ \t]+|Friend[ \t]+)?"
    r"(?:Sub|Function)[ \t]+([A-Za-z_]\w*)"
)
_PROPERTY_RE = re.compile(
    r"(?im)^[ \t]*(?:Public[ \t]+|Friend[ \t]+)?"
    r"Property[ \t]+(?:Get|Let|Set)[ \t]+([A-Za-z_]\w*)"
)
_VARIABLE_RE = re.compile(
    r"(?im)^[ \t]*(?:Public|Global)[ \t]+([A-Za-z_]\w*)[ \t]*(?:\([^)]*\))?[ \t]+As\b"
)
_TYPE_RE = re.compile(
    r"(?im)^[ \t]*(?:Public|Global)[ \t]+(?:Type|Enum)[ \t]+([A-Za-z_]\w*)"
)
_CONST_RE = re.compile(
    r"(?im)^[ \t]*(?:Public|Global)[ \t]+Const[ \t]+([A-Za-z_]\w*)"
)
_VB_NAME_RE = re.compile(r"""(?im)^[ \t]*Attribute[ \t]+VB_Name[ \t]*=[ \t]*"([^"]+)\"""")

_IDENTIFIER_RE = re.compile(r"[A-Za-z_]\w*")

_DEFINITION_PREFIX_RE = re.compile(
    r"(?i)\b(?:sub|function|property[ \t]+(?:get|let|set)|declare[ \t]+(?:function|sub)|event)[ \t]+$"
)
_CALL_PREFIX_RE = re.compile(r"(?i)\bcall[ \t]+$")

# Identifiers that are VB6 language or runtime names, never project symbols.
RESERVED = frozenset(
    {
        "Attribute", "Begin", "End", "Sub", "Function", "Property", "Dim",
        "As", "Set", "New", "If", "Then", "Else", "ElseIf", "EndIf", "For",
        "Next", "Do", "Loop", "While", "Wend", "Select", "Case", "With",
        "Exit", "Public", "Private", "Global", "Friend", "Const", "Type",
        "Enum", "Option", "Explicit", "On", "Error", "Resume", "GoTo",
        "Declare", "Lib", "Alias", "ByVal", "ByRef", "Optional", "ParamArray",
        "True", "False", "Nothing", "Null", "Empty", "Me", "And", "Or", "Not",
        "Xor", "Mod", "Is", "Like", "To", "Step", "Each", "In", "Call",
        "Let", "Get", "Put", "Static", "ReDim", "Preserve", "Erase",
        "VERSION", "Object", "Reference", "Form", "Module", "Class",
        "UserControl", "PropertyPage", "UserDocument", "Designer",
        "RelatedDoc", "Type", "Name", "Caption", "Left", "Top", "Width",
        "Height", "Index", "Visible", "Enabled", "TabIndex", "StartUpPosition",
        "ClientHeight", "ClientWidth", "BorderStyle", "Appearance", "Font",
    }
)


def _normalise_path(value: str) -> str:
    cleaned = value.strip().strip('"')
    cleaned = cleaned.replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.strip("/")


def _dependency(
    source: str,
    target: str,
    dependency_type: str,
    language: str,
    confidence: float,
    text: str,
    offset: int,
    method: str,
) -> Dependency:
    return Dependency(
        source=source,
        target=target,
        dependency_type=dependency_type,
        language=language,
        confidence=confidence,
        evidence=Evidence(
            file=source,
            line=line_number(text, offset),
            excerpt=excerpt_at(text, offset),
            method=method,
        ),
    )


def parse_vbp(relative_path: str, text: str) -> list[Dependency]:
    """Resolve .vbp entries to the file each one actually names.

    A .vbp writes project items two ways: ``Form=Forms\\frmMain.frm`` and
    ``Module=modDatabase; Modules\\modDatabase.bas``. The name before the
    semicolon is the module name, not part of the path, so the path is the
    part after it.
    """

    edges: list[Dependency] = []
    seen: set[tuple[str, str]] = set()

    for match in _PROJECT_ITEM_RE.finditer(text):
        raw = match.group(1)
        path_part = raw.rsplit(";", 1)[1] if ";" in raw else raw
        target = _normalise_path(path_part)
        if not target or (target, "project-item") in seen:
            continue
        seen.add((target, "project-item"))
        edges.append(
            _dependency(
                relative_path,
                target,
                "project-item",
                "Visual Basic 6 Project",
                0.95,
                text,
                match.start(1),
                "vbp project item",
            )
        )

    for pattern, kind in ((_OBJECT_RE, "component-reference"), (_REFERENCE_RE, "component-reference")):
        for match in pattern.finditer(text):
            raw = match.group(1)
            name = ""
            if ";" in raw:
                name = raw.rsplit(";", 1)[1]
            elif "#" in raw:
                parts = [part for part in raw.split("#") if part.strip()]
                name = parts[-1] if parts else ""
            else:
                name = raw
            target = name.strip().strip('"')
            if not target or (target, kind) in seen:
                continue
            seen.add((target, kind))
            edges.append(
                _dependency(
                    relative_path,
                    target,
                    kind,
                    "Visual Basic 6 Project",
                    0.85,
                    text,
                    match.start(1),
                    "vbp component reference",
                )
            )

    return edges


def collect_symbols(
    relative_path: str,
    language: str,
    text: str,
) -> list[dict[str, object]]:
    """Public names a VB6 file offers to the rest of the project."""

    symbols: list[dict[str, object]] = []

    for match in _PROCEDURE_RE.finditer(text):
        symbols.append(
            {"name": match.group(1), "kind": "procedure", "line": line_number(text, match.start())}
        )

    for match in _PROPERTY_RE.finditer(text):
        symbols.append(
            {"name": match.group(1), "kind": "procedure", "line": line_number(text, match.start())}
        )

    for match in _VARIABLE_RE.finditer(text):
        symbols.append(
            {"name": match.group(1), "kind": "variable", "line": line_number(text, match.start())}
        )

    for match in _TYPE_RE.finditer(text):
        symbols.append(
            {"name": match.group(1), "kind": "type", "line": line_number(text, match.start())}
        )

    for match in _CONST_RE.finditer(text):
        symbols.append(
            {"name": match.group(1), "kind": "variable", "line": line_number(text, match.start())}
        )

    if language == "Visual Basic 6 Form":
        match = _VB_NAME_RE.search(text)
        if match:
            symbols.append(
                {
                    "name": match.group(1),
                    "kind": "form",
                    "line": line_number(text, match.start()),
                }
            )

    return symbols


def _strip_comments_and_strings(text: str) -> str:
    """Blank out comments and string literals, keeping offsets intact."""

    out = list(text)
    in_string = False

    for index, char in enumerate(text):
        if in_string:
            if char == '"':
                in_string = False
            elif char == "\n":
                in_string = False
            else:
                out[index] = " "
            continue
        if char == '"':
            in_string = True
            out[index] = " "
            continue
        if char == "'":
            end = text.find("\n", index)
            if end == -1:
                end = len(text)
            for position in range(index, end):
                out[position] = " "
            continue

    return "".join(out)


def build_reference_edges(
    texts: Mapping[str, str],
    languages: Mapping[str, str],
) -> list[Dependency]:
    """Edges between VB6 files, resolved through the project's own symbols."""

    definitions: dict[str, list[tuple[str, str]]] = {}
    local_names: dict[str, set[str]] = {}

    for path, text in texts.items():
        language = languages.get(path, "")
        if language not in VB6_CODE_LANGUAGES:
            continue
        for symbol in collect_symbols(path, language, text):
            name = str(symbol["name"])
            if name in RESERVED:
                continue
            definitions.setdefault(name, []).append((path, str(symbol["kind"])))
            local_names.setdefault(path, set()).add(name)

    edges: list[Dependency] = []
    seen: set[tuple[str, str, str]] = set()

    for path in sorted(texts):
        language = languages.get(path, "")
        if language not in VB6_CODE_LANGUAGES:
            continue

        code = _strip_comments_and_strings(texts[path])
        for match in _IDENTIFIER_RE.finditer(code):
            name = match.group(0)
            targets = definitions.get(name)
            if not targets:
                continue

            # A name this file defines itself is not a reference to another
            # file's symbol of the same name.
            if name in local_names.get(path, set()):
                continue

            # obj.Member is a member access on some object, not a reference to
            # a project-level name; the receiver is matched separately.
            if code[: match.start()].rstrip().endswith("."):
                continue

            # "x As T" is a declaration or parameter, not a use. Look at the
            # rest of the line, because .frm and .bas columns are often padded.
            line_end = code.find("\n", match.end())
            if line_end == -1:
                line_end = len(code)
            if re.match(r"\s+As\b", code[match.end() : line_end], re.I):
                continue

            line_start = code.rfind("\n", 0, match.start()) + 1
            prefix = code[line_start : match.start()]
            after = code[match.end() :]

            # A definition line declares the name; it does not use it.
            if _DEFINITION_PREFIX_RE.search(prefix):
                continue

            statement_start = not prefix.strip()
            call_prefix = bool(_CALL_PREFIX_RE.search(prefix))
            call_syntax = after.lstrip().startswith("(")
            assignment = statement_start and after.lstrip().startswith("=")
            member_access = after.lstrip().startswith(".")

            for target_path, kind in targets:
                if target_path == path:
                    continue

                # A bare "Name = ..." assigns a variable in VB6; it never
                # calls a procedure, even when another file has a property of
                # that name.
                if kind == "procedure" and assignment:
                    continue

                if kind == "procedure" and not (
                    statement_start or call_prefix or call_syntax
                ):
                    continue

                # A module variable is used by assigning it or by calling a
                # member on it (gConn.Close).
                if kind == "variable" and not (assignment or member_access):
                    continue

                key = (path, target_path, name)
                if key in seen:
                    continue
                seen.add(key)
                edges.append(
                    _dependency(
                        path,
                        target_path,
                        {
                            "procedure": "procedure-call",
                            "variable": "variable-reference",
                            "type": "type-reference",
                            "form": "module-reference",
                        }.get(kind, "module-reference"),
                        language,
                        0.7,
                        texts[path],
                        match.start(),
                        "vb6 symbol reference",
                    )
                )

    edges.sort(
        key=lambda edge: (
            edge.source,
            edge.target,
            edge.dependency_type,
            edge.evidence.line or 0,
        )
    )
    return edges


def companion_edges(
    relative_path: str,
    language: str,
    text: str,
    project_paths: Iterable[str],
) -> list[Dependency]:
    """A .frm's companion .frx, and the components its header names."""

    edges: list[Dependency] = []
    known = set(project_paths)

    if language == "Visual Basic 6 Form":
        stem = relative_path[: -len(".frm")] if relative_path.lower().endswith(".frm") else relative_path
        for candidate in (f"{stem}.frx", f"{stem}.FRX"):
            if candidate in known and candidate != relative_path:
                edges.append(
                    _dependency(
                        relative_path,
                        candidate,
                        "companion-file",
                        language,
                        0.9,
                        text,
                        0,
                        "vb6 form companion",
                    )
                )
                break

        for match in _OBJECT_RE.finditer(text):
            raw = match.group(1)
            name = raw.rsplit(";", 1)[1] if ";" in raw else raw
            target = name.strip().strip('"')
            if not target:
                continue
            edges.append(
                _dependency(
                    relative_path,
                    target,
                    "component-reference",
                    language,
                    0.85,
                    text,
                    match.start(1),
                    "vb6 form component reference",
                )
            )

    return edges
