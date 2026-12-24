"""JavaScript and TypeScript, read from a parse tree rather than from a pattern.

The project already shipped the `tree-sitter-javascript` and
`tree-sitter-typescript` grammars and imported neither. This adapter is what
they were for: imports and symbols for the four labels the detector writes for
those languages, read from nodes rather than matched with a regular expression.

What it reads, and nothing else:

- imports: `import ... from "x"`, `import "x"`, `export ... from "x"`,
  `require("x")` and `import("x")`, each with the line of the statement;
- symbols: function and class declarations, class methods, a variable bound to a
  function or an arrow function, and, in TypeScript, interfaces, type aliases
  and enums.

What it does not do: it is not a call graph, and it does not resolve a module
specifier to a file in the tree. A JavaScript import stays an edge to a named
target, exactly as it was when a regular expression found it; what changes is
that the parser found it, with its line, and found the shapes a line scan cannot
see (a multi-line import, a re-export, a function bound to a `const`).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from blackbox.adapters.base import LanguageAdapter
from blackbox.models import BusinessRule, Dependency, Evidence, Symbol

try:  # pragma: no cover - availability handled explicitly
    from tree_sitter import Language, Parser
    import tree_sitter_javascript
    import tree_sitter_typescript

    _TS_AVAILABLE = True
except Exception:  # pragma: no cover
    Language = Parser = None  # type: ignore
    tree_sitter_javascript = tree_sitter_typescript = None  # type: ignore
    _TS_AVAILABLE = False


# The four labels the detector writes, and the grammar that reads each.
JAVASCRIPT_LANGUAGES = frozenset(
    {"JavaScript", "JavaScript JSX", "TypeScript", "TypeScript TSX"}
)

MAX_PARSE_BYTES = 50 * 1024 * 1024

# Node types that declare a name. Kept as data so a grammar change is a one-line
# change here rather than a branch in the walk.
_DECLARATIONS: dict[str, str] = {
    "function_declaration": "function",
    "generator_function_declaration": "function",
    "class_declaration": "class",
    "method_definition": "method",
    "interface_declaration": "interface",
    "type_alias_declaration": "type",
    "enum_declaration": "enum",
}

_FUNCTION_VALUES = frozenset(
    {"arrow_function", "function_expression", "function", "generator_function"}
)


def _text(node: Any, source: bytes) -> str:
    return source[node.start_byte : node.end_byte].decode("utf-8", "replace")


def _walk(node: Any):
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        for index in range(current.named_child_count - 1, -1, -1):
            child = current.named_child(index)
            if child is not None:
                stack.append(child)


def _unquote(node: Any, source: bytes) -> str:
    raw = _text(node, source).strip()
    for quote in ('"', "'", "`"):
        if len(raw) >= 2 and raw.startswith(quote) and raw.endswith(quote):
            return raw[1:-1]
    return raw


class JavaScriptAdapter(LanguageAdapter):
    id = "javascript"
    name = "JavaScript and TypeScript adapter"
    maturity = "heuristic"
    parser = "tree-sitter-javascript"

    def __init__(self) -> None:
        self._parsers: dict[str, Any] = {}
        if _TS_AVAILABLE:
            self._parsers["JavaScript"] = Parser(
                Language(tree_sitter_javascript.language())
            )
            self._parsers["JavaScript JSX"] = self._parsers["JavaScript"]
            self._parsers["TypeScript"] = Parser(
                Language(tree_sitter_typescript.language_typescript())
            )
            self._parsers["TypeScript TSX"] = Parser(
                Language(tree_sitter_typescript.language_tsx())
            )

    def supports(self, language: str) -> bool:
        return language in JAVASCRIPT_LANGUAGES

    def parser_for(self, language: str) -> str:
        return parser_name(language)

    def _parser_for(self, language: str):
        parser = self._parsers.get(language)
        if parser is None:
            raise RuntimeError(
                "the JavaScript grammars are not installed; "
                "pip install tree-sitter-javascript tree-sitter-typescript"
            )
        return parser

    def _parse(self, language: str, text: str):
        data = text.encode("utf-8")
        if len(data) > MAX_PARSE_BYTES:
            raise ValueError("source exceeds the maximum parse size")
        return self._parser_for(language).parse(data), data

    def extract_dependencies(
        self, relative_path: str, language: str, text: str
    ) -> list[Dependency]:
        if not self.supports(language):
            return []
        try:
            tree, source = self._parse(language, text)
        except (RuntimeError, ValueError):
            return []

        deps: list[Dependency] = []
        for node in _walk(tree.root_node):
            target = ""
            kind = ""
            if node.type in {"import_statement", "export_statement"}:
                source_node = node.child_by_field_name("source")
                if source_node is None:
                    continue
                target = _unquote(source_node, source)
                kind = (
                    "module-import"
                    if node.type == "import_statement"
                    else "module-export"
                )
            elif node.type == "call_expression":
                function = node.child_by_field_name("function")
                if function is None:
                    continue
                name = _text(function, source)
                if name not in {"require", "import"}:
                    continue
                arguments = node.child_by_field_name("arguments")
                if arguments is None or not arguments.named_children:
                    continue
                first = arguments.named_children[0]
                if first.type not in {"string", "template_string"}:
                    continue
                target = _unquote(first, source)
                kind = "require" if name == "require" else "dynamic-import"
            if not target:
                continue
            line = node.start_point[0] + 1
            deps.append(
                Dependency(
                    source=relative_path,
                    target=target,
                    dependency_type=kind,
                    language=language,
                    confidence=0.99,
                    evidence=Evidence(
                        file=relative_path,
                        line=line,
                        excerpt=" ".join(_text(node, source).split())[:180],
                        method=f"tree-sitter ({self.parser})",
                    ),
                )
            )
        return deps

    def extract_symbols(
        self, relative_path: str, language: str, text: str
    ) -> list[Symbol]:
        if not self.supports(language):
            return []
        try:
            tree, source = self._parse(language, text)
        except (RuntimeError, ValueError):
            return []

        symbols: list[Symbol] = []
        for node in _walk(tree.root_node):
            kind = _DECLARATIONS.get(node.type)
            if kind is not None:
                name_node = node.child_by_field_name("name")
                if name_node is None:
                    continue
                symbols.append(
                    Symbol(
                        file=relative_path,
                        name=_text(name_node, source),
                        symbol_type=kind,
                        line=name_node.start_point[0] + 1,
                        language=language,
                        confidence=0.99,
                    )
                )
                continue
            if node.type != "variable_declarator":
                continue
            value = node.child_by_field_name("value")
            if value is None or value.type not in _FUNCTION_VALUES:
                continue
            name_node = node.child_by_field_name("name")
            if name_node is None or name_node.type != "identifier":
                continue
            symbols.append(
                Symbol(
                    file=relative_path,
                    name=_text(name_node, source),
                    symbol_type="function",
                    line=name_node.start_point[0] + 1,
                    language=language,
                    confidence=0.99,
                )
            )
        return symbols

    def extract_business_rules(
        self, relative_path: str, language: str, text: str
    ) -> list[BusinessRule]:
        # A JavaScript business rule needs the data model behind it, and this
        # adapter reads structure only. Saying so is cheaper than a guess.
        return []

    def extract_findings(
        self, relative_path: str, language: str, text: str
    ) -> list[dict[str, Any]]:
        # The rule packs answer the findings question for these languages; this
        # adapter does not report a second time for the same line.
        return []


def parser_name(language: str) -> str:
    """The grammar that reads this label, for the report to name."""

    if language in {"TypeScript", "TypeScript TSX"}:
        return "tree-sitter-typescript"
    return "tree-sitter-javascript"


def parse_path(path: str | Path) -> str:
    return Path(path).suffix.lower()
