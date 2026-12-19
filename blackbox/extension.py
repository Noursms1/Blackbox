"""A browser extension, read from its manifest.

The manifest is the entry point of an extension: it names the background
script, the content scripts, the popup and the options page, and the
permissions the whole thing runs under. Reading it is what makes the rest of
the project understandable: without it the background script has no caller,
because nothing in the code calls it - the browser does.

Only the fields that carry behaviour are read, and a manifest that does not
parse is reported as such rather than half-understood.
"""

from __future__ import annotations

import json
from typing import Any


def parse_manifest(text: str) -> dict[str, Any] | None:
    """The declared structure of an extension, or None if this is not one."""

    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return None
    if not isinstance(data, dict) or "manifest_version" not in data:
        return None

    background = data.get("background") or {}
    workers: list[str] = []
    if isinstance(background, dict):
        if isinstance(background.get("service_worker"), str):
            workers.append(background["service_worker"])
        for script in background.get("scripts") or []:
            if isinstance(script, str):
                workers.append(script)

    content_scripts: list[str] = []
    for entry in data.get("content_scripts") or []:
        if not isinstance(entry, dict):
            continue
        for script in entry.get("js") or []:
            if isinstance(script, str):
                content_scripts.append(script)

    pages: list[str] = []
    action = data.get("action") or data.get("browser_action") or {}
    if isinstance(action, dict) and isinstance(action.get("default_popup"), str):
        pages.append(action["default_popup"])
    options = data.get("options_ui") or {}
    if isinstance(options, dict) and isinstance(options.get("page"), str):
        pages.append(options["page"])
    if isinstance(data.get("options_page"), str):
        pages.append(data["options_page"])

    return {
        "manifest_version": data.get("manifest_version"),
        "name": str(data.get("name") or ""),
        "version": str(data.get("version") or ""),
        "background": workers,
        "content_scripts": content_scripts,
        "pages": pages,
        "permissions": [str(item) for item in data.get("permissions") or []],
        "host_permissions": [
            str(item) for item in data.get("host_permissions") or []
        ],
    }


def declared_targets(manifest: dict[str, Any]) -> list[tuple[str, str]]:
    """Every file the manifest makes the browser load, with what it is."""

    targets: list[tuple[str, str]] = []
    for worker in manifest.get("background") or []:
        targets.append((worker, "background script, started by the browser"))
    for script in manifest.get("content_scripts") or []:
        targets.append((script, "content script, injected into a page"))
    for page in manifest.get("pages") or []:
        targets.append((page, "extension page the user can open"))
    return targets
