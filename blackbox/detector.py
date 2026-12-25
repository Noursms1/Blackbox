from __future__ import annotations

from pathlib import Path

LANGUAGES: dict[str, tuple[str, str, bool, str]] = {
    ".dpr": ("Delphi Project", "source", True, "heuristic"),
    ".pas": ("Delphi / Object Pascal", "source", True, "heuristic"),
    ".dfm": ("Delphi Form", "ui-definition", True, "heuristic"),
    ".vbp": ("Visual Basic 6 Project", "project", True, "heuristic"),
    ".bas": ("Visual Basic 6 Module", "source", True, "heuristic"),
    ".frm": ("Visual Basic 6 Form", "ui-definition", True, "heuristic"),
    ".cls": ("Visual Basic Class", "source", True, "heuristic"),
    ".ctl": ("Visual Basic 6 Control", "source", True, "experimental"),
    ".prg": ("Visual FoxPro", "source", True, "experimental"),
    ".scx": ("Visual FoxPro Form", "binary-or-table", True, "discovery-only"),
    ".vcx": ("Visual FoxPro Class Library", "binary-or-table", True, "discovery-only"),
    ".dbf": ("DBF Database", "database", True, "discovery-only"),
    ".cob": ("COBOL", "source", True, "heuristic"),
    ".cbl": ("COBOL", "source", True, "heuristic"),
    ".f90": ("Fortran", "source", True, "discovery-only"),
    ".f95": ("Fortran", "source", True, "discovery-only"),
    ".f03": ("Fortran", "source", True, "discovery-only"),
    ".for": ("Fortran", "source", True, "discovery-only"),
    ".f": ("Fortran", "source", True, "discovery-only"),
    ".cpy": ("COBOL Copybook", "source", True, "heuristic"),
    ".jcl": ("Mainframe JCL", "source", True, "experimental"),
    ".fmb": ("Oracle Forms", "binary", True, "discovery-only"),
    ".mmb": ("Oracle Menu", "binary", True, "discovery-only"),
    ".pll": ("Oracle Forms Library", "binary", True, "discovery-only"),
    ".rdf": ("Oracle Reports", "binary", True, "discovery-only"),
    ".pks": ("Oracle PL/SQL Package Specification", "source", True, "heuristic"),
    ".pkb": ("Oracle PL/SQL Package Body", "source", True, "heuristic"),
    ".pls": ("Oracle PL/SQL", "source", True, "heuristic"),
    ".sql": ("SQL", "source", False, "heuristic"),
    ".asp": ("Classic ASP", "source", True, "heuristic"),
    ".asa": ("Classic ASP Application", "source", True, "heuristic"),
    ".php": ("PHP", "source", False, "heuristic"),
    ".cs": ("C#", "source", False, "heuristic"),
    ".csproj": (".NET C# Project", "project", False, "heuristic"),
    ".vbproj": (".NET Visual Basic Project", "project", False, "heuristic"),
    ".sln": ("Visual Studio Solution", "project", False, "heuristic"),
    ".config": (".NET/XML Configuration", "configuration", False, "heuristic"),
    ".c": ("C", "source", False, "heuristic"),
    ".h": ("C/C++ Header", "source", False, "heuristic"),
    ".cpp": ("C++", "source", False, "heuristic"),
    ".cc": ("C++", "source", False, "heuristic"),
    ".hpp": ("C++ Header", "source", False, "heuristic"),
    ".java": ("Java", "source", False, "heuristic"),
    ".js": ("JavaScript", "source", False, "heuristic"),
    ".jsx": ("JavaScript JSX", "source", False, "heuristic"),
    ".ts": ("TypeScript", "source", False, "heuristic"),
    ".tsx": ("TypeScript TSX", "source", False, "heuristic"),
    ".py": ("Python", "source", False, "heuristic"),
    ".rb": ("Ruby", "source", False, "heuristic"),
    ".rake": ("Ruby", "source", False, "heuristic"),
    ".gemspec": ("Ruby", "source", False, "heuristic"),
    ".go": ("Go", "source", False, "heuristic"),
    ".xml": ("XML", "configuration", False, "heuristic"),
    ".md": ("Markdown", "documentation", False, "heuristic"),
    ".ini": ("INI Configuration", "configuration", True, "heuristic"),
    ".cfg": ("Configuration", "configuration", False, "heuristic"),
    ".json": ("JSON", "configuration", False, "heuristic"),
    ".html": ("HTML", "ui-definition", False, "heuristic"),
    ".htm": ("HTML", "ui-definition", False, "heuristic"),
    ".css": ("CSS", "ui-definition", False, "understood, nothing to analyse"),
    ".yaml": ("YAML", "configuration", False, "heuristic"),
    ".yml": ("YAML", "configuration", False, "heuristic"),
    ".bat": ("Windows Batch", "script", True, "heuristic"),
    ".cmd": ("Windows Command Script", "script", True, "heuristic"),
    ".ps1": ("PowerShell", "script", False, "heuristic"),
    ".jar": ("Java Archive", "binary", False, "discovery-only"),
    ".dll": ("Windows Library", "binary", False, "discovery-only"),
    ".exe": ("Windows Executable", "binary", False, "discovery-only"),
    ".ocx": ("ActiveX Control", "binary", True, "discovery-only"),
}

BINARY_EXTENSIONS = {
    ".exe", ".dll", ".ocx", ".jar", ".fmb", ".mmb",
    ".pll", ".rdf", ".scx", ".vcx", ".dbf",
}

VB6_CONTROL_MARKERS = ("attribute vb_", "vbegin", "vb_class", "begin vb.usercontrol")
DB2_CONTROL_MARKERS = (
    "dsn system(", "free plan(", "free package(", "run program(", "repro infile(",
    "bind plan(", "bind package(", "reorg ", "runstats", "load data", "grant ",
    "revoke ", "create index", "alter tablespace", "comment on",
    "sysibm", "insert into",
)


def _refine_control_extension(path: Path, language: str) -> str:
    """Distinguish a VB6 UserControl from a DB2 control card.

    Both use .ctl. Mapping by extension alone labelled DB2 utility control
    cards as "Visual Basic 6 Control", which then produced a VB6 migration plan
    for a COBOL mainframe application.

    A VB6 UserControl always carries "Attribute VB_Name" in its header. Without
    that marker, a file full of DB2 utility statements is a control card; with
    neither, we say Unknown rather than guess.
    """
    try:
        head = path.read_bytes()[:8192].decode("utf-8", errors="ignore").lower()
    except OSError:
        return language
    if any(marker in head for marker in VB6_CONTROL_MARKERS):
        return "Visual Basic 6 Control"
    if any(marker in head for marker in DB2_CONTROL_MARKERS):
        return "DB2 Control Card"
    return "Unknown"


ASP_CLASSIC_MARKERS = (
    "<%@",
    "option explicit",
    "request.querystring",
    "request.form",
    "response.write",
    "server.createobject",
    "dim ",
    "const ",
)
PHP_MARKERS = ("<?php", "<?=")
C_HEADER_MARKERS = ("#include", "#define", "#ifndef", "#pragma")


def _refine_include_extension(path: Path, language: str) -> str:
    """Identify a .inc file by what is in it, not by its extension.

    `.inc` is used by several languages: ASP Classic includes, PHP includes and C
    headers all use it. Mapping it by extension alone would be a guess, so the
    file is read and the language is taken from its own markers. A file that
    matches nothing stays Unknown rather than being assigned to a family.
    """
    try:
        head = path.read_bytes()[:8192].decode("utf-8", errors="ignore").lower()
    except OSError:
        return language
    if any(marker in head for marker in PHP_MARKERS):
        return "PHP"
    if any(marker in head for marker in C_HEADER_MARKERS):
        return "C/C++ Header"
    if any(marker in head for marker in ASP_CLASSIC_MARKERS):
        return "Classic ASP"
    return "Unknown"


# A configuration example is a real file with real content, and it is the one
# place a live credential most often hides. `.env.example` and `*.json.example`
# used to fall through to Unknown, which meant no rule ever read them and the
# secret detector never saw the file most likely to hold a key.
EXAMPLE_LANGUAGES = {
    ".env": ("Environment File", "configuration", False, "heuristic"),
    ".json": ("JSON", "configuration", False, "heuristic"),
    ".yaml": ("YAML", "configuration", False, "heuristic"),
    ".yml": ("YAML", "configuration", False, "heuristic"),
    ".ini": ("INI Configuration", "configuration", False, "heuristic"),
    ".toml": ("TOML", "configuration", False, "heuristic"),
}


def _refine_example_extension(path: Path, language: str) -> tuple[str, str, bool, str]:
    """Name a `*.example` file by the format it is an example of.

    `.env.example` is an environment file and `example-program.json.example` is
    JSON; both are read as text so the rules that look for secrets can run. An
    example of nothing recognisable stays Unknown rather than being guessed at.
    """
    stem_suffix = Path(path.name[: -len(".example")]).suffix.lower()
    if stem_suffix in EXAMPLE_LANGUAGES:
        return EXAMPLE_LANGUAGES[stem_suffix]
    if path.name.lower().startswith(".env"):
        return EXAMPLE_LANGUAGES[".env"]
    return (language, "unknown", False, "unsupported")


def detect_file(path: Path) -> dict[str, object]:
    extension = path.suffix.lower()
    language, category, legacy, maturity = LANGUAGES.get(
        extension,
        ("Unknown", "unknown", False, "unsupported"),
    )
    if extension == ".example":
        language, category, legacy, maturity = _refine_example_extension(
            path, language
        )
    if extension == ".env" or path.name.lower() in (".env", ".env.local", ".env.production"):
        # A dotfile has no suffix, so `.env` itself arrives here as extension "".
        language, category, legacy, maturity = EXAMPLE_LANGUAGES[".env"]
    if extension == ".inc":
        language = _refine_include_extension(path, language)
        if language == "Classic ASP":
            category, legacy, maturity = "source", True, "heuristic"
        elif language in ("PHP", "C/C++ Header"):
            category, legacy, maturity = "source", False, "heuristic"
        else:
            category, legacy, maturity = "unknown", False, "unsupported"
    if extension == ".ctl":
        language = _refine_control_extension(path, language)
        if language == "DB2 Control Card":
            # Build tooling, not application source: it is not counted as legacy
            # source and it belongs to no modernization family.
            category, legacy, maturity = "build-configuration", False, "discovery-only"
        elif language == "Unknown":
            category, legacy, maturity = "unknown", False, "unsupported"
    return {
        "extension": extension,
        "language": language,
        "category": category,
        "legacy": legacy,
        "binary": extension in BINARY_EXTENSIONS,
        "maturity": maturity,
    }


# Maturities that mean the file is identified and not read. A file with one of
# these is outside the analysed set, so it is not a parser either: the input
# manifest decides eligibility by extension, and telling it "this extension has
# a parser" when no rule reads the file would make the inventory claim a read
# that did not happen.
NOT_READ = ("discovery-only", "unsupported")


def analysable_extensions() -> list[str]:
    """The extensions this engine has a reader for, as the input manifest asks.

    The manifest is given one list: the extensions a parser exists for. It is
    not given the language table, because eligibility is a question about the
    extension, and it is not given the adapters, because an adapter is
    registered per language and a language can have several extensions.

    The extensions the detector refines by content are named explicitly. For
    those, the extension says the file is a candidate and the reader decides
    what it is; leaving them out would make the manifest refuse a file the
    engine reads, which is the disagreement this list exists to prevent.
    """
    extensions = {
        extension
        for extension, (_, _, _, maturity) in LANGUAGES.items()
        if maturity not in NOT_READ and extension not in BINARY_EXTENSIONS
    }
    extensions |= {".env", ".example", ".inc", ".ctl"}
    return sorted(extensions)
