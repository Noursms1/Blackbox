"""The replacement a remediation may write: a closed enum, and a table of proved cells.

`docs/REMEDIATION-RENDERING.md` records why this exists. In one line: the sanitizer used to
write one bare token into every language, and in some of them that token is a syntax error,
so a "fix" could leave a file that no longer parses. A repair that breaks the file is a
second kind of damage, not a repair.

So a replacement is a **kind** from a closed enum, never a string supplied by a proposal:

- ``remove_value`` - drop the value;
- ``redact_placeholder`` - a fixed placeholder the tool owns;
- ``env_reference`` - read the value from an environment variable (a separate proposal);
- ``config_reference`` - read it from configuration (a separate proposal).

There is no field anywhere in the stored document for replacement text, and a document that
carries one is refused when it is read rather than ignored.

A cell is one (language, context) pair. A cell is **expressible** only when a fixture in this
module shows the edited file still parses - the parser is run, not assumed - and the cell is
then rendered from the kind. Every other cell raises ``ReplacementNotExpressible`` with the
reason, and nothing falls back from one kind to another behind the proposal's back.

Quoting a bare value to make it parse is a type change: the value was not a string and the
edit would make it one. That is refused, not done.
"""

from __future__ import annotations

import ast
import configparser
import importlib
import json

REMOVE_VALUE = "remove_value"
REDACT_PLACEHOLDER = "redact_placeholder"
ENV_REFERENCE = "env_reference"
CONFIG_REFERENCE = "config_reference"
KINDS = (REMOVE_VALUE, REDACT_PLACEHOLDER, ENV_REFERENCE, CONFIG_REFERENCE)

#: Bumped whenever a rendering changes. It is part of a proposal's identity: a proposal
#: written by an older renderer is not applicable, because its output is not this output.
RENDERER_VERSION = "1"

PLACEHOLDER = "REDACTED_SECRET"

QUOTED = "quoted"
BARE = "bare"
CONTEXTS = (QUOTED, BARE)

#: The five languages with a SECRET rule, plus the configuration formats the generic text
#: scanner reaches. The denominator of the matrix, stated rather than implied.
LANGUAGES = (
    "Python",
    "Java",
    "JavaScript",
    "Go",
    "PHP",
    "INI Configuration",
    "Environment File",
    "JSON",
    "YAML",
)

#: Why a cell cannot be expressed. Two reasons, and each cell carries one of them.
NO_RENDERING = "no_rendering_keeps_the_value_type"
NO_PARSER = "no_parser_in_this_environment_to_prove_the_edit"
#: YAML is refused for a different reason, and conflating the two sends the next reader looking
#: for an install. A YAML parse is not evidence that the structure survived - a parser carries
#: anchors, aliases, tags and duplicate keys, so it can expand or swallow while "parsing" - so the
#: condition is a safe parser plus a structural comparison, and neither exists here.
YAML_UNPROVABLE = "yaml_parse_does_not_prove_the_structure"


class OutputDoesNotParse(Exception):
    """The edited file does not parse: the repair would have broken it."""


class ReplacementNotExpressible(Exception):
    """A cell where this tool will not write a replacement, with the reason."""

    def __init__(self, language: str, context: str, reason: str, detail: str):
        self.language = language
        self.context = context
        self.reason = reason
        self.detail = detail
        super().__init__(f"replacement_not_expressible: {language}/{context}: {detail}")


def _parse_python(text: str) -> None:
    ast.parse(text)


def _parse_json(text: str) -> None:
    json.loads(text)


def _parse_ini(text: str) -> None:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.read_string("[cell]\n" + text if not text.lstrip().startswith("[") else text)


#: The tree-sitter grammar modules, by the language name this module uses. They are the same
#: distributions and the same versions `pyproject.toml` pins for the analyser: two versions of
#: one grammar are two judgements about the same file.
GRAMMARS = {
    "Java": "tree_sitter_java",
    "JavaScript": "tree_sitter_javascript",
    "Go": "tree_sitter_go",
    "PHP": "tree_sitter_php",
}

_TREE_SITTER_PARSERS: dict[str, object] = {}


def _tree_sitter_parser(language: str):
    """One parser per language, built once: a grammar is a C library and rebuilding it is waste."""

    parser = _TREE_SITTER_PARSERS.get(language)
    if parser is None:
        import tree_sitter

        module = importlib.import_module(GRAMMARS[language])
        build = getattr(module, "language_php", None) or module.language
        parser = tree_sitter.Parser(tree_sitter.Language(build()))
        _TREE_SITTER_PARSERS[language] = parser
    return parser


def _parse_with_grammar(language: str, text: str) -> None:
    """Parse with the language's own grammar, and refuse on any error node.

    An error node is the grammar saying it could not read the file, which is the same answer as
    a syntax error to a compiler: the repair would have broken it.
    """

    tree = _tree_sitter_parser(language).parse(text.encode("utf-8"))
    if tree.root_node.has_error:
        error = next((n for n in _walk(tree.root_node) if n.type == "ERROR"), None)
        where = f" at byte {error.start_byte}" if error is not None else ""
        raise ValueError(f"{language}: the edited text does not parse{where}")


def _walk(node):
    yield node
    for child in node.children:
        yield from _walk(child)


def _parse_javascript(text: str) -> None:
    _parse_with_grammar("JavaScript", text)


def _parse_java(text: str) -> None:
    _parse_with_grammar("Java", text)


def _parse_go(text: str) -> None:
    _parse_with_grammar("Go", text)


def _parse_php(text: str) -> None:
    _parse_with_grammar("PHP", text)


def _parse_env(text: str) -> None:
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "=" not in stripped:
            raise ValueError(f"not a key=value line: {stripped!r}")


#: cell -> (rendered form for redact_placeholder, the probe that must accept the edit)
_PROVED = {
    ("Python", QUOTED): ('"' + PLACEHOLDER + '"', _parse_python),
    ("JavaScript", QUOTED): ('"' + PLACEHOLDER + '"', _parse_javascript),
    ("Java", QUOTED): ('"' + PLACEHOLDER + '"', _parse_java),
    ("Go", QUOTED): ('"' + PLACEHOLDER + '"', _parse_go),
    ("PHP", QUOTED): ('"' + PLACEHOLDER + '"', _parse_php),
    ("JSON", QUOTED): ('"' + PLACEHOLDER + '"', _parse_json),
    ("INI Configuration", BARE): (PLACEHOLDER, _parse_ini),
    ("Environment File", BARE): (PLACEHOLDER, _parse_env),
}

#: cell -> why it is refused. Every cell not in _PROVED is here, and a test holds that.
_REFUSED = {
    ("Python", BARE): (NO_RENDERING, "a bare token is a syntax error where a value is expected, and quoting it would make the value a string it was not"),
    ("Java", BARE): (NO_RENDERING, "the value is not a bare token in this language: a bare identifier where a string value belongs is a different type, and in Java it does not compile"),
    ("JavaScript", BARE): (NO_RENDERING, "the value is not a bare token in this language: a bare identifier where a string value belongs is a different type, and in JavaScript it does not compile"),
    ("Go", BARE): (NO_RENDERING, "the value is not a bare token in this language: a bare identifier where a string value belongs is a different type, and in Go it does not compile"),
    ("PHP", BARE): (NO_RENDERING, "the value is not a bare token in this language: a bare identifier where a string value belongs is a different type, and in PHP it does not compile"),
    ("JSON", BARE): (NO_RENDERING, "a bare token is not a JSON value"),
    ("INI Configuration", QUOTED): (NO_RENDERING, "an INI value is a string already; adding quotes would put them in the value"),
    ("Environment File", QUOTED): (NO_RENDERING, "an environment value is a string already; adding quotes would put them in the value"),
    ("YAML", BARE): (YAML_UNPROVABLE, "a YAML parse is not proof that the structure survived: a parser carries anchors, aliases, tags and duplicate keys, so the condition is a safe parser plus a structural comparison before and after, and this build has neither"),
    ("YAML", QUOTED): (YAML_UNPROVABLE, "a YAML parse is not proof that the structure survived: a parser carries anchors, aliases, tags and duplicate keys, so the condition is a safe parser plus a structural comparison before and after, and this build has neither"),
}


def cells() -> list[tuple[str, str]]:
    """Every cell of the matrix: each language crossed with each context."""

    return [(language, context) for language in LANGUAGES for context in CONTEXTS]


def matrix() -> dict[str, object]:
    """The matrix with its denominator, for a report, a document or a test."""

    all_cells = cells()
    expressible = [cell for cell in all_cells if cell in _PROVED]
    refused = [cell for cell in all_cells if cell not in _PROVED]
    return {
        "languages": list(LANGUAGES),
        "contexts": list(CONTEXTS),
        "cells": len(all_cells),
        "expressible": len(expressible),
        "refused": len(refused),
        "expressible_cells": [f"{language}/{context}" for language, context in expressible],
        "refused_cells": [f"{language}/{context}" for language, context in refused],
        "renderer_version": RENDERER_VERSION,
    }


def context_of(line: str) -> str:
    """Whether the value on this line is a quoted string or a bare token.

    Read from the line's own shape, not from the value: the first non-space character after
    the separator decides, and nothing here keeps or returns the value.
    """

    for separator in ("=", ":"):
        if separator in line:
            rest = line.split(separator, 1)[1].lstrip()
            if rest[:1] in {'"', "'"}:
                return QUOTED
            return BARE
    return BARE


def render(language: str, context: str, kind: str) -> str:
    """The text this kind becomes in this cell, or a refusal naming why it cannot."""

    if kind not in KINDS:
        raise ValueError(f"unknown replacement kind: {kind!r}")
    if kind != REDACT_PLACEHOLDER:
        # The other three are their own proposals with their own renderings; until those
        # exist, asking for them here is a refusal rather than an invented syntax.
        raise ReplacementNotExpressible(
            language,
            context,
            NO_RENDERING,
            f"the {kind} rendering does not exist yet in this build",
        )
    cell = (language, context)
    if cell in _PROVED:
        return _PROVED[cell][0]
    reason, detail = _REFUSED.get(cell, (NO_RENDERING, "this cell is not in the matrix"))
    raise ReplacementNotExpressible(language, context, reason, detail)


#: The parser each proved language is checked with. A language without one cannot be
#: proved at all, and its cells are refused above rather than parsed on trust.
_PARSERS = {
    "Python": _parse_python,
    "JavaScript": _parse_javascript,
    "Java": _parse_java,
    "Go": _parse_go,
    "PHP": _parse_php,
    "JSON": _parse_json,
    "INI Configuration": _parse_ini,
    "Environment File": _parse_env,
}


def parse_edited(language: str, text: str) -> None:
    """Run this language's parser over the whole edited file.

    `prove` checks a fixture once, at the moment the cell was added to the matrix. This
    checks the file that is actually about to be written, which is a different claim: the
    cell was proved against a fixture, and this file is not that fixture.
    """

    parser = _PARSERS.get(language)
    if parser is None:
        raise ReplacementNotExpressible(
            language, BARE, NO_PARSER, "no parser for this language in this build"
        )
    try:
        parser(text)
    except Exception as exc:  # noqa: BLE001 - any parse failure is the same refusal
        raise OutputDoesNotParse(f"{language}: {exc}") from exc


def prove(language: str, context: str, kind: str = REDACT_PLACEHOLDER) -> None:
    """Run the cell's parser over an edited fixture. Raises if the edit does not parse.

    The fixture is the shape the sanitizer actually produces: `key=<value>` or
    `key: <value>`, with the value replaced by this kind's rendering.
    """

    rendered = render(language, context, kind)
    if language == "JSON":
        original = '{"password": "s3cr3t-value"}\n'
        edited = '{"password": ' + rendered + "}\n"
        _parse_json(edited)
        return
    if language == "Python":
        original = 'password = "s3cr3t-value"\n'
        edited = "password = " + rendered + "\n"
        _parse_python(edited)
        return
    if language == "JavaScript":
        edited = "const password = " + rendered + ";\n"
        _parse_javascript(edited)
        return
    if language == "Java":
        edited = "class App { String password = " + rendered + "; }\n"
        _parse_java(edited)
        return
    if language == "Go":
        edited = "package cell\n\nvar password = " + rendered + "\n"
        _parse_go(edited)
        return
    if language == "PHP":
        edited = "<?php\n$password = " + rendered + ";\n"
        _parse_php(edited)
        return
    original = "password=s3cr3t-value\n"
    edited = "password=" + rendered + "\n"
    if language == "INI Configuration":
        _parse_ini(edited)
        return
    if language == "Environment File":
        _parse_env(edited)
        return
    raise ReplacementNotExpressible(
        language, context, NO_PARSER, "no probe exists for this language in this build"
    )
