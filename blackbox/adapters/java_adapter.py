"""Java adapter (v0.7) — tree-sitter-java static analysis.

Queries are static strings only (never interpolated with user input).
Security findings map to existing ledger codes:
- SEC-JAVA-EXEC / SEC-JAVA-SQLI -> SEC-INJECT
- SEC-JAVA-SECRET -> SEC-SECRET
No new ledger codes in v0.7.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from blackbox.adapters.base import LanguageAdapter
from blackbox.ledger.mapping import redact_secret
from blackbox.models import BusinessRule, Dependency, Evidence, Symbol

try:
    from tree_sitter import Language, Parser, Query, QueryCursor
    import tree_sitter_java as tsjava
    _TS_AVAILABLE = True
except Exception:  # pragma: no cover - availability handled explicitly
    Language = Parser = Query = QueryCursor = tsjava = None  # type: ignore
    _TS_AVAILABLE = False


MAX_PARSE_BYTES = 50 * 1024 * 1024  # reuse v0.5 huge-file guard

# Static query strings (no interpolation).
_Q_IMPORTS = "(import_declaration (scoped_identifier) @import)"
_Q_IMPORTS_NAME = "(import_declaration name: (_) @import)"
_Q_CLASSES = "(class_declaration name: (identifier) @name)"
_Q_METHODS = "(method_declaration name: (identifier) @name)"
_Q_METHOD_INVOCATIONS = "(method_invocation) @call"
_Q_STRING_LITERALS = "(string_literal) @str"
_Q_ASSIGNMENTS = "(variable_declarator name: (identifier) @name value: (string_literal) @val)"


@dataclass
class ParsedFile:
    path: str
    language: str = "java"
    imports: list[str] = field(default_factory=list)
    classes: list[Symbol] = field(default_factory=list)
    methods: list[Symbol] = field(default_factory=list)
    calls: list[dict[str, Any]] = field(default_factory=list)
    raw_bytes: bytes = b""


def _node_text(source: bytes, node) -> str:
    return source[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def _walk(node):
    # iterative traversal (no recursion)
    stack = [node]
    while stack:
        cur = stack.pop()
        yield cur
        # push children in reverse to preserve order
        for i in range(cur.named_child_count - 1, -1, -1):
            child = cur.named_child(i)
            if child is not None:
                stack.append(child)


class JavaAdapter(LanguageAdapter):
    id = "java"
    name = "Java Adapter"
    maturity = "experimental"
    parser = "tree-sitter-java"

    def __init__(self) -> None:
        self._parser = None
        self._lang = None
        if _TS_AVAILABLE:
            self._lang = Language(tsjava.language())
            self._parser = Parser(self._lang)

    def _ensure_parser(self):
        if not _TS_AVAILABLE or self._parser is None or self._lang is None:
            raise RuntimeError("tree-sitter-java is not available")
        return self._parser, self._lang

    def detect(self, path: Path) -> bool:
        return Path(path).suffix.lower() == ".java"

    def supports(self, language: str) -> bool:
        return (language or "").lower() == "java"

    def _parse_tree(self, source_bytes: bytes):
        parser, _lang = self._ensure_parser()
        if len(source_bytes) > MAX_PARSE_BYTES:
            raise ValueError("java source exceeds max parse size")
        return parser.parse(source_bytes)

    def parse(self, path: Path, source: bytes) -> ParsedFile:
        rel = str(path)
        source_bytes = source if isinstance(source, (bytes, bytearray)) else str(source).encode("utf-8")
        tree = self._parse_tree(bytes(source_bytes))
        root = tree.root_node
        pf = ParsedFile(path=rel, language="java", raw_bytes=bytes(source_bytes))

        for node in _walk(root):
            if node.type == "import_declaration":
                # collect scoped/identifier text without 'import' and ';'
                text = _node_text(source_bytes, node)
                text = text.strip()
                if text.startswith("import "):
                    text = text[len("import "):]
                if text.endswith(";"):
                    text = text[:-1]
                text = text.strip()
                # skip static imports prefix
                if text.startswith("static "):
                    text = text[len("static "):].strip()
                if text:
                    pf.imports.append(text)
            elif node.type == "class_declaration":
                name_node = node.child_by_field_name("name")
                if name_node is not None:
                    pf.classes.append(Symbol(
                        file=rel,
                        name=_node_text(source_bytes, name_node),
                        symbol_type="class",
                        line=name_node.start_point[0] + 1,
                        language="java",
                        confidence=0.99,
                    ))
            elif node.type == "method_declaration":
                name_node = node.child_by_field_name("name")
                if name_node is not None:
                    pf.methods.append(Symbol(
                        file=rel,
                        name=_node_text(source_bytes, name_node),
                        symbol_type="method",
                        line=name_node.start_point[0] + 1,
                        language="java",
                        confidence=0.99,
                    ))
            elif node.type == "method_invocation":
                name_node = node.child_by_field_name("name")
                obj_node = node.child_by_field_name("object")
                args_node = node.child_by_field_name("arguments")
                pf.calls.append({
                    "name": _node_text(source_bytes, name_node) if name_node else "",
                    "object": _node_text(source_bytes, obj_node) if obj_node else "",
                    "args": args_node,
                    "node": node,
                    "line": node.start_point[0] + 1,
                })

        return pf

    def extract_dependencies(self, relative_path: str, language: str, text: str) -> list[Dependency]:
        if not self.supports(language):
            return []
        pf = self.parse(Path(relative_path), text.encode("utf-8"))
        deps: list[Dependency] = []
        for imp in pf.imports:
            deps.append(Dependency(
                source=relative_path,
                target=imp,
                dependency_type="import",
                language="java",
                confidence=0.99,
                evidence=Evidence(
                    file=relative_path,
                    line=None,
                    excerpt=f"import {imp};",
                    method="tree-sitter-java",
                ),
            ))
        return deps

    def extract_symbols(self, relative_path: str, language: str, text: str) -> list[Symbol]:
        if not self.supports(language):
            return []
        pf = self.parse(Path(relative_path), text.encode("utf-8"))
        return [*pf.classes, *pf.methods]

    def extract_business_rules(self, relative_path: str, language: str, text: str) -> list[BusinessRule]:
        """v0.7: no Java business rules (only security findings)."""
        return []

    # --- security findings (used by engine integration) ---

    def _is_string_literal(self, node) -> bool:
        return node is not None and node.type == "string_literal"

    def _has_concatenation(self, node) -> bool:
        if node is None:
            return False
        for n in _walk(node):
            if n.type == "binary_expression":
                # check operator '+'
                op = n.child_by_field_name("operator")
                if op is not None and _node_text(n.start_tree.root_node.text if False else b"", op) == "+":
                    return True
                # fallback: scan children text
                for c in range(n.child_count):
                    ch = n.child(c)
                    if ch is not None and not ch.is_named and _node_text(self._last_source, ch) == "+":
                        return True
            if n.type == "binary_expression":
                # simple textual check
                pass
        return False

    def _node_has_plus_concat(self, source: bytes, node) -> bool:
        if node is None:
            return False
        for n in _walk(node):
            if n.type == "binary_expression":
                # look for '+' operator token
                for i in range(n.child_count):
                    ch = n.child(i)
                    if ch is not None and not ch.is_named and _node_text(source, ch) == "+":
                        # if any side is not a pure string literal, treat as concat risk
                        return True
        return False

    def _arg_nodes(self, args_node) -> list:
        if args_node is None:
            return []
        return [c for c in args_node.named_children]

    def extract_findings(
        self, relative_path: str, language: str, text: str
    ) -> list[dict[str, Any]]:
        """Java security findings, in the shape every consumer reads.

        One entry point, two readers: the report takes the row's title,
        severity and labels, the ledger takes its `reason_code`. The row carries
        both so an adapter that runs can never be invisible to one of them.
        """
        if not self.supports(language):
            return []
        if not _TS_AVAILABLE:
            return []
        source = text.encode("utf-8")
        self._last_source = source
        try:
            tree = self._parse_tree(source)
        except ValueError:
            return []
        root = tree.root_node
        findings: list[dict[str, Any]] = []

        for node in _walk(root):
            if node.type == "method_invocation":
                name_node = node.child_by_field_name("name")
                obj_node = node.child_by_field_name("object")
                args_node = node.child_by_field_name("arguments")
                name = _node_text(source, name_node) if name_node else ""
                obj = _node_text(source, obj_node) if obj_node else ""
                args = self._arg_nodes(args_node)
                line = node.start_point[0] + 1
                excerpt = " ".join(_node_text(source, node).split())[:180]

                # SEC-JAVA-EXEC: Runtime.getRuntime().exec(x) / Runtime.exec(x) / ProcessBuilder
                is_exec = name == "exec" and ("Runtime" in obj or "getRuntime" in obj)
                is_process_builder = name == "ProcessBuilder" or (obj == "" and name == "start" and False)
                if is_exec:
                    # constant-only string literal is not flagged
                    if args and all(self._is_string_literal(a) for a in args):
                        pass
                    else:
                        findings.append(
                            _finding(
                                relative_path=relative_path,
                                rule_id="SEC-JAVA-EXEC",
                                title="Java command execution with a non-constant argument",
                                reason_code="SEC-INJECT",
                                severity="critical",
                                cwe="CWE-78",
                                line=line,
                                excerpt=excerpt,
                                confidence=0.9,
                            )
                        )

                # ProcessBuilder construction with non-literal arg
                if node.type == "method_invocation" and name == "command" and "ProcessBuilder" in obj:
                    if args and not all(self._is_string_literal(a) for a in args):
                        findings.append(
                            _finding(
                                relative_path=relative_path,
                                rule_id="SEC-JAVA-EXEC",
                                title="Java command execution with a non-constant argument",
                                reason_code="SEC-INJECT",
                                severity="critical",
                                cwe="CWE-78",
                                line=line,
                                excerpt=excerpt,
                                confidence=0.85,
                            )
                        )

                # SEC-JAVA-SQLI: executeQuery/execute/prepareStatement with concatenation
                if name in {"executeQuery", "execute", "executeUpdate", "prepareStatement", "prepareCall"}:
                    if args:
                        a0 = args[0]
                        if self._node_has_plus_concat(source, a0):
                            findings.append(
                                _finding(
                                    relative_path=relative_path,
                                    rule_id="SEC-JAVA-SQLI",
                                    title="Java SQL built by string concatenation",
                                    reason_code="SEC-INJECT",
                                    severity="critical",
                                    cwe="CWE-89",
                                    line=line,
                                    excerpt=excerpt,
                                    confidence=0.95,
                                )
                            )

            elif node.type == "object_creation_expression":
                # new ProcessBuilder(userInput)
                type_node = node.child_by_field_name("type")
                args_node = node.child_by_field_name("arguments")
                tname = _node_text(source, type_node) if type_node else ""
                args = self._arg_nodes(args_node)
                if tname == "ProcessBuilder" and args and not all(self._is_string_literal(a) for a in args):
                    line = node.start_point[0] + 1
                    excerpt = " ".join(_node_text(source, node).split())[:180]
                    findings.append(
                        _finding(
                            relative_path=relative_path,
                            rule_id="SEC-JAVA-EXEC",
                            title="Java command execution with a non-constant argument",
                            reason_code="SEC-INJECT",
                            severity="critical",
                            cwe="CWE-78",
                            line=line,
                            excerpt=excerpt,
                            confidence=0.85,
                        )
                    )

            elif node.type == "variable_declarator":
                name_node = node.child_by_field_name("name")
                val_node = node.child_by_field_name("value")
                if name_node is None or val_node is None:
                    continue
                if not self._is_string_literal(val_node):
                    continue
                ident = _node_text(source, name_node)
                if not _looks_like_secret_name(ident):
                    continue
                raw_value = _node_text(source, val_node).strip('"')
                # skip pure indirection values
                if _looks_like_safe_indirection(raw_value):
                    continue
                line = node.start_point[0] + 1
                raw_line = " ".join(_node_text(source, node).split())[:180]
                excerpt = redact_secret(raw_line)
                findings.append(
                    _finding(
                        relative_path=relative_path,
                        rule_id="SEC-JAVA-SECRET",
                        title="Hardcoded Java secret",
                        reason_code="SEC-SECRET",
                        severity="high",
                        cwe="CWE-798",
                        line=line,
                        excerpt=excerpt,
                        confidence=0.9,
                    )
                )


        return findings


def _finding(
    *,
    relative_path: str,
    rule_id: str,
    title: str,
    reason_code: str,
    severity: str,
    cwe: str,
    line: int,
    excerpt: str,
    confidence: float,
) -> dict[str, Any]:
    """One finding in the shape both readers take.

    The report needs title, severity and the labels; the ledger needs
    reason_code. An adapter that returns one without the other is the defect
    this shape exists to prevent, so both are always present.
    """

    return {
        "category": "security",
        "title": title,
        "severity": severity,
        "impact": severity,
        "likelihood": "possible",
        "confidence": confidence,
        "consequence": title,
        "recommendation": "Remove the dynamic input, or validate it against a fixed set.",
        "file": relative_path,
        "line": line,
        "excerpt": excerpt,
        "rule_id": rule_id,
        "cwe": cwe,
        "owasp": "",
        "framework": "",
        "branch": "",
        "unlabelled": False,
        "analysis": "ast",
        "reason_code": reason_code,
    }


def _looks_like_secret_name(name: str) -> bool:
    n = (name or "").lower()
    return any(k in n for k in ("password", "passwd", "pwd", "secret", "apikey", "api_key", "token"))


def _looks_like_safe_indirection(value: str) -> bool:
    v = (value or "").strip()
    if v.startswith("${") and v.endswith("}"):
        return True
    if v.startswith("$") and len(v) > 1:
        return True
    if v.startswith("{{") and v.endswith("}}"):
        return True
    if v.startswith("secret://"):
        return True
    return False
