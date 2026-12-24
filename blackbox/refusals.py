"""Which refusals a run records, who emits each one, and whether it names them.

A refusal a run records is read by someone deciding whether the program forbade
the request or the application's own guard did. Those are different facts: one
is the program's policy, the other is this tool's own check. A sentence that
does not name which one it is leaves the reader to guess, and a sentence emitted
from a place both checks share covers both.

This module reads the refusal sentences out of the tree and reports, per
sentence, the module and function that emits it, whether the sentence names a
party, and whether the same sentence is emitted from more than one module. It
attributes the party from the emitting module when the caller names the modules,
and says "not stated" when it cannot.
"""

from __future__ import annotations

import ast
import re
from typing import Any, Mapping

SCHEMA_ID = "blackbox.refusal_attribution.v1"

METHOD = (
    "A refusal sentence is a string literal that reaches a raise, a mapping value "
    "under a reason/message/detail/error key, or an argument to a call whose name "
    "contains refus/deny/block. Each one is reported with its file, line, "
    "function and module; whether the sentence itself names a party is read from "
    "its words; the party is attributed from the emitting module when the caller "
    "names the modules that stand for the guard and for the program's scope."
)

PARTY_WORDS = (
    "guard",
    "scope",
    "program",
    "policy",
    "authoris",
    "authoriz",
    "allowlist",
    "permission",
)

REASON_KEYS = {"reason", "message", "detail", "error", "refused", "refusal"}


def _module_prefix(path: str) -> str:
    return path[:-3].replace("/", ".") if path.endswith(".py") else path.replace("/", ".")


def _enclosing(tree: ast.AST) -> dict[int, str]:
    owners: dict[int, str] = {}

    def visit(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            name = getattr(child, "name", None)
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qualified = f"{prefix}.{name}" if prefix else str(name)
                for inner in ast.walk(child):
                    owners.setdefault(getattr(inner, "lineno", 0), qualified)
                visit(child, qualified)
            else:
                visit(child, prefix)

    visit(tree, "")
    return owners


def _sentence_of(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _is_refusal_call(node: ast.Call) -> bool:
    try:
        name = ast.unparse(node.func).lower()
    except Exception:  # pragma: no cover
        return False
    return any(word in name for word in ("refus", "deny", "block"))


def analyse_refusals(
    texts: Mapping[str, str],
    languages: Mapping[str, str],
    guard_modules: tuple[str, ...] = (),
    scope_modules: tuple[str, ...] = (),
    min_length: int = 12,
) -> dict[str, Any]:
    """Every refusal sentence, where it is emitted, and whether it names a party."""

    python_texts = {
        path: text for path, text in texts.items() if languages.get(path) == "Python"
    }
    rows: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []

    for path in sorted(python_texts):
        try:
            tree = ast.parse(python_texts[path], filename=path)
        except (SyntaxError, ValueError, RecursionError) as error:
            errors.append({"path": path, "error": f"{type(error).__name__}: {error}"})
            continue
        prefix = _module_prefix(path)
        owners = {
            line: (f"{prefix}.{name}" if name else prefix)
            for line, name in _enclosing(tree).items()
        }

        def add(node: ast.AST, kind: str, supplied_party: str | None = None,
                exc_type: str | None = None) -> None:
            sentence = _sentence_of(node)
            if sentence is None:
                return
            text = sentence.strip()
            if len(text) < min_length or not re.search(r"[a-z]", text):
                return
            # A reason code is not a sentence: "scope_denied" names a party in its
            # characters without telling a reader which party refused.
            if re.fullmatch(r"[a-z0-9_.:\-]+", text):
                return
            line = getattr(node, "lineno", 0)
            module = prefix
            lowered = text.lower()
            named = [word for word in PARTY_WORDS if word in lowered]
            rows.append(
                {
                    "sentence": text,
                    "kind": kind,
                    "file": path,
                    "line": line,
                    "function": owners.get(line, module),
                    "module": module,
                    "names_a_party": bool(named),
                    "party_words": named,
                    "party": _party_for(module, guard_modules, scope_modules),
                    # The structural half: a refusal type that requires a party is
                    # given one at the site that raises it, and that is a stronger
                    # fact than any reading of the sentence's words.
                    "party_supplied_by_raiser": supplied_party is not None,
                    "party_supplied": supplied_party,
                    "raised_type": exc_type,
                    "counted_as_a_refusal": _not_counted_because(path, exc_type) is None,
                    "not_counted_because": _not_counted_because(path, exc_type),
                }
            )

        for node in ast.walk(tree):
            if isinstance(node, ast.Raise) and node.exc is not None:
                supplied = _supplied_party(node.exc)
                exc_type = _raised_type(node.exc)
                for inner in ast.walk(node.exc):
                    if isinstance(inner, ast.Constant) and isinstance(inner.value, str):
                        add(inner, "raised", supplied, exc_type)
                    elif isinstance(inner, ast.Dict):
                        for key, value in zip(inner.keys, inner.values):
                            if isinstance(key, ast.Constant) and str(key.value) in REASON_KEYS:
                                add(value, "raised", supplied, exc_type)
            elif isinstance(node, ast.Dict):
                for key, value in zip(node.keys, node.values):
                    if isinstance(key, ast.Constant) and str(key.value) in REASON_KEYS:
                        add(value, "recorded")
            elif isinstance(node, ast.Call) and _is_refusal_call(node):
                for argument in node.args:
                    add(argument, "passed to a refusal")

    seen: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        seen.setdefault(row["sentence"], []).append(row)
    shared = {
        sentence: sorted({item["module"] for item in items})
        for sentence, items in seen.items()
        if len({item["module"] for item in items}) > 1
    }

    modules = sorted({row["module"] for row in rows})
    return {
        "schema": SCHEMA_ID,
        "method": METHOD,
        "stats": {
            # The old number is kept beside the new one, so the change in what is
            # counted is visible rather than a quiet improvement in the figure.
            "sentences": len(rows),
            "counted_refusals": sum(1 for row in rows if row["counted_as_a_refusal"]),
            "not_counted": sum(1 for row in rows if not row["counted_as_a_refusal"]),
            "distinct_sentences": len(seen),
            "naming_a_party": sum(1 for row in rows if row["names_a_party"]),
            "not_naming_a_party": sum(1 for row in rows if not row["names_a_party"]),
            # The same two counts over the sentences that are refusals. The
            # denominator changed; these are the numbers a reader should quote.
            "counted_naming_a_party": sum(
                1 for row in rows if row["counted_as_a_refusal"] and row["names_a_party"]),
            "counted_not_naming_a_party": sum(
                1 for row in rows if row["counted_as_a_refusal"] and not row["names_a_party"]),
            "modules_emitting": len(modules),
            "sentences_emitted_by_more_than_one_module": len(shared),
            "attributed_by_module": sum(
                1 for row in rows if row["party"] != "not stated by the module"
            ),
            "party_supplied_by_the_raiser": sum(
                1 for row in rows if row["party_supplied_by_raiser"]
            ),
            "python_files_unparsed": len(errors),
        },
        "rows": rows,
        "shared_sentences": shared,
        "unparsed_files": errors,
        "limits": [
            "A refusal is read from the shape of the code: a sentence in a raise, "
            "under a reason/message/detail/error key, or passed to a function whose "
            "name contains refus/deny/block. A refusal assembled at run time from "
            "pieces is not one literal and is not listed.",
            "Whether a sentence names a party is read from its words, not from what "
            "it means. A sentence naming a party it did not refuse is reported the "
            "same way as one that names the right party, and the words are listed "
            "so the reader can see which.",
            "A party supplied by the raiser is read from the party= keyword of the "
            "raise and named by the constant it is set to. It is a fact about the "
            "code, not about the sentence: the sentence may still name no party in "
            "its words, and both counts are reported so neither is read as the other.",
            "The party is attributed from the emitting module only when the caller "
            "names the modules that stand for the guard and the program's scope; "
            "otherwise every row says 'not stated by the module'.",
        ],
    }


# What the count is of. A refusal is a party declining to do something. Three
# things in a tree look like one and are not:
#   - a tool script's own strings (data/): the tool refuses its own input, and
#     the engine neither raised it nor can attribute it;
#   - a test fixture's strings: nothing is refused;
#   - an argument validation (`InvalidTarget`): the caller passed something that
#     is not a usable target, which is a malformed request rather than a party's
#     decision. Counting it inflates the denominator and buries the number that
#     matters.
_TOOL_PREFIXES = ("data/",)
_TEST_PREFIXES = ("tests/", "test/")
_VALIDATION_TYPES = frozenset({"InvalidTarget"})


def _raised_type(exc: ast.AST) -> str | None:
    """The exception type a raise names, when it names one by a plain name."""

    target = exc.func if isinstance(exc, ast.Call) else exc
    if isinstance(target, ast.Name):
        return target.id
    if isinstance(target, ast.Attribute):
        return target.attr
    return None


def _not_counted_because(path: str, exc_type: str | None) -> str | None:
    """Why this sentence is not a refusal, or None when it is one."""

    normalised = path.replace("\\", "/")
    if normalised.startswith(_TOOL_PREFIXES):
        return "a tool script's own string: the tool refuses its own input, not a party a run can name"
    if normalised.startswith(_TEST_PREFIXES):
        return "a test fixture's string: nothing is refused"
    if exc_type in _VALIDATION_TYPES:
        return "an argument validation: the caller passed something that is not a usable target"
    return None


def _supplied_party(exc: ast.AST) -> str | None:
    """The party a raise site supplies, when the refusal type asks for one.

    A refusal type that cannot be constructed without a party makes the raiser
    say which party refused. That is read here from the keyword itself, and the
    constant's name is lowercased to the value it carries (`PROGRAM_SCOPE` is
    `program_scope`). A value that is not a plain constant name is reported as
    supplied but unnamed, rather than guessed at.
    """

    if not isinstance(exc, ast.Call):
        return None
    for keyword in exc.keywords:
        if keyword.arg != "party":
            continue
        value = keyword.value
        if isinstance(value, ast.Name):
            return value.id.lower()
        if isinstance(value, ast.Attribute):
            return value.attr.lower()
        return "supplied, not a named constant"
    return None


def _party_for(
    module: str,
    guard_modules: tuple[str, ...],
    scope_modules: tuple[str, ...],
) -> str:
    for candidate in guard_modules:
        if module == candidate or module.startswith(candidate + "."):
            return "the application's guard"
    for candidate in scope_modules:
        if module == candidate or module.startswith(candidate + "."):
            return "the program's scope"
    return "not stated by the module"
