"""Each of the four grammars, at the version the engine pins, reads a rendered replacement.

This is a measurement, not a claim. The ruling's expectation was that a quoted value becomes
expressible in JavaScript, Java, Go and PHP and a bare one stays refused; an expectation is not
a result, so each cell is parsed here with the pinned grammar and asserted on its own.

Four conditions per cell, because a parser that returns a tree proves only that it returned a
tree: the edited text parses with no error node, the value is still a string literal and not a
different type, the bytes outside the replaced span are identical, and the secret is absent from
the result. A cell that fails any of them stays refused, and the reason is the failure.
"""

from __future__ import annotations

import pytest

import tree_sitter

# The four grammars are hard dependencies in pyproject.toml, so a missing one is a failure
# here rather than a skip: a cell that silently stops being measured is the claim without the
# proof, which is what this file exists to stop.

SECRET = "SuperSecret123"
PLACEHOLDER = "REDACTED_SECRET"

#: One fixture per language, in the shape the renderer would edit: the secret inside a quoted
#: value. The span is the quoted literal including its quotes.
FIXTURES = {
    "JavaScript": {
        "grammar": "tree_sitter_javascript",
        "before": 'const password = "SuperSecret123";\n',
        "after": 'const password = "REDACTED_SECRET";\n',
        "span": '"SuperSecret123"',
        "replacement": '"REDACTED_SECRET"',
        "string_nodes": {"string"},
    },
    "Java": {
        "grammar": "tree_sitter_java",
        "before": 'class A { String password = "SuperSecret123"; }\n',
        "after": 'class A { String password = "REDACTED_SECRET"; }\n',
        "span": '"SuperSecret123"',
        "replacement": '"REDACTED_SECRET"',
        "string_nodes": {"string_literal"},
    },
    "Go": {
        "grammar": "tree_sitter_go",
        "before": 'package a\n\nvar password = "SuperSecret123"\n',
        "after": 'package a\n\nvar password = "REDACTED_SECRET"\n',
        "span": '"SuperSecret123"',
        "replacement": '"REDACTED_SECRET"',
        "string_nodes": {"interpreted_string_literal"},
    },
    "PHP": {
        "grammar": "tree_sitter_php",
        "before": '<?php\n$password = "SuperSecret123";\n',
        "after": '<?php\n$password = "REDACTED_SECRET";\n',
        "span": '"SuperSecret123"',
        "replacement": '"REDACTED_SECRET"',
        "string_nodes": {"string", "encapsed_string"},
    },
}


def _language(grammar: str):
    module = __import__(grammar)
    # The PHP grammar exposes `language_php` rather than `language`; the others expose one.
    build = getattr(module, "language_php", None) or module.language
    return tree_sitter.Language(build())


def _parser(grammar: str):
    return tree_sitter.Parser(_language(grammar))


def _nodes(node):
    """Every node, not only the leaves: a string literal is a parent with quote children."""

    yield node
    for child in node.children:
        yield from _nodes(child)


@pytest.mark.parametrize("language", sorted(FIXTURES))
def test_the_edited_file_parses_and_the_value_keeps_its_type(language: str) -> None:
    cell = FIXTURES[language]
    parser = _parser(cell["grammar"])

    # Condition 1: the edited text parses, with no error node anywhere in the tree.
    tree = parser.parse(cell["after"].encode("utf-8"))
    assert not tree.root_node.has_error, (
        f"{language}: the edited file does not parse, so the cell is refused, not proved"
    )

    # Condition 2: the replacement sits in a string literal - the type did not change.
    leaves = [n for n in _nodes(tree.root_node) if n.type in cell["string_nodes"]]
    assert leaves, f"{language}: no {cell['string_nodes']} node in the edited tree"
    assert any(
        cell["after"].encode("utf-8")[n.start_byte : n.end_byte].decode() == cell["replacement"]
        for n in leaves
    ), f"{language}: the replacement is not a string literal value"

    # Condition 3: the change is confined to the span - every byte outside it is identical.
    before, after = cell["before"], cell["after"]
    assert before.replace(cell["span"], cell["replacement"]) == after, (
        f"{language}: the fixture's edit is not confined to the span it names"
    )

    # Condition 4: the secret is absent from the result.
    assert SECRET not in after
    assert PLACEHOLDER in after


@pytest.mark.parametrize("language", sorted(FIXTURES))
def test_the_grammar_is_the_version_the_engine_pins(language: str) -> None:
    """The grammar here is the one the engine uses, at the version pyproject.toml pins."""

    from pathlib import Path

    import importlib.metadata as metadata

    pinned = {}
    for line in Path(__file__).resolve().parents[1].joinpath("pyproject.toml").read_text().splitlines():
        line = line.strip().strip(",").strip('"')
        if line.startswith("tree-sitter") and "==" in line:
            name, version = line.split("==", 1)
            pinned[name] = version

    cell = FIXTURES[language]
    module = __import__(cell["grammar"])
    distribution = cell["grammar"].replace("_", "-")
    assert distribution in pinned, f"{distribution} is not pinned in pyproject.toml"
    installed = metadata.version(distribution)
    assert installed == pinned[distribution], (
        f"{distribution} is {installed} here and pinned at {pinned[distribution]}: a second"
        " version of a grammar is a second judgement about the same file"
    )
    assert module is not None
