"""The four quoted cells are proved against the renderer's own output, one cell at a time.

The measurement in `test_v180` proved the *grammars* read a placeholder inside a quoted value.
That is not the same claim as "the renderer may write this cell": there the fixture was shaped
like the renderer's output, and here the text comes from `render()` itself, is placed in a
statement in that language, and is parsed by the pinned grammar.

Four conditions per cell, because a parser that returns a tree proves only that it returned one:
the edited text parses with no error node, the value is still a string literal and not another
type, every byte outside the replaced span is identical, and the secret is absent. A cell that
fails any of them stays refused.
"""

from __future__ import annotations

import pytest

from blackbox.repo import render as render_mod

SECRET = "s3cr3t-value"


def _nodes(node):
    yield node
    for child in node.children:
        yield from _nodes(child)


def _tree(grammar: str, text: str):
    import tree_sitter

    module = __import__(grammar)
    build = getattr(module, "language_php", None) or module.language
    parser = tree_sitter.Parser(tree_sitter.Language(build()))
    return parser.parse(text.encode("utf-8"))


def test_javascript_quoted_is_proved_against_the_renderers_output() -> None:
    """JavaScript, quoted: the renderer's own rendering, in a real statement, parsed."""

    rendered = render_mod.render("JavaScript", render_mod.QUOTED, render_mod.REDACT_PLACEHOLDER)
    original = 'const password = "' + SECRET + '";\n'
    edited = "const password = " + rendered + ";\n"

    assert render_mod.matrix()["expressible_cells"].count("JavaScript/quoted") == 1

    tree = _tree("tree_sitter_javascript", edited)
    assert not tree.root_node.has_error, "the edited JavaScript does not parse"

    strings = [n for n in _nodes(tree.root_node) if n.type == "string"]
    assert strings, "no string node in the edited tree"
    values = [edited.encode()[n.start_byte : n.end_byte].decode() for n in strings]
    assert rendered in values, f"the replacement is not a string literal: {values}"

    assert original.replace('"' + SECRET + '"', rendered) == edited, (
        "the edit is not confined to the span"
    )
    assert SECRET not in edited
    assert render_mod.PLACEHOLDER in edited


def test_java_quoted_is_proved_against_the_renderers_output() -> None:
    """Java, quoted: the renderer's own rendering, in a real statement, parsed."""

    rendered = render_mod.render("Java", render_mod.QUOTED, render_mod.REDACT_PLACEHOLDER)
    original = 'class App { String password = "' + SECRET + '"; }\n'
    edited = "class App { String password = " + rendered + "; }\n"

    assert "Java/quoted" in render_mod.matrix()["expressible_cells"]

    tree = _tree("tree_sitter_java", edited)
    assert not tree.root_node.has_error, "the edited Java does not parse"

    literals = [n for n in _nodes(tree.root_node) if n.type == "string_literal"]
    assert literals, "no string_literal node in the edited tree"
    values = [edited.encode()[n.start_byte : n.end_byte].decode() for n in literals]
    assert rendered in values, f"the replacement is not a string literal: {values}"

    assert original.replace('"' + SECRET + '"', rendered) == edited, (
        "the edit is not confined to the span"
    )
    assert SECRET not in edited
    assert render_mod.PLACEHOLDER in edited


def test_go_quoted_is_proved_against_the_renderers_output() -> None:
    """Go, quoted: the renderer's own rendering, in a real statement, parsed."""

    rendered = render_mod.render("Go", render_mod.QUOTED, render_mod.REDACT_PLACEHOLDER)
    original = 'package cell\n\nvar password = "' + SECRET + '"\n'
    edited = "package cell\n\nvar password = " + rendered + "\n"

    assert "Go/quoted" in render_mod.matrix()["expressible_cells"]

    tree = _tree("tree_sitter_go", edited)
    assert not tree.root_node.has_error, "the edited Go does not parse"

    literals = [n for n in _nodes(tree.root_node) if n.type == "interpreted_string_literal"]
    assert literals, "no interpreted_string_literal node in the edited tree"
    values = [edited.encode()[n.start_byte : n.end_byte].decode() for n in literals]
    assert rendered in values, f"the replacement is not a string literal: {values}"

    assert original.replace('"' + SECRET + '"', rendered) == edited, (
        "the edit is not confined to the span"
    )
    assert SECRET not in edited
    assert render_mod.PLACEHOLDER in edited


def test_php_quoted_is_proved_against_the_renderers_output() -> None:
    """PHP, quoted: the renderer's own rendering, in a real statement, parsed."""

    rendered = render_mod.render("PHP", render_mod.QUOTED, render_mod.REDACT_PLACEHOLDER)
    original = '<?php\n$password = "' + SECRET + '";\n'
    edited = "<?php\n$password = " + rendered + ";\n"

    assert "PHP/quoted" in render_mod.matrix()["expressible_cells"]

    tree = _tree("tree_sitter_php", edited)
    assert not tree.root_node.has_error, "the edited PHP does not parse"

    literals = [
        n for n in _nodes(tree.root_node) if n.type in {"string", "encapsed_string"}
    ]
    assert literals, "no string node in the edited tree"
    values = [edited.encode()[n.start_byte : n.end_byte].decode() for n in literals]
    assert rendered in values, f"the replacement is not a string literal: {values}"

    assert original.replace('"' + SECRET + '"', rendered) == edited, (
        "the edit is not confined to the span"
    )
    assert SECRET not in edited
    assert render_mod.PLACEHOLDER in edited


def test_the_matrix_moved_cell_by_cell_and_no_parser_is_down_by_the_same_count() -> None:
    """The count is computed, and the reason that shrinks is the one that should."""

    matrix = render_mod.matrix()
    assert matrix["cells"] == 18
    assert matrix["expressible"] == 8
    assert matrix["refused"] == 10
    assert sorted(matrix["expressible_cells"]) == [
        "Environment File/bare",
        "Go/quoted",
        "INI Configuration/bare",
        "JSON/quoted",
        "Java/quoted",
        "JavaScript/quoted",
        "PHP/quoted",
        "Python/quoted",
    ]
    # Four cells moved from "no parser" to proved, so that reason is down by four - and it is
    # now carried by nothing at all. The two YAML cells are refused for their own reason, which is
    # about what a YAML parse can prove and not about an install: sending the next reader to look
    # for a parser would be a wrong instruction dressed as a reason.
    assert [cell for cell, (reason, _) in render_mod._REFUSED.items() if reason == render_mod.NO_PARSER] == []
    assert [cell for cell, (reason, _) in render_mod._REFUSED.items() if reason == render_mod.YAML_UNPROVABLE] == [
        ("YAML", render_mod.BARE),
        ("YAML", render_mod.QUOTED),
    ]
