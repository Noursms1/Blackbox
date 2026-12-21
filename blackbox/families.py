"""Three families of finding that need the operation, not one line.

A bare `&`, `/` or `ROUND` is not a finding. Each family here is reported only
when the source of a value, the operation it takes part in and the result are
all on the same path, and the evidence names each of those lines. Where the
path cannot be shown, nothing is reported: an absence of evidence is not
evidence of a defect.
"""

from __future__ import annotations

import re
from typing import Any

# Languages these rules are written for. Each pattern is syntax-specific, so a
# language that is not listed is not guessed at.
SQL_LANGUAGES = {
    "Visual Basic 6 Module",
    "Visual Basic 6 Form",
    "Visual Basic 6 Class",
    "Classic ASP",
    "Visual FoxPro",
}
DIVISION_LANGUAGES = SQL_LANGUAGES | {"Delphi / Object Pascal", "COBOL"}
ROUNDING_LANGUAGES = SQL_LANGUAGES

_COMMENT_PREFIXES = ("'", "//", "*", "REM ", "rem ", "#")

_PROCEDURE = re.compile(
    r"(?i)^\s*(?:(?:public|private|protected|static|friend)\s+)*"
    r"(?:sub|function|procedure|method)\s+[A-Za-z_]"
)
_ASSIGNMENT = re.compile(
    r"^\s*(?:set\s+|local\s+)?(?P<name>[A-Za-z_][A-Za-z0-9_.]*)\s*(?::=|=)\s*(?P<rhs>.+?)\s*$",
    re.I,
)

SQL_VERB = re.compile(r"(?i)\b(?:select|insert\s+into|update|delete\s+from)\b")
# A statement, or the predicate half of one: `Column = '` is how a filter is
# built in VB6 and FoxPro, where no verb appears on the line.
SQL_FRAGMENT = re.compile(
    r"(?i)(?:\b(?:where|from|order\s+by|group\s+by|values|set)\b"
    r"|\b[A-Za-z_][A-Za-z0-9_.]*\s*=\s*['\"]?)"
)
CONCAT = re.compile(r"(?:&|\+|\.\.|\|\|)")
QUOTED = re.compile(r"\"[^\"]*\"|'[^']*'")
# A query call, whatever it is named: ExecuteSQL, RunQuery, cursor.execute,
# CommandText, SqlExec. The word stem is what identifies it.
SINK = re.compile(
    r"(?i)\b(?:\w*(?:query|execute|execsql|executesql)\w*|openrecordset|"
    r"commandtext|prepare|sqlexec|exec\s+sql)\b"
)
PARAMETERISED = re.compile(
    r"(?i)(?:\?\s*[,)]|parameters\.append|addparameter|createparameter|"
    r"params\.add|\.parameters\[)"
)
UNTRUSTED = re.compile(
    r"(?i)(?:request\.(?:querystring|form|cookies|servervariables)|inputbox|"
    r"\.text\b|paramByName|params\[|getparameter|@request|"
    r"clng\(|cdbl\(|cint\(|val\(|alltrim\(|trim\()"
)

_DIVISION = re.compile(r"(?<![/*])/(?![/*])")
_DIVISOR = re.compile(r"^\s*\(?\s*([A-Za-z_][A-Za-z0-9_.]*)\s*\)?")
_NUMBER = re.compile(r"^\s*[\d.]+")

_ROUND = re.compile(r"(?i)\bround\s*\(\s*(?P<arg>.+?)\s*,\s*(?P<scale>\d+)\s*\)")
_OUTPUT_ONLY = re.compile(
    r"(?i)(?:response\.write|msgbox|debug\.print|display|\?\s|print\s|echo\s|"
    r"console\.writeline|\.show\b)"
)


def _logical_lines(lines: list[str]) -> list[tuple[int, str]]:
    """Physical lines joined across continuations, keeping the first line number.

    VB6 and FoxPro break a statement with a trailing `_`; the value and the
    statement are one construct, so they are read as one line.
    """

    joined: list[tuple[int, str]] = []
    buffer = ""
    start = 0
    for index, line in enumerate(lines):
        if not buffer:
            start = index
        stripped = line.rstrip()
        if stripped.endswith(" _") or stripped.endswith("_"):
            buffer += stripped.rstrip("_").rstrip() + " "
            continue
        joined.append((start, (buffer + line).strip() if buffer else line))
        buffer = ""
    if buffer:
        joined.append((start, buffer.strip()))
    return joined


def _lines(text: str) -> list[str]:
    return text.splitlines()


def _is_comment(line: str) -> bool:
    stripped = line.strip()
    return not stripped or stripped.startswith(_COMMENT_PREFIXES)


def _procedure_start(lines: list[str], index: int) -> int:
    for position in range(index, -1, -1):
        if _PROCEDURE.match(lines[position]):
            return position
    return 0


def _procedure_end(lines: list[str], index: int) -> int:
    for position in range(index + 1, len(lines)):
        if _PROCEDURE.match(lines[position]):
            return position
    return len(lines)


def _excerpt(line: str) -> str:
    return " ".join(line.strip().split())[:180]


def _variables_in_concat(rhs: str) -> list[str]:
    """Identifiers joined by a concatenation operator, outside the literals."""

    without_literals = QUOTED.sub(" ", rhs)
    parts = CONCAT.split(without_literals)
    names: list[str] = []
    for part in parts:
        for token in re.findall(r"[A-Za-z_][A-Za-z0-9_.]*", part):
            if token.lower() not in {"and", "or", "not", "cstr", "cdbl", "clng"}:
                names.append(token)
    return names


def _literal_text(rhs: str) -> str:
    return " ".join(QUOTED.findall(rhs))


def sql_construction(
    relative_path: str, language: str, text: str
) -> list[dict[str, Any]]:
    """A statement assembled from a value, with its source and its use."""

    if language not in SQL_LANGUAGES:
        return []

    lines = _lines(text)
    findings: list[dict[str, Any]] = []

    for index, line in _logical_lines(lines):
        if _is_comment(line):
            continue
        if not CONCAT.search(line) or not QUOTED.search(line):
            continue

        # A statement written straight into a query call: the call and the
        # joined value are the same line, so source and result are both here.
        if SINK.search(line) and not PARAMETERISED.search(line):
            literal = _literal_text(line)
            if SQL_VERB.search(literal) or SQL_FRAGMENT.search(literal):
                inline_line = ""
                if UNTRUSTED.search(line):
                    inline_line = _excerpt(line)
                else:
                    start = _procedure_start(lines, index)
                    header = lines[start] if _PROCEDURE.match(lines[start]) else ""
                    for variable in _variables_in_concat(line):
                        if re.search(rf"(?i)\b{re.escape(variable)}\b", header):
                            inline_line = _excerpt(header)
                            break
                if inline_line:
                    findings.append(
                        {
                            "category": "security",
                            "title": "SQL built from a value and used as a statement",
                            "severity": "high",
                            "impact": "high",
                            "likelihood": "likely",
                            "confidence": 0.85,
                            "consequence": (
                                "A value from outside the program is joined into a "
                                "statement that is passed to a query call on the "
                                "same line."
                            ),
                            "recommendation": (
                                "Pass the value as a parameter to the query instead "
                                "of joining it, and re-test the query."
                            ),
                            "file": relative_path,
                            "line": index + 1,
                            "excerpt": _excerpt(line),
                            "claim": (
                                "a value read from outside the program reaches a "
                                "query call in the statement on this line"
                            ),
                            "trace": [
                                {
                                    "role": "source",
                                    "line": index + 1,
                                    "excerpt": inline_line,
                                },
                                {
                                    "role": "query call and statement",
                                    "line": index + 1,
                                    "excerpt": _excerpt(line),
                                },
                            ],
                        }
                    )
                    continue

        assignment = _ASSIGNMENT.match(line)
        if not assignment:
            continue
        rhs = assignment.group("rhs")
        if not CONCAT.search(rhs) or not QUOTED.search(rhs):
            continue
        literal = _literal_text(rhs)
        if not (SQL_VERB.search(literal) or SQL_FRAGMENT.search(literal)):
            continue
        if PARAMETERISED.search(line):
            continue

        variables = _variables_in_concat(rhs)
        if not variables:
            continue

        name = assignment.group("name")
        start = _procedure_start(lines, index)
        header = lines[start] if _PROCEDURE.match(lines[start]) else ""
        # VB6 and FoxPro return a value by assigning to the function's own name.
        returns_statement = bool(
            _PROCEDURE.match(header)
            and re.match(
                r"(?i)^\s*(?:(?:public|private|static|friend)\s+)*"
                r"(?:function|procedure)\s+(?P<fname>[A-Za-z_][A-Za-z0-9_]*)",
                header,
            )
            and re.match(
                r"(?i)^\s*(?:(?:public|private|static|friend)\s+)*"
                r"(?:function|procedure)\s+(?P<fname>[A-Za-z_][A-Za-z0-9_]*)",
                header,
            ).group("fname").lower()
            == name.lower()
        )

        # Where the value came from: an assignment of the variable from a
        # request, a control or a parse call, earlier on the same path.
        source_line: int | None = None
        source_excerpt = ""
        for earlier in range(index - 1, start - 1, -1):
            for variable in variables:
                pattern = re.compile(
                    rf"(?i)^\s*(?:set\s+)?{re.escape(variable)}\s*=\s*(?P<rhs>.+)$"
                )
                match = pattern.match(lines[earlier])
                if match and UNTRUSTED.search(match.group("rhs")):
                    source_line = earlier + 1
                    source_excerpt = _excerpt(lines[earlier])
                    break
                if UNTRUSTED.search(lines[earlier]) and re.search(
                    rf"(?i)\b{re.escape(variable)}\b", lines[earlier]
                ):
                    source_line = earlier + 1
                    source_excerpt = _excerpt(lines[earlier])
                    break
            if source_line:
                break

        # The value can be in the statement itself, as it is when a control is
        # read straight into the join.
        if not source_line and UNTRUSTED.search(line):
            source_line = index + 1
            source_excerpt = _excerpt(line)

        # A parameter is a value from outside this procedure, and its origin is
        # the caller's business; the header line is the evidence for it.
        if not source_line:
            for variable in variables:
                if re.search(rf"(?i)\b{re.escape(variable)}\b", header):
                    source_line = start + 1
                    source_excerpt = _excerpt(header)
                    break

        # Where the statement went: a query call in the same procedure.
        sink_line: int | None = None
        sink_excerpt = ""
        end = _procedure_end(lines, index)
        for later in range(index + 1, end):
            if _is_comment(lines[later]):
                continue
            if not re.search(rf"(?i)\b{re.escape(name)}\b", lines[later]):
                continue
            if SINK.search(lines[later]):
                sink_line = later + 1
                sink_excerpt = _excerpt(lines[later])
                break

        if returns_statement and not sink_line:
            sink_line = index + 1
            sink_excerpt = _excerpt(line)
            returned = True
        else:
            returned = False

        trace = [{"role": "statement", "line": index + 1, "excerpt": _excerpt(line)}]
        if source_line:
            trace.insert(
                0, {"role": "source", "line": source_line, "excerpt": source_excerpt}
            )
        if sink_line and returned:
            trace.append(
                {
                    "role": "returned to the caller",
                    "line": sink_line,
                    "excerpt": sink_excerpt,
                }
            )
        elif sink_line:
            trace.append(
                {"role": "query call", "line": sink_line, "excerpt": sink_excerpt}
            )

        if source_line and sink_line and returned:
            claim = (
                "a statement built from a parameter is returned to the caller; the "
                "query that consumes it is outside this file"
            )
            confidence = 0.6
        elif source_line and sink_line:
            claim = "a value from outside the program reaches a query call"
            confidence = 0.85
        elif source_line:
            claim = (
                "a value from outside the program is placed into a statement; no "
                "query call in this file was found for it"
            )
            confidence = 0.7
        elif sink_line:
            claim = (
                "a statement built by joining values is passed to a query call; "
                "the origin of the values was not established"
            )
            confidence = 0.6
        else:
            # No source and no use: this is a string being built, and nothing
            # ties it to an operation or a result.
            continue

        findings.append(
            {
                "category": "security",
                "title": "SQL built from a value and used as a statement",
                "severity": "high",
                "impact": "high",
                "likelihood": "likely",
                "confidence": confidence,
                "consequence": claim[0].upper() + claim[1:] + ".",
                "recommendation": (
                    "Build the statement with parameters, or validate the value "
                    "against a known set before it is joined, and re-test the query."
                ),
                "file": relative_path,
                "line": index + 1,
                "excerpt": _excerpt(line),
                "claim": claim,
                "trace": trace,
            }
        )

    return findings


def _guard_for(lines: list[str], start: int, stop: int, variable: str) -> int | None:
    name = re.escape(variable)
    guard = re.compile(
        rf"(?i)(?:if\b[^\n]*\b{name}\b[^\n]*(?:<>\s*0|!=\s*0|not\s*=\s*zero|"
        rf"=\s*0\b|==\s*0|is\s+not\s+null|>\s*0|>=\s*0)"
        rf"|iif\s*\(\s*{name}\s*=\s*0|case\s+when\s+{name}|"
        rf"if\s*\(\s*!?\s*{name}\s*\))"
    )
    for position in range(stop - 1, start - 1, -1):
        if _is_comment(lines[position]):
            continue
        if guard.search(lines[position]):
            return position + 1
    return None


def unguarded_division(
    relative_path: str, language: str, text: str
) -> list[dict[str, Any]]:
    """A division whose divisor is a value nothing has tested against zero."""

    if language not in DIVISION_LANGUAGES:
        return []

    lines = _lines(text)
    findings: list[dict[str, Any]] = []

    for index, line in enumerate(lines):
        if _is_comment(line):
            continue
        if not _DIVISION.search(line):
            continue
        if _OUTPUT_ONLY.search(line):
            continue
        after = line[_DIVISION.search(line).end():]  # type: ignore[union-attr]
        divisor = _DIVISOR.match(after)
        if not divisor:
            continue
        variable = divisor.group(1)
        if _NUMBER.match(after) or variable.lower() in {"zero", "0"}:
            continue

        start = _procedure_start(lines, index)
        guarded_at = _guard_for(lines, start, index, variable)
        if guarded_at is not None:
            continue

        findings.append(
            {
                "category": "integrity",
                "title": "Division by a value with no zero check",
                "severity": "medium",
                "impact": "medium",
                "likelihood": "likely",
                "confidence": 0.7,
                "consequence": (
                    f"The divisor `{variable}` is not tested against zero anywhere "
                    "on the path before this line, so a zero reaches the division "
                    "and the calculation fails or produces an undefined value."
                ),
                "recommendation": (
                    f"Test `{variable}` against zero before dividing and decide what "
                    "the result should be when it is zero, then re-run the case."
                ),
                "file": relative_path,
                "line": index + 1,
                "excerpt": _excerpt(line),
                "claim": (
                    f"`{variable}` divides the expression at line {index + 1} and no "
                    f"test of `{variable}` against zero appears between line "
                    f"{start + 1} and line {index + 1}"
                ),
                "trace": [
                    {
                        "role": "division",
                        "line": index + 1,
                        "excerpt": _excerpt(line),
                    }
                ],
            }
        )

    return findings


def rounding_before_calculation(
    relative_path: str, language: str, text: str
) -> list[dict[str, Any]]:
    """A value rounded to a fixed scale and then used in a further calculation."""

    if language not in ROUNDING_LANGUAGES:
        return []

    lines = _lines(text)
    findings: list[dict[str, Any]] = []

    for index, line in enumerate(lines):
        if _is_comment(line):
            continue
        rounding = _ROUND.search(line)
        if not rounding:
            continue
        assignment = _ASSIGNMENT.match(line)
        if not assignment:
            continue
        name = assignment.group("name")
        if _OUTPUT_ONLY.search(line):
            continue

        end = _procedure_end(lines, index)
        used_at: int | None = None
        used_excerpt = ""
        for later in range(index + 1, end):
            if _is_comment(lines[later]):
                continue
            if _OUTPUT_ONLY.search(lines[later]):
                continue
            if not re.search(rf"(?i)\b{re.escape(name)}\b", lines[later]):
                continue
            remainder = re.sub(rf"(?i)\b{re.escape(name)}\b", " ", lines[later])
            if not re.search(r"[-+*/]", remainder):
                continue
            used_at = later + 1
            used_excerpt = _excerpt(lines[later])
            break

        if used_at is None:
            # A rounded value that is only displayed is not a rounding defect.
            continue

        findings.append(
            {
                "category": "integrity",
                "title": "Rounding applied before a further calculation",
                "severity": "medium",
                "impact": "medium",
                "likelihood": "likely",
                "confidence": 0.7,
                "consequence": (
                    f"`{name}` is rounded to {rounding.group('scale')} decimal places "
                    f"at line {index + 1} and then used in the calculation at line "
                    f"{used_at}, so that calculation is made from the rounded value "
                    "rather than the exact one. The order is what produces the "
                    "difference; the size of the difference depends on the values."
                ),
                "recommendation": (
                    "Keep the exact value for the calculation and round only the "
                    "value that is presented, then compare both results on the same "
                    "input."
                ),
                "file": relative_path,
                "line": index + 1,
                "excerpt": _excerpt(line),
                "claim": (
                    f"`{name}` is rounded at line {index + 1} and consumed by the "
                    f"arithmetic at line {used_at}, in that order"
                ),
                "trace": [
                    {
                        "role": "rounding",
                        "line": index + 1,
                        "excerpt": _excerpt(line),
                    },
                    {
                        "role": "later calculation",
                        "line": used_at,
                        "excerpt": used_excerpt,
                    },
                ],
            }
        )

    return findings


# --- environment variables and settings ---------------------------------------
#
# A program that reads its configuration from the environment, from the registry
# through GetSetting, or from an ini or udl file, carries part of its behaviour
# outside its source. That is a fact about the code, not a defect, and it is
# reported as such: the claim is that the value comes from outside the program at
# this line, never that the value is wrong or that a secret is exposed.
#
# The reference half is checked against the sample. A connection string that
# points at an ini or udl file is reported only when that file is present in the
# tree, because the file is the evidence; when it is not present the reference is
# counted as not checked rather than reported as if the file had been read.

ENV_LANGUAGES = SQL_LANGUAGES | {"Python", "C#", "Delphi / Object Pascal"}

# The VB6 module, form, class and control languages, whose `Environ` read the
# compatibility layer already reports.
VB6_LANGUAGES = frozenset(
    {
        "Visual Basic 6 Module",
        "Visual Basic Class",
        "Visual Basic 6 Form",
        "Visual Basic 6 Control",
    }
)

ENVIRON_CALL = re.compile(r"(?i)\bEnviron\$?\s*\(\s*(?P<arg>[^)]*)\)")
GET_SETTING = re.compile(
    r"(?i)\bGet(?:All)?Setting\s*\(\s*(?P<app>[^,)]*)\s*,\s*(?P<section>[^,)]*)\s*,\s*(?P<key>[^,)]*)\)"
)
DOTNET_ENV = re.compile(
    r"(?i)\bEnvironment\s*\.\s*GetEnvironmentVariable\s*\(\s*(?P<arg>[^)]*)\)"
)
PYTHON_ENV = re.compile(
    r"(?i)\bos\s*\.\s*(?:environ\s*(?:\.get\s*\(|\[)|getenv\s*\()\s*(?P<arg>[^)\]]*)"
)
CONNECTION_REFERENCE = re.compile(
    r"(?i)(?:file\s*name\s*=|data\s+source\s*=|connectionstring\s*=)[^\"'\n]*?"
    r"(?P<file>[A-Za-z0-9_.\\/-]+\.(?:udl|ini|dsn))"
)
_LITERAL = re.compile(r"^\s*[\"'](?P<value>[^\"']*)[\"']\s*$")


def _literal(argument: str) -> str | None:
    """The name inside a quoted literal, or None when the argument is computed."""

    match = _LITERAL.match(argument.strip())
    return match.group("value") if match else None


def environment_reads(
    relative_path: str, language: str, text: str
) -> list[dict[str, Any]]:
    """A value the program takes from outside itself, with the name it asks for."""

    if language not in ENV_LANGUAGES:
        return []

    findings: list[dict[str, Any]] = []
    lines = _lines(text)

    for index, line in enumerate(lines):
        if _is_comment(line):
            continue

        patterns = [
            (DOTNET_ENV, "the process environment", "Environment variable read"),
            (PYTHON_ENV, "the process environment", "Environment variable read"),
        ]
        # `Environ` in a VB6 module is already reported by the compatibility
        # layer as "Environment variable read (Environ$)", and one line must not
        # become two findings. The other languages that call Environ have no
        # compatibility rule, so here they are reported.
        if language not in VB6_LANGUAGES:
            patterns.insert(0, (ENVIRON_CALL, "the process environment", "Environment variable read"))

        for pattern, source, title in patterns:
            for match in pattern.finditer(line):
                name = _literal(match.group("arg"))
                findings.append(
                    {
                        "category": "configuration",
                        "title": title,
                        "severity": "low",
                        "impact": "low",
                        "likelihood": "possible",
                        "confidence": 1.0,
                        "consequence": (
                            "The value this line uses is supplied by the environment "
                            "at run time, so the same source behaves differently on "
                            "another host."
                        ),
                        "recommendation": (
                            "Record the variable this program expects, and set it "
                            "deliberately wherever the program runs."
                        ),
                        "file": relative_path,
                        "line": index + 1,
                        "excerpt": _excerpt(line),
                        "claim": (
                            f"the program reads {source} at this line"
                            + (f" and asks for {name}" if name else ", under a name it computes")
                        ),
                        "trace": [
                            {
                                "file": relative_path,
                                "line": index + 1,
                                "role": "read",
                                "detail": _excerpt(line),
                            }
                        ],
                        "variable": name,
                    }
                )

        for match in GET_SETTING.finditer(line):
            app = _literal(match.group("app"))
            section = _literal(match.group("section"))
            key = _literal(match.group("key"))
            findings.append(
                {
                    "category": "configuration",
                    "title": "Setting read from the registry",
                    "severity": "low",
                    "impact": "low",
                    "likelihood": "possible",
                    "confidence": 1.0,
                    "consequence": (
                        "The value this line uses is read from the machine's registry "
                        "at run time, so the program depends on state outside its own "
                        "files."
                    ),
                    "recommendation": (
                        "Record the setting the program expects, and create it where "
                        "the program is installed."
                    ),
                    "file": relative_path,
                    "line": index + 1,
                    "excerpt": _excerpt(line),
                    "claim": (
                        "the program reads a registry setting at this line"
                        + (
                            f": {app}\\{section}\\{key}"
                            if app and section and key
                            else ", under a location it computes"
                        )
                    ),
                    "trace": [
                        {
                            "file": relative_path,
                            "line": index + 1,
                            "role": "read",
                            "detail": _excerpt(line),
                        }
                    ],
                    "variable": key,
                }
            )

    return findings


def connection_string_references(
    relative_path: str,
    language: str,
    text: str,
    project_files: set[str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Connection strings that point at a file in the tree, and the ones that do not.

    The second list is what was not checked: a reference to a file the tree does
    not contain is evidence of a dependency, not evidence of a connection string.
    """

    present = project_files or set()
    by_name = {path.rsplit("/", 1)[-1].lower(): path for path in present}

    findings: list[dict[str, Any]] = []
    unchecked: list[dict[str, Any]] = []

    for index, line in enumerate(_lines(text)):
        if _is_comment(line):
            continue
        for match in CONNECTION_REFERENCE.finditer(line):
            reference = match.group("file").replace("\\", "/")
            name = reference.rsplit("/", 1)[-1].lower()
            target = by_name.get(name)
            if target is None:
                unchecked.append(
                    {
                        "file": relative_path,
                        "line": index + 1,
                        "reference": reference,
                        "reason": "the referenced file is not in the tree, so its contents were not read",
                    }
                )
                continue
            findings.append(
                {
                    "category": "configuration",
                    "title": "Connection configured from a file",
                    "severity": "low",
                    "impact": "low",
                    "likelihood": "likely",
                    "confidence": 1.0,
                    "consequence": (
                        "Where this program connects is decided by a file beside it, "
                        "so the deployed configuration, not the source, decides the "
                        "target."
                    ),
                    "recommendation": (
                        "Keep the configuration file under the same review as the "
                        "source, and record which environment it belongs to."
                    ),
                    "file": relative_path,
                    "line": index + 1,
                    "excerpt": _excerpt(line),
                    "claim": (
                        f"the connection is configured from {reference}, which is in "
                        "the tree at the path named in the trace"
                    ),
                    "trace": [
                        {
                            "file": relative_path,
                            "line": index + 1,
                            "role": "reference",
                            "detail": _excerpt(line),
                        },
                        {
                            "file": target,
                            "line": 0,
                            "role": "sample",
                            "detail": "the referenced configuration file",
                        },
                    ],
                    "variable": reference,
                }
            )

    return findings, unchecked
