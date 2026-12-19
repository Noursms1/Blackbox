"""Language rule tables. Extending a language = adding an entry, no code changes.

Each spec:
  id:          stable machine id
  name:        display name
  family:      "legacy" or "modern"
  exts:        filename extensions (lowercase, incl. dot)
  hints:       content fingerprints (case-insensitive substring) -> language id
  comment:     comment prefixes for LOC/complexity parsing
  defs:        regex with a named group `sym` for procedure/unit definitions
  calls:       regex with named group `sym` for call sites (body-scoped)
  imports:     regex with named group `sym` for include/import/use statements
  branch_kws:  keywords that count toward branching complexity
"""
import re

_RE = re.compile


def _r(pattern):
    return _RE(pattern, re.IGNORECASE | re.MULTILINE)


LANGUAGE_SPECS = {
    "cobol": dict(
        name="COBOL / Mainframe", family="legacy",
        exts=[".cbl", ".cob", ".cobol", ".cpy", ".ccbl"],
        hints=["IDENTIFICATION DIVISION", "PROCEDURE DIVISION", "PROGRAM-ID"],
        comment=["*>", "*"],
        defs=_r(r"^[ \t]*([A-Z][A-Z0-9-]{2,29})\s+SECTION|^[ \t]*PROCEDURE\s+DIVISION"),
        calls=_r(r"CALL\s+['\"]?([A-Z0-9-]{2,29})|PERFORM\s+([A-Z][A-Z0-9-]{2,29})"),
        imports=_r(r"\bCOPY\s+([A-Z][A-Z0-9-]{2,29})"),
        branch_kws=["if", "else", "evaluate", "when", "until", "varying", "go to"],
    ),
    "vb6": dict(
        name="Visual Basic 6", family="legacy",
        exts=[".frm", ".bas", ".cls", ".vbp", ".ctl", ".vb6"],
        hints=["Attribute VB_Name", "Begin VB.Form", "End Sub"],
        comment=["'",
        ],
        defs=_r(r"\b(?:Public|Private|Friend)?[ \t]*(?:Sub|Function)[ \t]+(\w+)"),
        calls=_r(r"\b(\w+)\s*\("),
        imports=_r(r"\bImplements\s+(\w+)"),
        branch_kws=["if", "elseif", "for", "do", "while", "select case", "case", "on error"],
    ),
    "asp": dict(
        name="ASP Classic", family="legacy",
        exts=[".asp", ".asa", ".shtl", ".shtml"],
        hints=["<%", "vbscript", "runat=server"],
        comment=["'", "rem", "<!--"],
        defs=_r(r"\b(?:Public|Private)?[ \t]*(?:Sub|Function)[ \t]+(\w+)"),
        calls=_r(r"\b(\w+)\s*\("),
        imports=_r(r"#include\s+(?:file|virtual)=[\"']([^\"']+)[\"']"),
        branch_kws=["if", "elseif", "for", "do while", "select case", "case"],
    ),
    "delphi": dict(
        name="Delphi / Pascal", family="legacy",
        exts=[".pas", ".dpr", ".pp", ".dpk", ".dfm"],
        hints=["unit ", "interface", "uses ", "Delphi"],
        comment=["//", "{", "(*"],
        defs=_r(r"\b(?:procedure|function)\s+(\w+)"),
        calls=_r(r"\b(\w+)\s*\("),
        imports=_r(r"\buses\s+([\w\.,\s]+?);"),
        branch_kws=["if", "for", "while", "case", "try", "except", "with"],
    ),
    "powerbuilder": dict(
        name="PowerBuilder", family="legacy",
        exts=[".srw", ".srf", ".sru", ".sra", ".pbl"],
        hints=["event ", "powerbuilder", "type __nvo"],
        comment=["//"],
        defs=_r(r"\bevent[ \t]+(\w+)|\b(?:private|public|protected)?[ \t]*function[ \t]+\w+[ \t]+(\w+)"),
        calls=_r(r"\b(\w+)\s*\("),
        imports=_r(r"\bf_open\w*\s*\(([^)]*)\)"),
        branch_kws=["if", "choose case", "for", "do while", "case"],
    ),
    "foxpro": dict(
        name="FoxPro / Visual FoxPro", family="legacy",
        exts=[".prg", ".spj", ".sct", ".scx"],
        hints=["set talk", "define class", "lparam", "zz al.fox"],
        comment=["&&", "*"],
        defs=_r(r"\b(?:PROCEDURE|FUNCTION)\s+(\w+)"),
        calls=_r(r"\bDO\s+(\w+)|\b(\w+)\s*\("),
        imports=_r(r"\bDO\s+(\w+)\.prg"),
        branch_kws=["if", "for", "do while", "scan", "case", "iif"],
    ),
    "fortran": dict(
        name="Fortran", family="legacy",
        exts=[".f", ".for", ".f90", ".f95", ".f77"],
        hints=["subroutine ", "program ", "implicit none", "end do"],
        comment=["c", "!", "C"],
        defs=_r(r"^\s*(?:subroutine|function|program)\s+(\w+)"),
        calls=_r(r"\bcall\s+(\w+)"),
        imports=_r(r"^\s*use\s+(\w+)"),
        branch_kws=["if", "do", "while", "select case", "case"],
    ),
    "c": dict(
        name="C", family="modern",
        exts=[".c", ".h"],
        hints=["#include <stdio.h>", "printf(", "void main"],
        comment=["//", "/*"],
        defs=_r(r"^\s*(?:static\s+)?(?:const\s+)?[\w\*]+[ \t]+(\w+)\s*\([^;{]*\)\s*\{?"),
        calls=_r(r"\b(\w+)\s*\("),
        imports=_r(r"#include\s+[\"']([^\"']+)[\"']"),
        branch_kws=["if", "else", "for", "while", "switch", "case"],
    ),
    "cpp": dict(
        name="C / C++", family="modern",
        exts=[".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx"],
        hints=["std::", "namespace", "template <"],
        comment=["//", "/*"],
        defs=_r(r"^\s*(?:[\w\*:<>]+[ \t]+)*(\w+)::(\w+)|\bclass\s+(\w+)"),
        calls=_r(r"\b(\w+)\s*\("),
        imports=_r(r"#include\s+[\"'<]?([\w\.]+)[\"'>]?"),
        branch_kws=["if", "else", "for", "while", "switch", "case", "catch"],
    ),
    "csharp": dict(
        name="C# / .NET", family="modern",
        exts=[".cs"],
        hints=["using System", "namespace ", "async Task"],
        comment=["//", "/*"],
        defs=_r(r"\b(?:public|private|protected|internal)[ \t]*(?:static[ \t]+)?(?:async[ \t]+)?[\w<>\[\], \t]+?(\w+)\s*\([^;{)]*\)"),
        calls=_r(r"\b(\w+)\s*\("),
        imports=_r(r"\busing\s+([\w\.]+)"),
        branch_kws=["if", "else", "for", "foreach", "while", "switch", "case", "catch"],
    ),
    "java": dict(
        name="Java", family="modern",
        exts=[".java"],
        hints=["public class", "void main", "package "],
        comment=["//", "/*"],
        defs=_r(r"\b(?:public|private|protected)?[ \t]*(?:static[ \t]+)?(?:final[ \t]+)?[\w<>, \t]+?(\w+)\s*\([^;{)]*\)"),
        calls=_r(r"\b(\w+)\s*\("),
        imports=_r(r"\bimport\s+([\w\.\*]+)"),
        branch_kws=["if", "else", "for", "while", "switch", "case", "catch"],
    ),
    "php": dict(
        name="PHP", family="modern",
        exts=[".php"],
        hints=["<?php", "<!--<?php"],
        comment=["//", "#", "/*"],
        defs=_r(r"\bfunction\s+(\w+)"),
        calls=_r(r"\b(\w+)\s*\("),
        imports=_r(r"\b(?:require|require_once|include|include_once)\s*\(?\s*[\"']([^\"')]+)"),
        branch_kws=["if", "elseif", "else", "for", "foreach", "while", "switch", "case", "catch"],
    ),
    "python": dict(
        name="Python", family="modern",
        exts=[".py"],
        hints=["def ", "import ", "self.", "__main__"],
        comment=["#"],
        defs=_r(r"^\s*(?:async\s+)?def\s+(\w+)|^\s*class\s+(\w+)"),
        calls=_r(r"\b(\w+)\s*\("),
        imports=_r(r"^\s*(?:import\s+(\w+)|from\s+([\w\.]+)\s+import)"),
        branch_kws=["if", "elif", "else", "for", "while", "except", "with", "case"],
    ),
    "js": dict(
        name="JavaScript / TypeScript", family="modern",
        exts=[".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"],
        hints=["const ", "=>", "module.exports", "import ", "export "],
        comment=["//", "/*"],
        defs=_r(r"\b(?:async\s+)?function\s+(\w+)|\bclass\s+(\w+)"),
        calls=_r(r"\b(\w+)\s*\("),
        imports=_r(r"from\s+[\"']([^\"']+)[\"']|require\s*\(\s*[\"']([^\"']+)[\"']"),
        branch_kws=["if", "else", "for", "while", "switch", "case", "catch"],
    ),
    "rust": dict(
        name="Rust", family="modern",
        exts=[".rs"],
        hints=["fn ", "let mut ", "use ", "#[", "::"],
        comment=["//", "/*"],
        defs=_r(r"\bfn\s+(\w+)"),
        calls=_r(r"\b(\w+)\s*\(|\bprintln!"),
        imports=_r(r"\buse\s+([\w:]+)"),
        branch_kws=["if", "else", "for", "while", "match"],
    ),
    "go": dict(
        name="Go", family="modern",
        exts=[".go"],
        hints=["package main", "import \"fmt\"", "func "],
        comment=["//", "/*"],
        defs=_r(r"\bfunc\s+(?:\(\w+\s+[^)]+\)\s*)?(\w+)"),
        calls=_r(r"\b(\w+)\s*\("),
        imports=_r(r"\bimport\s+\"([^\"]+)\""),
        branch_kws=["if", "else", "for", "switch", "case", "defer"],
    ),
}

# Ordered by specificity; a file matches the first language whose hints hit.
_HINT_ORDER = [
    "cobol", "vb6", "asp", "foxpro", "fortran", "powerbuilder", "delphi",
    "php", "python", "csharp", "java", "js", "cpp", "c",
]

_EXT_ORDER = [
    "cobol", "vb6", "asp", "foxpro", "powerbuilder", "delphi", "fortran",
    "csharp", "java", "php", "python", "js", "c", "cpp", "rust", "go",
]


def spec(lid):
    # canonical alias: registry/adapters use 'javascript' but legacy table is 'js'.
    if lid == "javascript":
        lid = "js"
    if lid in ("typescript", "tsx", "jsx"):
        lid = "js"
    return LANGUAGE_SPECS[lid]


def detect_by_extension(path):
    low = str(path).lower()
    for lid in _EXT_ORDER:
        if any(low.endswith(ext) for ext in spec(lid)["exts"]):
            return lid
    return None


def detect_by_content(text):
    sample = text[:200_000].lower()
    hits = {}
    for lid in _HINT_ORDER:
        score = sum(1 for h in spec(lid)["hints"] if h.lower() in sample)
        if score:
            hits[lid] = score
    if not hits:
        return None
    return max(hits.items(), key=lambda kv: kv[1])[0]


def infer_target_language(lid):
    """Recommended modern target per legacy/modern source. First choice first."""
    return {
        "cobol":        ["Java", "C#"],
        "vb6":          ["C#", "TypeScript"],
        "asp":          ["TypeScript", "PHP"],
        "delphi":       ["C#", "Python"],
        "powerbuilder": ["C#", "Python"],
        "foxpro":       ["Python", "C#"],
        "fortran":      ["Python", "C++"],
        "c":            ["C (keep)", "C++", "Rust*-future"],
        "cpp":          ["C++ (keep)", "Rust*-future"],
        "csharp":       ["C# (keep)"],
        "java":         ["Java (keep)"],
        "php":          ["PHP (keep)"],
        "python":       ["Python (keep)"],
        "js":           ["TypeScript (keep)"],
    }.get(lid, ["-"])
