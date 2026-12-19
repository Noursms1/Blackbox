"""HTML: what a page is, what it holds, and what it loads.

A browser extension's screens live in HTML. Without this adapter the report
could say a .html file was not analysed, which is true and useless; with it the
page becomes a screen with a title, a form, its fields, its inline script and
the assets it pulls in.

Heuristic by construction: it reads structure with regular expressions, not a
DOM parser, and the report says so in the per-adapter limits.
"""

from __future__ import annotations

import re
from html import unescape

from blackbox.adapters.base import LanguageAdapter
from blackbox.models import BusinessRule, Dependency, Evidence, Symbol

_TAG = re.compile(r"<([a-zA-Z][a-zA-Z0-9]*)\b([^>]*)>", re.S)
_ATTR = re.compile(r"([a-zA-Z_:][-a-zA-Z0-9_:.]*)\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)")
_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.S | re.I)
_INLINE_SCRIPT = re.compile(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", re.S | re.I)
_FORM = re.compile(r"<form\b([^>]*)>(.*?)</form>", re.S | re.I)
_FIELD = re.compile(
    r"<(input|select|textarea|button)\b([^>]*)>", re.S | re.I
)
_ASSET_ATTRS = {
    "script": ("src",),
    "link": ("href",),
    "img": ("src",),
    "iframe": ("src",),
    "source": ("src",),
    "video": ("src",),
    "audio": ("src",),
}
_FIELD_TYPES = {"input", "select", "textarea", "button"}


def _attributes(raw: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for match in _ATTR.finditer(raw or ""):
        name = match.group(1).lower()
        value = match.group(2).strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        found.setdefault(name, unescape(value))
    return found


def _line(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def describe_page(relative_path: str, text: str) -> dict:
    """The screen a page represents: title, forms, fields, scripts, assets."""

    title = ""
    match = _TITLE.search(text)
    if match:
        title = " ".join(unescape(match.group(1)).split())[:120]

    forms = []
    for form in _FORM.finditer(text):
        attributes = _attributes(form.group(1))
        fields = []
        for field in _FIELD.finditer(form.group(2)):
            field_attributes = _attributes(field.group(2))
            fields.append(
                {
                    "tag": field.group(1).lower(),
                    "type": field_attributes.get("type", ""),
                    "name": field_attributes.get("name", ""),
                    "id": field_attributes.get("id", ""),
                    "label": field_attributes.get("aria-label", "")
                    or field_attributes.get("placeholder", ""),
                }
            )
        forms.append(
            {
                "id": attributes.get("id", ""),
                "name": attributes.get("name", ""),
                "action": attributes.get("action", ""),
                "method": attributes.get("method", "").upper(),
                "fields": fields,
                "line": _line(text, form.start()),
            }
        )

    inline_scripts = [
        {
            "line": _line(text, match.start()),
            "lines": match.group(1).count("\n") + 1,
            "chars": len(match.group(1).strip()),
        }
        for match in _INLINE_SCRIPT.finditer(text)
        if match.group(1).strip()
    ]

    assets = []
    for tag in _TAG.finditer(text):
        name = tag.group(1).lower()
        attributes = _attributes(tag.group(2))
        for attribute in _ASSET_ATTRS.get(name, ()):
            value = attributes.get(attribute, "")
            if value and not value.startswith(("#", "data:")):
                assets.append(
                    {
                        "tag": name,
                        "target": value,
                        "line": _line(text, tag.start()),
                    }
                )

    return {
        "file": relative_path,
        "title": title,
        "forms": forms,
        "inline_scripts": inline_scripts,
        "assets": assets,
    }


class HtmlAdapter(LanguageAdapter):
    id = "html"
    name = "HTML Page Adapter"
    maturity = "heuristic"

    def supports(self, language: str) -> bool:
        return language == "HTML"

    def extract_dependencies(
        self, relative_path: str, language: str, text: str
    ) -> list[Dependency]:
        page = describe_page(relative_path, text)
        dependencies: list[Dependency] = []
        for asset in page["assets"]:
            target = str(asset["target"]).lstrip("./")
            dependencies.append(
                Dependency(
                    source=relative_path,
                    target=target,
                    dependency_type="asset-reference",
                    language="HTML",
                    confidence=0.8,
                    evidence=Evidence(
                        file=relative_path,
                        line=asset["line"],
                        excerpt=f'{asset["tag"]} -> {target}'[:180],
                        method="html attribute",
                    ),
                )
            )
        for form in page["forms"]:
            if form["action"]:
                dependencies.append(
                    Dependency(
                        source=relative_path,
                        target=str(form["action"]).lstrip("./"),
                        dependency_type="form-action",
                        language="HTML",
                        confidence=0.7,
                        evidence=Evidence(
                            file=relative_path,
                            line=form["line"],
                            excerpt=f'form action={form["action"]}'[:180],
                            method="html attribute",
                        ),
                    )
                )
        return dependencies

    def extract_symbols(
        self, relative_path: str, language: str, text: str
    ) -> list[Symbol]:
        page = describe_page(relative_path, text)
        symbols: list[Symbol] = []
        if page["title"]:
            symbols.append(
                Symbol(
                    file=relative_path,
                    name=page["title"],
                    symbol_type="page-title",
                    line=1,
                    language="HTML",
                    confidence=0.9,
                )
            )
        for form in page["forms"]:
            for field in form["fields"]:
                name = field["name"] or field["id"]
                if not name:
                    continue
                symbols.append(
                    Symbol(
                        file=relative_path,
                        name=name,
                        symbol_type=f"field:{field['tag']}"
                        + (f":{field['type']}" if field["type"] else ""),
                        line=form["line"],
                        language="HTML",
                        confidence=0.7,
                    )
                )
        return symbols

    def extract_business_rules(
        self, relative_path: str, language: str, text: str
    ) -> list[BusinessRule]:
        # A page states no rule of its own; the rules live in the script behind
        # it. Claiming otherwise would be inventing an analysis.
        return []
