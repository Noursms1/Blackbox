from __future__ import annotations

import re
from typing import Any

CREATE_RE = re.compile(r"(?is)CREATE\s+TABLE\s+([\[\]\w.\"]+)\s*\((.*?)\)\s*;")
FK_RE = re.compile(
    r"(?i)FOREIGN\s+KEY\s*\(([^)]+)\)\s*REFERENCES\s+([\[\]\w.\"]+)\s*\(([^)]+)\)"
)
CONSTRAINT_RE = re.compile(r"(?i)^(?:CONSTRAINT|PRIMARY\s+KEY|FOREIGN\s+KEY|UNIQUE|CHECK)\b")
FORM_NAME_RE = re.compile(r"(?im)^\s*Begin\s+VB\.Form\s+([A-Za-z_]\w*)")
CAPTION_RE = re.compile(r'(?im)^\s*Caption\s*=\s*"([^"]*)"')
CONTROL_RE = re.compile(r"(?im)^\s*Begin\s+([\w.]+)\s+([A-Za-z_]\w*)")
HANDLER_RE = re.compile(r"(?im)^\s*(?:Private|Public)?\s*Sub\s+([A-Za-z_]\w*)_([A-Za-z_]\w*)\s*\(")
HEADING_RE = re.compile(r"(?m)^(#{1,6})\s+(.+?)\s*$")
LIST_ITEM_RE = re.compile(r"(?m)^\s*(?:[-*]|\d+[.)])\s+(.+?)\s*$")
VBP_KEY_RE = re.compile(r"(?im)^([A-Za-z0-9]+)=(.+)$")


def _line(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def parse_schema(relative_path: str, text: str) -> list[dict[str, Any]]:
    """Tables, columns and foreign keys from the DDL that ships with the system."""

    tables: list[dict[str, Any]] = []

    for match in CREATE_RE.finditer(text):
        name = match.group(1).strip('[]"')
        body = match.group(2)
        foreign: dict[str, str] = {}
        for fk in FK_RE.finditer(body):
            column = fk.group(1).strip('[]" ').lower()
            foreign[column] = fk.group(2).strip('[]"')
        columns: list[dict[str, Any]] = []
        for raw in body.splitlines():
            line = raw.strip().rstrip(",")
            if not line or CONSTRAINT_RE.match(line):
                continue
            column = re.match(r'([\[\]\w"]+)\s+([A-Za-z]+(?:\([^)]*\))?)', line)
            if not column:
                continue
            column_name = column.group(1).strip('[]"')
            columns.append(
                {
                    "name": column_name,
                    "type": column.group(2),
                    "primary_key": bool(re.search(r"(?i)PRIMARY\s+KEY", line)),
                    "references": foreign.get(column_name.lower()),
                }
            )
        tables.append(
            {
                "file": relative_path,
                "name": name,
                "line": _line(text, match.start()),
                "columns": columns,
            }
        )

    return tables


def parse_project_entry(relative_path: str, text: str) -> dict[str, Any]:
    """The entry point and build identity a .vbp declares."""

    values = {key.lower(): value.strip().strip('"') for key, value in VBP_KEY_RE.findall(text)}
    return {
        "file": relative_path,
        "startup": values.get("startup", ""),
        "project_name": values.get("name", ""),
        "title": values.get("title", ""),
        "exe_name": values.get("exename32", ""),
        "version": ".".join(
            part
            for part in (
                values.get("majorver"),
                values.get("minorver"),
                values.get("revisionver"),
            )
            if part
        ),
    }


def describe_form(relative_path: str, text: str) -> dict[str, Any]:
    """What a form shows and which handlers it runs."""

    name = ""
    form = FORM_NAME_RE.search(text)
    if form:
        name = form.group(1)
    caption = ""
    caption_match = CAPTION_RE.search(text)
    if caption_match:
        caption = caption_match.group(1)

    controls = [
        {"type": match.group(1), "name": match.group(2)}
        for match in CONTROL_RE.finditer(text)
        if not match.group(1).lower().endswith(".form")
    ]
    handlers = [
        {"control": match.group(1), "event": match.group(2), "line": _line(text, match.start())}
        for match in HANDLER_RE.finditer(text)
    ]

    return {
        "file": relative_path,
        "name": name,
        "caption": caption,
        "controls": controls,
        "handlers": handlers,
    }


def read_document(relative_path: str, text: str) -> dict[str, Any]:
    """A written document: its headings and its stated requirements."""

    headings = [
        {"level": len(match.group(1)), "text": match.group(2), "line": _line(text, match.start())}
        for match in HEADING_RE.finditer(text)
    ]
    requirements = [
        {"line": _line(text, match.start()), "text": " ".join(match.group(1).split())}
        for match in LIST_ITEM_RE.finditer(text)
    ]

    return {
        "file": relative_path,
        "title": headings[0]["text"] if headings else "",
        "headings": headings,
        "requirements": requirements,
    }
