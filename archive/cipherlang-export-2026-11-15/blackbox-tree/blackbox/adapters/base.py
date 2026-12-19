"""Adapter layer: per-language parsers producing uniform Symbol/Import facts.

Every fact carries its source (ast|heuristic) and a confidence 0..1.
AST adapters require an installed tree-sitter grammar; otherwise the engine
falls back to the regex tables in languages.py, and the report says so.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

SRC_AST = "ast"
SRC_HEUR = "heuristic"


@dataclass
class Symbol:
    name: str
    kind: str                       # function|class|procedure|module|method
    line: int
    end_line: int
    lang: str
    source: str = SRC_HEUR
    confidence: float = 0.6
    complexity: Optional[int] = None
    calls: List[str] = field(default_factory=list)


@dataclass
class FileFacts:
    path: str
    lang: str
    symbols: List[Symbol] = field(default_factory=list)
    imports: List[Dict] = field(default_factory=list)   # {target, source, confidence}
    external_calls: List[str] = field(default_factory=list)
    globals_: List[str] = field(default_factory=list)
    unparsed: bool = False
    notes: List[str] = field(default_factory=list)
    # C6 / IR provenance (string values of blackbox.ir enums; no import cycle)
    parser_status: str = "OK"          # OK | FALLBACK | STRICT_BLOCKED | PARSE_ERROR | UNPARSED
    parser_errors: List[Dict] = field(default_factory=list)  # {grammar, version, cause, kind}
    adapter_id: str = ""               # e.g. ts-python@0.25.0/TSTree@0.26.0 or regex-cobol@v3
    strict: bool = False

    @property
    def source(self) -> str:
        if self.unparsed or not self.symbols:
            return SRC_HEUR
        return SRC_AST if self.symbols[0].source == SRC_AST else SRC_HEUR

    @property
    def confidence(self) -> float:
        if self.unparsed or not self.symbols:
            return 0.55
        return self.symbols[0].confidence


# ---------------------------------------------------------------- AST machinery
AST_LANGS: Dict[str, Dict] = {}
_TS_ERROR = None  # set below when import fails; referenced by abi_status()

try:
    import tree_sitter
    from tree_sitter import Language, Parser

    def _lang(modname, func=None):
        mod = __import__(f"tree_sitter_{modname}")
        fn = getattr(mod, func or "language")
        return Language(fn())

    # per-language node-type maps: symbols / imports / calls / branches
    AST_LANGS.update({
        "python": dict(lang=_lang("python"),
            kinds=dict(
                cls="class_definition", fn=["function_definition"],
                imp_type=["import_statement", "import_from_statement"],
                call="call", branch=["if_statement", "elif_clause", "for_statement",
                                     "while_statement", "except_clause", "with_statement",
                                     "case_clause", "match_case"]),
            name_fields=["identifier"],
            import_text=lambda node: node.text.decode()[:140]),
        "javascript": dict(lang=_lang("javascript"),
            kinds=dict(
                cls="class_declaration", fn=["function_declaration", "method_definition",
                                             "generator_function_declaration",
                                             "variable_declarator"],
                imp_type=["import_statement", "call_expression"],  # require() via call
                call="call_expression",
                branch=["if_statement", "for_statement", "while_statement",
                        "switch_case", "catch_clause"]),
            name_fields=["identifier", "shorthand_property_identifier"],
            import_text=lambda node: node.text.decode()[:140]),
        "typescript": dict(lang=_lang("typescript", "language_typescript"),
            kinds=dict(
                cls=["class_declaration", "abstract_class_declaration", "interface_declaration"],
                fn=["function_declaration", "method_definition",
                    "generator_function_declaration", "abstract_function_signature",
                    "variable_declarator"],
                imp_type=["import_statement", "call_expression"],
                call="call_expression",
                branch=["if_statement", "for_statement", "while_statement",
                        "switch_case", "catch_clause"]),
            name_fields=["identifier", "shorthand_property_identifier"],
            import_text=lambda node: node.text.decode()[:140]),
        # TSX: JSX grammar (language_tsx) — separate from typescript per plan.
        "tsx": dict(lang=_lang("typescript", "language_tsx"),
            kinds=dict(
                cls=["class_declaration", "abstract_class_declaration", "interface_declaration"],
                fn=["function_declaration", "method_definition",
                    "generator_function_declaration", "abstract_function_signature",
                    "variable_declarator"],
                imp_type=["import_statement", "call_expression"],
                call="call_expression",
                branch=["if_statement", "for_statement", "while_statement",
                        "switch_case", "catch_clause"]),
            name_fields=["identifier", "shorthand_property_identifier"],
            import_text=lambda node: node.text.decode()[:140]),
        "php": dict(lang=_lang("php", "language_php"),
            kinds=dict(
                cls="class_declaration", fn=["function_definition", "method_declaration"],
                imp_type=["namespace_use_clause", "include_expression",
                          "require_expression"],
                call="function_call_expression",
                branch=["if_statement", "for_statement", "while_statement",
                        "switch_case", "catch_clause"]),
            name_fields=["name"],
            import_text=lambda node: node.text.decode()[:140]),
        "java": dict(lang=_lang("java"),
            kinds=dict(
                cls="class_declaration", fn=["method_declaration"],
                imp_type=["import_declaration"],
                call="method_invocation",
                branch=["if_statement", "for_statement", "while_statement",
                        "switch_rule", "catch_clause"]),
            name_fields=["identifier"],
            import_text=lambda node: node.text.decode()[:140]),
        "c": dict(lang=_lang("c"),
            kinds=dict(
                cls=None, fn=["function_definition"],
                imp_type=["preproc_include"],
                call="call_expression",
                branch=["if_statement", "for_statement", "while_statement",
                        "switch_statement", "case_statement"]),
            name_fields=["identifier"],
            import_text=lambda node: node.text.decode()[:140]),
        "cpp": dict(lang=_lang("cpp"),
            kinds=dict(
                cls="class_specifier", fn=["function_definition"],
                imp_type=["preproc_include"],
                call="call_expression",
                branch=["if_statement", "for_statement", "while_statement",
                        "switch_statement", "case_statement", "catch_clause"]),
            name_fields=["identifier"],
            import_text=lambda node: node.text.decode()[:140]),
        "csharp": dict(lang=_lang("c_sharp"),
            kinds=dict(
                cls="class_declaration", fn=["method_declaration"],
                imp_type=["using_directive"],
                call="invocation_expression",
                branch=["if_statement", "for_statement", "while_statement",
                        "switch_section", "catch_clause"]),
            name_fields=["identifier"],
            import_text=lambda node: node.text.decode()[:140]),
    })
    TS = True
except Exception as _e:                      # pragma: no cover
    TS = False
    _TS_ERROR = str(_e)


def _field_text(node, names):
    for n in names:
        c = node.child_by_field_name(n)
        if c is not None:
            return c.text.decode(errors="ignore")
    return None


def _desc_by_type(node, types):
    for child in node.children:
        if child.type in types:
            return child
    return None


def _walk(node, out):
    out.append(node)
    for ch in node.children:
        _walk(ch, out)
    return out


def _first_ident(node):
    """Best-effort: first identifier descendant usable as the symbol name."""
    if node.type in ("identifier", "name", "field_identifier", "type_identifier"):
        t = node.text.decode(errors="ignore")
        if t and not t.startswith("`"):
            return t
    for ch in node.children:
        got = _first_ident(ch)
        if got:
            return got
    return None


def _first_child_of(node, types):
    for ch in node.children:
        if ch.type in types:
            return ch
    return None


def _blank_python_comments(code: str) -> str:
    """Phase-4.1 mitigation: blank Python COMMENT tokens (spaces, keep newlines).

    Root cause (measured): tree_sitter_python parses comment-heavy files in
    O(N^2) (1000 comments 0.097s -> 4000 comments 1.595s, 4x per doubling), while
    Java/C grammars are linear. Blanking comment text with tokenize (linear,
    string-aware, offset-preserving) before tree-sitter restores linearity and
    does not change symbol locations. If tokenize fails, return original text
    (caller still has timeout isolation as backstop).
    """
    try:
        import io as _io
        import tokenize as _tok
        src_lines = code.splitlines(keepends=True)
        if not src_lines:
            return code
        offs = []
        acc = 0
        for ln in src_lines:
            offs.append(acc)
            acc += len(ln)
        out = list(code)
        for tok in _tok.generate_tokens(_io.StringIO(code).readline):
            if tok.type == _tok.COMMENT:
                if tok.start[0] - 1 >= len(offs):
                    continue
                off = offs[tok.start[0] - 1] + tok.start[1]
                span = tok.end[1] - tok.start[1]
                for i in range(span):
                    j = off + i
                    if j < len(out) and out[j] != "\n":
                        out[j] = " "
        return "".join(out)
    except Exception:
        return code


def parse_with_ts(lid: str, text: str) -> dict:
    """Generic tree-sitter pass. Returns dict of raw extracts (AST source)."""
    cfg = AST_LANGS[lid]
    lang = cfg["lang"]
    kinds = cfg["kinds"]
    parser = Parser(lang) if not hasattr(Parser, "set_language") else Parser()
    try:
        if hasattr(parser, "set_language"):
            parser.set_language(lang)
    except Exception:
        pass
    parse_text = _blank_python_comments(text) if lid == "python" else text
    tree = parser.parse(parse_text.encode("utf-8", errors="ignore"))
    nodes = _walk(tree.root_node, [])
    symbols, imports, calls = [], [], []
    fn_types = set(kinds["fn"] or [])
    cls_raw = kinds["cls"]
    cls_set = set(cls_raw) if isinstance(cls_raw, (list, tuple, set)) else ({cls_raw} if cls_raw else set())
    imp_types = set(kinds["imp_type"])
    call_type = kinds["call"]
    branch_types = set(kinds["branch"])
    # Pre-index branch/call offsets once (was O(symbols x nodes)); use bisect.
    import bisect
    branch_offs = sorted(c.start_point[0] for c in nodes if c.type in branch_types)
    call_nodes = [c for c in nodes if c.type == call_type]
    call_offs = sorted(c.start_point[0] for c in call_nodes)
    call_by_offset = {c.start_point[0]: c for c in call_nodes}

    for n in nodes:
        if n.type in (fn_types | cls_set):
            kind = "class" if n.type in cls_set else "method" if "method" in n.type else "function"
            if n.type == "variable_declarator":
                # only arrow/inline functions count as callable symbols
                if not _first_child_of(n, ("arrow_function", "function", "function_expression")):
                    continue
            name = None
            for nf in ("name",) + tuple(cfg["name_fields"]) + ("field_identifier", "type_identifier"):
                c = n.child_by_field_name(nf)
                if c is not None:
                    name = c.text.decode(errors="ignore")
                    break
            if not name:
                # C-family: function name lives under declarator -> function_declarator
                for df in ("declarator",):
                    d = n.child_by_field_name(df)
                    if d is not None:
                        name = _first_ident(d) or None
                        break
            if not name:
                name = _first_ident(n)
            if not name:
                continue
            line = n.start_point[0] + 1
            end = n.end_point[0] + 1
            sp, ep = n.start_point[0], n.end_point[0]
            import bisect as _bisect
            cplx = (_bisect.bisect_right(branch_offs, ep)
                    - _bisect.bisect_left(branch_offs, sp)) + 1
            calls_in = []
            lo = _bisect.bisect_left(call_offs, sp)
            hi = _bisect.bisect_right(call_offs, ep)
            for off in call_offs[lo:hi]:
                c = call_by_offset[off]
                if c is n:
                    continue
                callee = c.child_by_field_name("function") or c.child_by_field_name("name") or _first_ident(c)
                if callee is not None:
                    ct = callee.text.decode(errors="ignore").split("(")[0]
                    if ct and len(ct) <= 60:
                        calls_in.append(ct)
            s = Symbol(name=name, kind=kind, line=line, end_line=end, lang=lid,
                       source=SRC_AST, confidence=0.95, complexity=max(1, cplx),
                       calls=sorted(set(calls_in)))
            symbols.append(s)
        elif n.type in imp_types:
            txt = cfg["import_text"](n).replace("\n", " ")
            if n.type == "call_expression" and not txt.startswith("require"):
                continue  # not an import: require() only
            imports.append({"target": txt, "source": SRC_AST, "confidence": 0.95})

    globals_ = []
    for n in nodes:
        if lid == "python" and n.type == "assignment" and n.start_point[0] == 0:
            globals_.append(_first_ident(n) or "")

    # Syntax-error surfacing (plan item 4): count ERROR/MISSING nodes.
    syntax_errors = [n for n in nodes if n.type in ("ERROR", "MISSING")]
    return {"symbols": symbols, "imports": imports, "globals": [g for g in globals_ if g],
            "errors": len(syntax_errors),
            "syntax_errors": syntax_errors}


def ts_available(lid: str) -> bool:
    # CLI language id "js" covers JS+TS; map to the JS grammar unless the
    # caller pre-resolved to typescript. (registry.collect_facts resolves
    # .ts/.tsx -> typescript before calling parse_with_ts.)
    if lid == "js":
        lid = "javascript"
    return TS and lid in AST_LANGS


def abi_status() -> dict:
    """C6: explicit ABI health snapshot. Never throws."""
    out = {"ok": TS, "runtime_version": None, "language_version": None,
           "min_compatible": None, "grammars": {}, "error": _TS_ERROR if not TS else None,
           "detail": ""}
    try:
        if not TS:
            out["detail"] = "tree-sitter import failed at load time"
            return out
        import tree_sitter  # noqa
        out["runtime_version"] = getattr(tree_sitter, "__version__", "unknown")
        out["language_version"] = getattr(tree_sitter, "LANGUAGE_VERSION", None)
        out["min_compatible"] = getattr(tree_sitter, "MIN_COMPATIBLE_LANGUAGE_VERSION", None)
        lv, mv = out["language_version"], out["min_compatible"]
        if isinstance(lv, int) and isinstance(mv, int) and lv < mv:
            out["ok"] = False
            out["detail"] = f"runtime LANGUAGE_VERSION {lv} below MIN_COMPATIBLE {mv}"
        else:
            out["detail"] = "runtime ABI within compatible range [MIN..LANG]"
        try:
            import importlib.metadata as _md
            for mod, pkg in [("python", "tree-sitter-python"),
                             ("javascript", "tree-sitter-javascript"),
                             ("typescript", "tree-sitter-typescript"),
                             ("php", "tree-sitter-php"), ("java", "tree-sitter-java"),
                             ("c", "tree-sitter-c"), ("cpp", "tree-sitter-cpp"),
                             ("csharp", "tree-sitter-c-sharp")]:
                try:
                    out["grammars"][mod] = _md.version(pkg)
                except Exception as e:
                    out["grammars"][mod] = f"<unavailable: {e}>"
        except Exception:
            pass
        return out
    except Exception as e:  # pragma: no cover
        out["ok"] = False
        out["detail"] = str(e)
        return out


def grammar_id(lid: str) -> str:
    """Stable adapter id for reports, e.g. ts-python@0.25.0/TSTree@0.26.0. Cached (Phase 4)."""
    cache = getattr(grammar_id, "_cache", None)
    if cache is None:
        cache = {}
        grammar_id._cache = cache  # type: ignore[attr-defined]
    if lid in cache:
        return cache[lid]
    try:
        import importlib.metadata as _md
        import tree_sitter
        pkg = {"python": "tree-sitter-python", "javascript": "tree-sitter-javascript",
               "typescript": "tree-sitter-typescript", "tsx": "tree-sitter-typescript",
               "php": "tree-sitter-php",
               "java": "tree-sitter-java", "c": "tree-sitter-c",
               "cpp": "tree-sitter-cpp", "csharp": "tree-sitter-c-sharp"}.get(lid)
        if lid in AST_LANGS and pkg:
            try:
                gv = _md.version(pkg)
            except Exception:
                gv = "unknown-grammar-version"
            rt = getattr(tree_sitter, "__version__", "unknown")
            cache[lid] = f"ts-{lid}@{gv}/TSTree@{rt}"
        else:
            cache[lid] = f"regex-{lid}@v3"
    except Exception:
        cache[lid] = f"regex-{lid}@v3"
    return cache[lid]
