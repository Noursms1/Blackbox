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
    ".xml": ("XML", "configuration", False, "heuristic"),
    ".ini": ("INI Configuration", "configuration", True, "heuristic"),
    ".cfg": ("Configuration", "configuration", False, "heuristic"),
    ".json": ("JSON", "configuration", False, "heuristic"),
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

def detect_file(path: Path) -> dict[str, object]:
    extension = path.suffix.lower()
    language, category, legacy, maturity = LANGUAGES.get(
        extension,
        ("Unknown", "unknown", False, "unsupported"),
    )
    return {
        "extension": extension,
        "language": language,
        "category": category,
        "legacy": legacy,
        "binary": extension in BINARY_EXTENSIONS,
        "maturity": maturity,
    }
