"""A probability estimate per finding, and the score it would produce.

Nothing in this module changes a severity, a band or a risk. It produces a
before/after number for a reader to review, and it says plainly when the
evidence needed for an estimate is not there.

Two things are kept apart on purpose:

* probability - how likely the stated problem is to be real and to bite;
* confidence - how much the evidence behind that estimate is worth.

A problem can be highly likely while our confidence in the estimate is low
because little evidence was available, and the table says so in both columns.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any, Iterable, Mapping

from blackbox.claims import EXECUTION, NONE, STRUCTURE
from blackbox.trace import OBSERVED_EXECUTION
from blackbox.scoring import centrality_for, exposure_for, priority_score
from blackbox.occurrences import OccurrenceTable
from blackbox.statements import (
    Statement,
    enclosing_procedure,
    joins_lines,
    logical_statement,
)

METHOD = (
    "Each finding keeps the score it has today (severity x exposure x centrality "
    "x the detector's confidence). The proposed score applies the same severity, "
    "exposure and centrality with an estimated probability in place of the "
    "detector's confidence. Severity is never changed here, probability never "
    "enters a priority band, and a finding whose evidence is not available gets "
    "no estimate at all rather than a low one."
)

UNKNOWN = "UNKNOWN"


def impact_state(risk: Mapping[str, Any] | None) -> dict[str, Any]:
    """The business impact of one risk, and whether it is known.

    `known` means the owner's answers made the level known. It does not mean
    that some risk aggregates the finding: a finding whose level is UNKNOWN does
    not answer the impact question, and saying it did made the criteria block
    report criterion 4 as met while the answer panel, reading the same finding,
    reported it as not answered. This function is the one place that decides, so
    the two cannot disagree again.
    """

    if not risk:
        return {
            "state": UNKNOWN,
            "level": UNKNOWN,
            "risk_id": None,
            "risk_title": None,
            "reason": (
                "no risk aggregates this finding, so it has no business impact "
                "and no priority band"
            ),
        }
    impact = risk.get("business_impact") or {}
    level = impact.get("level") or UNKNOWN
    known = str(level) != UNKNOWN
    return {
        "state": "known" if known else UNKNOWN,
        "level": level,
        "level_basis": impact.get("level_basis") or UNKNOWN,
        "proven": [entry.get("statement") for entry in impact.get("proven") or []],
        "inferred": [
            entry.get("statement") for entry in impact.get("inferred_from") or []
        ],
        "unknown": [entry.get("field") for entry in impact.get("owner") or []],
        "risk_id": risk.get("id"),
        "risk_title": risk.get("title"),
        "reason": ""
        if known
        else (
            "impact comes from the owner, not from the code: the level stays "
            "UNKNOWN until the owner answers the questions in owner_facts_needed"
        ),
    }

SEVERITY_VALUE = {"high": 5, "medium": 3, "low": 2}

GRAPH_LIMITS = (
    "CreateObject and COM instantiation, CallByName, menu items and event "
    "handlers wired at run time, forms loaded by name, calls built from strings, "
    "and any caller outside this project"
)

GRAPH_SOURCES = (
    "project-file entries, symbol references to declared procedures, variables, "
    "types and forms, and .Show calls"
)

QUOTED = re.compile(r'"[^"]{6,}"')
PLACEHOLDER = re.compile(
    r"(example|changeme|change_me|your[_-]|placeholder|<[^>]{1,20}>|x{4,})", re.I
)
CONTROL_REF = re.compile(r"&\s*(txt|Me\.|cbo|lst|Text|Request|QueryString)", re.I)
CREDENTIAL = re.compile(
    r"(password|passwd|pwd|user\s*id|uid|api[_-]?key|token|secret)\s*=\s*[^\s;]{3,}",
    re.I,
)
FORMAT_DECL = re.compile(r"^(VERSION\s+\d|Type=Exe|Object=|Begin\s+VB\.)", re.I)
OLD_API = re.compile(
    r"Declare\s+(?:Function|Sub)|New\s+ADODB\.|CreateObject\(|msvbvm60|MSVBVM60", re.I
)
UNAVAILABLE = ("The analysed text", "Line ", "no analysed text")


def _evidence_signals(excerpt: str) -> dict[str, Any]:
    """What the cited line itself shows, and nothing about the finding's type."""

    text = (excerpt or "").strip()
    if not text or text.startswith(UNAVAILABLE):
        return {
            "available": False,
            "direct": False,
            "literal": False,
            "placeholder": False,
            "notes": [],
        }

    notes: list[str] = []
    placeholder = bool(PLACEHOLDER.search(text))
    credential = bool(CREDENTIAL.search(text)) and not placeholder
    control = bool(CONTROL_REF.search(text))
    old_api = bool(OLD_API.search(text))
    format_decl = bool(FORMAT_DECL.search(text))

    if credential:
        notes.append("the cited line assigns a credential-like value")
    if control:
        notes.append("a value the user controls is concatenated into the statement")
    if old_api:
        notes.append("the call into the old runtime or COM object is visible")
    if format_decl:
        notes.append("the cited line is the file's own format declaration")
    if placeholder:
        notes.append("the cited value reads as a placeholder, so it may not be live")
    if not notes:
        notes.append("the cited line is visible but shows no construct by itself")

    return {
        "available": True,
        "direct": control or old_api or credential,
        "format": format_decl,
        "placeholder": placeholder,
        "notes": notes,
    }


def _observation_state(trace: Any, file: str, start: Any, end: Any) -> str:
    """The trace's answer for this line, or an empty string when there is none."""

    if trace is None:
        return ""
    try:
        return trace.state(file, start, end)
    except AttributeError:  # a trace object from before the four states existed
        return OBSERVED_EXECUTION if trace.observed(file, start, end) else "NOT_OBSERVED"


def _reachable_files(
    screens: Iterable[Mapping[str, Any]], dependencies: Iterable[Any]
) -> tuple[set[str], dict[str, list[str]]]:
    """Files a screen or the startup path reaches, and one path into each."""

    forward: dict[str, set[str]] = {}
    for dependency in dependencies:
        forward.setdefault(dependency.source, set()).add(dependency.target)

    reached: set[str] = set()
    paths: dict[str, list[str]] = {}
    for screen in screens:
        start = str(screen.get("file") or "")
        if not start:
            continue
        reached.add(start)
        paths.setdefault(start, [start])
        stack = [start]
        seen = {start}
        while stack:
            node = stack.pop()
            for neighbour in forward.get(node, set()):
                if neighbour in seen:
                    continue
                seen.add(neighbour)
                reached.add(neighbour)
                paths.setdefault(neighbour, paths.get(node, [node]) + [neighbour])
                stack.append(neighbour)
    return reached, paths


# PRIOR_FLOOR is not evidence. It is the point an estimate starts from when
# nothing is known, and it never enters the evidence chain: the basis prints it
# as a floor, not as a signal. The scale leaves room for every signal to show,
# so no single signal reaches the ceiling and only the strongest combination of
# independent evidence does.
PRIOR_FLOOR = 0.45
BASE = PRIOR_FLOOR
WEIGHT_CONSTRUCT = 0.30
WEIGHT_FORMAT = 0.20
WEIGHT_REACHABLE = 0.12
# Execution evidence. A path in the graph proves reachability at most; these two
# weights are the only ones that may raise the probability of execution, and each
# names the evidence it needs.
WEIGHT_EXEC_STARTUP = 0.12
WEIGHT_EXEC_SCREEN = 0.08
WEIGHT_EXEC_OBSERVED = 0.12
WEIGHT_REPEAT = 0.05
WEIGHT_REPEAT_MANY = 0.08
WEIGHT_REPEAT_SAME_FILE = 0.0
WEIGHT_REPEAT_SAME_CONTEXT = 0.0
WEIGHT_PLACEHOLDER = -0.25
FLOOR, CEILING = 0.05, 0.95


STRING_LITERAL = re.compile(r'"[^"]*"')
CONTROL_REFERENCE = re.compile(
    r"\b(?:txt|cbo|lst|opt|chk|fra|pic|cmd|lbl|tmr|mnu)\w*|\bMe\.\w+", re.I
)


def evidence_identity(
    file: str, statement: Statement | None, line: Any, excerpt: str
) -> str:
    """One piece of evidence: the file, the statement's line range, its text.

    Two findings with the same identity cite the same evidence, whatever rule
    raised them.
    """

    if statement is not None:
        span = f"{statement.start}-{statement.end}"
        text = statement.text
    else:
        span = str(line)
        text = excerpt
    digest = hashlib.sha1(f"{file}|{span}|{text}".encode("utf-8")).hexdigest()
    return digest[:12]


def construct_shape(text: str) -> str:
    """The construct with its literals and control names abstracted away.

    Two occurrences have the same shape when they build the same thing the same
    way - a string concatenated with a control value is one shape, whatever the
    control is called.
    """

    shape = STRING_LITERAL.sub('"<str>"', text or "")
    shape = CONTROL_REFERENCE.sub("<control>", shape)
    return re.sub(r"\s+", " ", shape).strip()[:160]


def _line_text(statement: Statement, number: int) -> str:
    try:
        index = statement.lines.index(number)
    except ValueError:
        return ""
    return statement.line_texts[index]


def _signed(value: float) -> str:
    return f"{value:+.2f}"


def reason_for(change: str, mechanism: str, higher: str, lower: str, note: str) -> str:
    if change == "rose":
        return (
            "The score rose because " + mechanism
            + ", which the detector's confidence did not account for" + note
            + f". It would rise further with {higher}, and fall with {lower}."
        )
    if change == "fell":
        return (
            "The score fell because " + mechanism
            + ", so the detector's confidence assumed more than the cited evidence "
            "supports" + note
            + f". It would rise with {higher}, and fall further with {lower}."
        )
    return (
        "The score did not move because the path that causes the risk did not "
        "change and the evidence is what the detector already assumed: "
        + mechanism + note + ". No new evidence would justify reclassifying it."
    )


def _path_kind(
    path: list[str] | None, startup_file: str, screen_files: set[str] | None = None
) -> str:
    """Whether the path runs when the system starts, or only if a screen is opened.

    The startup path is unconditional: the code on it runs when the system
    launches. A path that passes through a screen the user has to open, or that
    lands on such a screen, runs only if that screen is used. That difference is
    the whole reason execution evidence is a separate signal from a path in the
    graph.
    """

    if not path:
        return ""
    if not startup_file:
        return "screen"
    if path[-1] == startup_file:
        return "startup"
    if len(path) > 1 and path[-1] in (screen_files or set()):
        return "screen"
    screens_on_path = [
        step for step in path[:-1] if step in (screen_files or {startup_file})
    ]
    return "startup" if screens_on_path and screens_on_path[-1] == startup_file else "screen"


def estimate(
    *,
    finding: Mapping[str, Any],
    severity_value: int,
    detector_confidence: float,
    excerpt: str,
    file: str,
    line: Any,
    statement: Statement | None,
    language: str | None = None,
    path: list[str] | None,
    path_kind: str = "",
    structural_sources: list[str] | None = None,
    observed: bool = False,
    observation_state: str = "",
    observed_line: int | None = None,
    trace_source: str = "",
    occurrences: list[dict[str, Any]] | None = None,
    occurrence_table: "OccurrenceTable | None" = None,
    method_note: str,
    graph_files: int = 0,
    graph_edges: int = 0,
) -> dict[str, Any]:
    """One row: the evidence, the estimate it supports, and why it moves.

    The basis says what the evidence is and where it sits. The reason says what
    that evidence means for the operation - not which number is larger.
    """

    statement_text = statement.text if statement else excerpt
    signals = _evidence_signals(statement_text)
    location = f"{file}:{line}"
    span = statement.describe() if statement else f"line {line}"

    if not signals["available"]:
        return {
            "probability": None,
            "confidence": 0.0,
            "status": "unknown",
            "basis": [
                f"cited line {location}: the analysed text is not available, so "
                "there is no evidence to weigh"
            ],
            "change": "unknown",
            "change_reason": (
                "The score was not estimated: the text at the cited line was not "
                "part of the analysis, and a missing line is not evidence that the "
                "problem is unlikely. It stays unestimated until the line is read."
            ),
            "mechanism": "",
            "higher": "",
            "lower": "",
            "placeholder_note": "",
            "contexts": [],
            "context_count": 0,
            "further_contexts": 0,
            "context_partition": [],
            "independence_score": 0.0,
            "support_factors": [],
        }

    total = BASE
    basis: list[str] = [f"prior floor {PRIOR_FLOOR:.2f} (no evidence either way)"]

    construct_note = ""
    if signals["direct"]:
        total += WEIGHT_CONSTRUCT
        construct_note = f"the construct is visible in the statement {_signed(WEIGHT_CONSTRUCT)}"
    elif signals["format"]:
        total += WEIGHT_FORMAT
        construct_note = f"the statement is the file's own format declaration {_signed(WEIGHT_FORMAT)}"
    else:
        construct_note = f"the statement shows no construct that proves the problem {_signed(0.0)}"

    basis.append(
        f"cited line {location}: {excerpt.strip()[:160]!r}"
    )
    if statement is None:
        # No text for this file reached the model, or the line is a comment or
        # out of range. The reading above is the cited line and nothing more, and
        # it is named as a line so the report never implies a statement it did
        # not read.
        basis.append(
            f"statement: not read at {location}. No joined text was available for "
            "this file, so the reading is the cited line alone, reported as a "
            f"line rather than as a statement - "
            + "; ".join(signals["notes"])
            + f"; {construct_note}"
        )
    else:
        basis.append(
            f"statement at {file} {span}: {statement_text.strip()[:220]!r} - "
            + "; ".join(signals["notes"])
            + f"; {construct_note}"
        )
        if statement.start == statement.end and not joins_lines(language):
            basis.append(
                f"joining: {language or 'this language'} has no continuation rule "
                "in the extractor, so the statement is the cited line and is not "
                "claimed to be more"
            )
    if statement and statement.start != statement.end:
        basis.append(
            f"statement boundaries: starts at line {statement.start}, ends at line "
            f"{statement.end}, joined by the language's continuation rule"
        )
        construct_lines = [
            number
            for number in statement.lines
            if _evidence_signals(_line_text(statement, number))["direct"]
        ]
        if construct_lines and line not in construct_lines:
            basis.append(
                "the construct sits on line "
                + ", ".join(str(number) for number in construct_lines)
                + f", not on the cited line {line}; reading the cited line alone "
                "would understate it"
            )

    # The four claims are kept apart, and the model says which one it reports.
    #
    #   structure    a path exists in the analysed graph at all
    #   reachability a path from an entry point (a screen or the startup screen)
    #                reaches the file
    #   execution    there is evidence the path is taken: the startup screen runs
    #                it, or a screen the user can open calls it
    #   occurrence   evidence that the construct happens or recurs
    #
    # Only execution evidence may raise the probability of execution. A path in
    # the structure is not a path taken, so it raises reachability and nothing
    # else. Recurrence is evidence of how widespread the construct is, not of
    # this line running, so it is reported and counted in confidence but never
    # added to the probability.
    structural_sources = sorted(set(structural_sources or []))
    if path and not path_kind:
        # A caller that hands over a path and no kind is describing a path from
        # an entry point with no screen transition in it.
        path_kind = "startup"
    structure = {
        "path_exists": bool(path or structural_sources),
        "linked_from": structural_sources,
        "entry_path": list(path or []),
        "entry_kind": path_kind,
    }

    if observed:
        execution_weight = WEIGHT_EXEC_OBSERVED
        execution_note = (
            "observed: the trace "
            + (trace_source or "supplied")
            + f" records execution at {file}:{observed_line}"
        )
        claim = EXECUTION
    elif path_kind == "startup" and path:
        execution_weight = WEIGHT_EXEC_STARTUP
        execution_note = (
            f"the path starts at the startup screen {path[0]}, so it is taken when "
            "the system starts"
        )
        claim = EXECUTION
    elif path_kind == "screen" and path:
        execution_weight = WEIGHT_EXEC_SCREEN
        execution_note = (
            f"the path starts at {path[0]}, a screen the user can open and call it "
            "from"
        )
        claim = EXECUTION
    elif path or structural_sources:
        execution_weight = 0.0
        execution_note = (
            "unproven: the graph links the file ("
            + (", ".join((path or []) + structural_sources[:3]) or "no source")
            + ") but no screen and no startup path reaches it, so a path in the "
            "structure is not a path taken"
        )
        claim = STRUCTURE
    else:
        execution_weight = 0.0
        execution_note = (
            f"unproven: no path to {file} was found in the analysed dependency "
            f"graph ({graph_files} files, {graph_edges} edges, built from "
            f"{GRAPH_SOURCES}). That graph does not represent {GRAPH_LIMITS}. "
            "Reachability is unproven, not disproved"
        )
        claim = NONE

    occurrence_count = len(occurrences or [])
    contexts: dict[tuple[str, str, str], list[str]] = {}
    for item in occurrences or []:
        key = (
            str(item.get("screen") or ""),
            str(item.get("procedure") or ""),
            str(item.get("shape") or ""),
        )
        contexts.setdefault(key, []).append(f"{item.get('file')}:{item.get('line')}")
    distinct_contexts = len(contexts)

    # The cited occurrence's own context is the occurrence being priced: only
    # contexts beyond it are independent evidence of recurrence.
    further_contexts = max(0, distinct_contexts - 1)
    if further_contexts >= 2:
        recurrence_weight = WEIGHT_REPEAT_MANY
    elif further_contexts == 1:
        recurrence_weight = WEIGHT_REPEAT
    else:
        recurrence_weight = WEIGHT_REPEAT_SAME_CONTEXT

    occurrence = {
        "count": occurrence_count,
        "contexts": distinct_contexts,
        "independent": further_contexts,
        "systemic": further_contexts >= 1,
        "weight": recurrence_weight,
    }

    construct_weight = (
        WEIGHT_CONSTRUCT
        if signals["direct"]
        else (WEIGHT_FORMAT if signals["format"] else 0.0)
    )
    placeholder_weight = WEIGHT_PLACEHOLDER if signals["placeholder"] else 0.0

    # Reachability is the same evidence with the path weight in place of the
    # execution weight, so it is always at or above the probability of execution
    # and is equal to it exactly when nothing shows the path is taken.
    reachability_total = (
        BASE
        + construct_weight
        + (WEIGHT_REACHABLE if path else 0.0)
        + recurrence_weight
        + placeholder_weight
    )
    # Probability of execution: the construct, evidence the path is taken, and
    # recurrence. A path that exists but is not shown to be taken adds nothing.
    execution_total = (
        BASE
        + construct_weight
        + execution_weight
        + recurrence_weight
        + placeholder_weight
    )

    reachability = round(min(CEILING, max(FLOOR, reachability_total)), 2)
    probability = round(min(CEILING, max(FLOOR, execution_total)), 2)
    total = execution_total

    execution_kind = (
        "observed"
        if observed
        else ("startup" if path_kind == "startup" and path else ("screen" if path_kind == "screen" and path else ""))
    )

    evidence_classes = ["statement"]
    if path:
        evidence_classes.append("reachability")
    if execution_weight:
        evidence_classes.append("execution")
    if observed:
        evidence_classes.append("observation")
    if recurrence_weight:
        evidence_classes.append("occurrence")

    basis.append(
        "structure: "
        + (
            "a path exists in the graph: " + " -> ".join(path)
            if path
            else (
                "the graph links the file from "
                + ", ".join(structural_sources[:4])
                + ", but no path from a screen was found"
                if structural_sources
                else "no path to the file was found in the analysed graph"
            )
        )
    )
    basis.append(
        "reachability: "
        + (
            f"a path from an entry point reaches the file ({' -> '.join(path)})"
            if path
            else "not established: nothing from a screen or the startup screen "
            "reaches the file"
        )
    )
    basis.append(
        f"execution evidence ({_signed(execution_weight)}): " + execution_note
    )

    if occurrence_count > 1:
        screens = {key[0] for key in contexts}
        procedures = {key[1] for key in contexts}
        shapes = {key[2] for key in contexts}
        differed = []
        shared = []
        for label, values in (
            ("execution path and screen", screens),
            ("procedure", procedures),
            ("construct shape", shapes),
        ):
            (differed if len(values) > 1 else shared).append(
                f"{label} ({len(values)})"
            )
        basis.append(
            f"recurrence: {occurrence_count} occurrences in {distinct_contexts} "
            f"distinct context(s), of which {further_contexts} are independent of "
            "the cited occurrence. Independence by dimension: "
            f"{len(screens)} screen or startup path(s), {len(procedures)} "
            f"procedure(s), {len(shapes)} construct shape(s). "
            + ("Differs: " + ", ".join(differed) + ". " if differed else "")
            + (
                "Does not differ: " + ", ".join(shared) + ", so the repeats are "
                "not independent evidence. "
                if shared
                else ""
            )
            + f"Occurrence weight {_signed(recurrence_weight)} "
            + (
                "(one context, so repetition adds nothing)"
                if recurrence_weight == 0.0
                else "(independent contexts, so the construct is systemic)"
            )
        )
    else:
        basis.append(
            "recurrence: this is the only occurrence in the project, so nothing "
            "recurs"
        )

    deltas = [BASE, construct_weight, execution_weight, recurrence_weight]
    if signals["placeholder"]:
        deltas.append(placeholder_weight)
    basis.append(
        "working: "
        + " ".join(_signed(delta) for delta in deltas)
        + f" = {execution_total:.2f} (probability of execution; classes: "
        + ", ".join(evidence_classes)
        + f"); reachability {reachability:.2f}"
        + (
            f", held at the {'ceiling' if total > CEILING else 'floor'} {probability}"
            if round(total, 2) != probability
            else ""
        )
    )
    basis.append(f"detector: {method_note}, confidence in the match {detector_confidence}")

    # Confidence counts the independent facts the estimate rests on, and nothing
    # else. A fact that is missing simply does not count; it is never subtracted
    # a second time, and a duplicate of a fact already counted adds nothing.
    support: list[str] = ["the statement was read"]
    if path:
        support.append("a path from a screen or the startup path reaches the file")
    if observed:
        support.append(
            f"observed execution: the trace records {file}:{observed_line}"
        )
    elif execution_weight:
        support.append(
            "execution evidence: "
            + (
                "the startup screen runs it on launch"
                if path_kind == "startup"
                else "a screen the user can open calls it"
            )
        )
    if further_contexts >= 1:
        support.append(
            f"{further_contexts} further independent context(s) carry the same "
            "construct"
        )
    if not signals["placeholder"]:
        support.append("the cited value does not read as a placeholder")
    confidence = round(min(0.85, 0.35 + 0.12 * len(support)), 2)
    basis.append(
        f"confidence: {len(support)} independent support factor(s) - "
        + "; ".join(support)
        + (
            ""
            if execution_weight
            else " (no execution evidence, so this confidence is about "
            "reachability, not about the code running)"
        )
    )

    # The reason: why this evidence moves the score, in the direction it moved.
    if probability > detector_confidence + 1e-9:
        change, verb = "rose", "rose"
    elif probability < detector_confidence - 1e-9:
        change, verb = "fell", "fell"
    else:
        change, verb = "unchanged", "did not move"

    strong: list[str] = []
    if signals["direct"]:
        strong.append("the cited line shows the problem itself")
    if observed:
        strong.append(
            f"the trace records execution at {file}:{observed_line}, which is "
            "evidence the path is taken"
        )
    elif path_kind == "startup":
        strong.append(
            "the execution path starts at the startup screen ("
            + " -> ".join(path or [])
            + "), "
            "which is evidence the path is taken"
        )
    elif path_kind == "screen":
        strong.append(
            "the execution path starts at a screen the user can open ("
            + " -> ".join(path or [])
            + "), which is evidence the path can be taken"
        )
    if distinct_contexts > 1 and further_contexts >= 1:
        strong.append(
            f"the same construction appears in {further_contexts} independent "
            "context(s)"
        )

    missing: list[str] = []
    if not signals["direct"]:
        missing.append(
            "the cited line does not show the problem itself"
            + (" (it is the file's own format declaration)" if signals["format"] else "")
        )
    if not execution_weight:
        missing.append(
            "no evidence shows the path is taken: the graph links the file but "
            "nothing from a screen or the startup path reaches it, so execution "
            "stays unproven"
            if (path or structural_sources)
            else "no path to the file was found in the analysed graph, which makes "
            "reachability unproven rather than disproved"
        )
    if occurrence_count == 1:
        missing.append("the pattern appears only once")
    elif distinct_contexts == 1:
        missing.append(
            f"all {occurrence_count} occurrences share one context, so repetition "
            "is not independent evidence"
        )

    if execution_weight:
        higher = (
            "a runtime trace or a log showing the call actually happening"
        )
        lower = (
            "a guard, a flag or a validation step between the entry point and this "
            "line that the analysis did not read"
        )
    else:
        higher = (
            "a call from a screen, a startup path, or a runtime observation showing "
            "the file is reached"
        )
        lower = "evidence that the file is not deployed or not called at all"

    placeholder_note = (
        ", and the value reads as a placeholder, which points to a sample rather "
        "than a live credential"
        if signals["placeholder"]
        else ""
    )
    mechanism = "; ".join(strong or missing)

    if change == "rose":
        reason = (
            "The score rose because "
            + "; ".join(strong)
            + f", which the detector's flat confidence ({detector_confidence}) did "
            "not account for"
            + placeholder_note
            + f". It would rise further with {higher}, and fall with {lower}."
        )
    elif change == "fell":
        reason = (
            "The score fell because "
            + "; ".join(missing or ["the evidence is thinner than the match suggested"])
            + f", so the detector's confidence ({detector_confidence}) assumed more "
            "than the cited evidence supports"
            + placeholder_note
            + f". It would rise with {higher}, and fall further with {lower}."
        )
    else:
        reason = (
            "The score did not move because the evidence is what the detector "
            "already assumed: "
            + "; ".join(strong or missing)
            + ". No new evidence would justify reclassifying it."
        )

    return {
        "probability": probability,
        "claim": claim,
        "structure": structure,
        "reachability_established": bool(path),
        "reachability": reachability,
        "execution": probability,
        "execution_weight": execution_weight,
        "execution_evidence": execution_note,
        "occurrence": occurrence,
        "evidence_classes": evidence_classes,
        "execution_kind": execution_kind,
        "observation": {
            "observed": bool(observed),
            # What the trace could say about this line, out of four states. A
            # miss is only "did not execute" when the trace proves it watched
            # the line; otherwise it is NOT_OBSERVED or INSUFFICIENT_COVERAGE,
            # and neither is evidence that the code did not run.
            "state": observation_state or ("NOT_OBSERVED" if not observed else OBSERVED_EXECUTION),
            "line": observed_line if observed else None,
            "source": trace_source,
        },
        "confidence": confidence,
        "status": "estimated",
        "basis": basis,
        "change": change,
        "change_reason": reason,
        "mechanism": mechanism,
        "higher": higher,
        "lower": lower,
        "placeholder_note": placeholder_note,
        # The contexts themselves live once in the report's occurrence table;
        # the row carries the reference and the counts that were computed from
        # them, so nothing about the finding changes, only where the list sits.
        "contexts": (
            [
                {
                    "screen": key[0],
                    "procedure": key[1],
                    "shape": key[2],
                    "occurrences": places,
                }
                for key, places in contexts.items()
            ]
            if occurrence_table is None
            else []
        ),
        "contexts_ref": (
            occurrence_table.add(
                [
                    {
                        "screen": key[0],
                        "procedure": key[1],
                        "shape": key[2],
                        "occurrences": places,
                    }
                    for key, places in contexts.items()
                ]
            )
            if occurrence_table is not None
            else ""
        ),
        "context_count": distinct_contexts,
        "further_contexts": further_contexts,
        "context_partition": sorted(len(places) for places in contexts.values()),
        "independence_score": recurrence_weight,
        "support_factors": support,
    }


def build_probability_view(
    *,
    findings: list[dict[str, Any]],
    risks: list[dict[str, Any]],
    priorities: Mapping[str, Any],
    files: Iterable[Any],
    dependencies: Iterable[Any],
    system: Mapping[str, Any],
    excerpts: Mapping[tuple[str, Any], str] | None = None,
    texts: Mapping[str, str] | None = None,
    trace: Any = None,
) -> dict[str, Any]:
    """The before/after table, its counts, and worked examples."""

    file_list = list(files)
    dependency_list = list(dependencies)
    by_path = {record.path: record for record in file_list}

    from collections import Counter

    in_degree = Counter(
        dependency.target
        for dependency in dependency_list
        if dependency.target in by_path
    )
    in_degree_map = dict(in_degree)

    scored = {
        (item["file"], item["line"], item["finding"]): item
        for item in (priorities.get("items") or [])
    }
    risk_by_id = {risk["id"]: risk for risk in risks}
    reachable, reach_paths = _reachable_files(
        system.get("screens") or [], dependency_list
    )
    entry = system.get("entry_point") or {}
    startup_name = str(entry.get("startup") or "")
    startup_file = ""
    for screen in system.get("screens") or []:
        if screen.get("name") == startup_name:
            startup_file = str(screen.get("file") or "")
    if not startup_file and startup_name and ("/" in startup_name or "." in startup_name):
        # An extension's entry point is a file the browser starts, not a screen
        # the user opens. Without this the background script would have no
        # caller at all, which is true of the code and false of the system.
        startup_file = startup_name.lstrip("./")
        if startup_file not in reachable:
            reachable, reach_paths = _reachable_files(
                [*(system.get("screens") or []), {"file": startup_file}],
                dependency_list,
            )
    inbound: dict[str, set[str]] = {}
    for dependency in dependency_list:
        if dependency.source != dependency.target:
            inbound.setdefault(dependency.target, set()).add(dependency.source)
    occurrences_by_title: dict[str, list[dict[str, Any]]] = {}
    for finding in findings:
        occurrence_file = str(finding.get("file") or "")
        occurrence_line = finding.get("line")
        screen_path = reach_paths.get(occurrence_file)
        occurrence_body = texts.get(occurrence_file, "")
        occurrence_record = by_path.get(occurrence_file)
        occurrence_statement = (
            logical_statement(
                occurrence_body,
                int(occurrence_line),
                occurrence_record.language if occurrence_record else None,
            )
            if occurrence_body and occurrence_line
            else None
        )
        occurrences_by_title.setdefault(
            str(finding.get("title") or ""), []
        ).append(
            {
                "file": occurrence_file,
                "line": occurrence_line,
                "screen": screen_path[0] if screen_path else "",
                "procedure": enclosing_procedure(
                    occurrence_body, int(occurrence_line or 0)
                ),
                "shape": construct_shape(
                    occurrence_statement.text
                    if occurrence_statement
                    else str(finding.get("excerpt") or "")
                ),
            }
        )
    excerpts = excerpts or {}
    texts = texts or {}

    # Pass one: what each finding cites, and which evidence that is.
    prepared: list[dict[str, Any]] = []
    for finding in findings:
        path = str(finding.get("file") or "")
        line = finding.get("line")
        title = str(finding.get("title") or "")
        record = by_path.get(path)
        language = record.language if record else "Unknown"
        category = record.category if record else "unknown"
        exposure = exposure_for(language, category)
        centrality = centrality_for(path, in_degree_map)

        current = scored.get((path, line, title))
        if current is not None:
            severity_value = int(current["severity_value"])
            detector_confidence = float(current["confidence"])
            exposure = int(current["exposure"])
            centrality = int(current["centrality"])
            current_score = float(current["score"])
            method_note = "the compatibility rule that matched this line"
        else:
            risk_ids = finding.get("risk_ids") or []
            risk = risk_by_id.get(risk_ids[0]) if risk_ids else None
            severity = str(
                (risk or {}).get("severity") or finding.get("severity") or "medium"
            )
            severity_value = SEVERITY_VALUE.get(severity.lower(), 3)
            detector_confidence = float((risk or {}).get("confidence") or 0.0)
            current_score = priority_score(
                severity_value, exposure, centrality, detector_confidence
            )
            method_note = "the risk rule that raised this evidence"

        excerpt = str(finding.get("excerpt") or "") or excerpts.get((path, line), "")
        statement = (
            logical_statement(texts.get(path, ""), int(line), language)
            if texts.get(path) and line
            else None
        )

        prepared.append(
            {
                "finding": finding,
                "path": path,
                "line": line,
                "title": title,
                "exposure": exposure,
                "centrality": centrality,
                "severity_value": severity_value,
                "detector_confidence": round(detector_confidence, 2),
                "current_score": current_score,
                "method_note": method_note,
                "excerpt": excerpt,
                "statement": statement,
                "identity": evidence_identity(path, statement, line, excerpt),
            }
        )

    # Pass two: one evidence node per identity, one evaluation per node.
    nodes: dict[str, list[dict[str, Any]]] = {}
    for item in prepared:
        nodes.setdefault(item["identity"], []).append(item)

    rows: list[dict[str, Any]] = []
    evidence_nodes: list[dict[str, Any]] = []
    occurrence_table = OccurrenceTable()
    for position, (identity, members) in enumerate(nodes.items(), start=1):
        node_id = f"E-{position:04d}"
        primary = max(
            members,
            key=lambda item: (
                item["severity_value"],
                item["exposure"] * item["centrality"],
                item["current_score"],
            ),
        )
        estimate_row = estimate(
            occurrence_table=occurrence_table,
            finding=primary["finding"],
            severity_value=primary["severity_value"],
            detector_confidence=primary["detector_confidence"],
            excerpt=primary["excerpt"],
            file=primary["path"],
            line=primary["line"],
            statement=primary["statement"],
            language=(
                by_path[primary["path"]].language
                if primary["path"] in by_path
                else None
            ),
            path=reach_paths.get(primary["path"]),
            observed=(
                _observation_state(
                    trace,
                    primary["path"],
                    primary.get("statement").start
                    if primary.get("statement")
                    else primary.get("line"),
                    primary.get("statement").end
                    if primary.get("statement")
                    else primary.get("line"),
                )
                == OBSERVED_EXECUTION
            ),
            observation_state=_observation_state(
                trace,
                primary["path"],
                primary.get("statement").start
                if primary.get("statement")
                else primary.get("line"),
                primary.get("statement").end
                if primary.get("statement")
                else primary.get("line"),
            ),
            observed_line=primary.get("line"),
            trace_source=(trace.path if trace else ""),
            path_kind=_path_kind(
                reach_paths.get(primary["path"]),
                startup_file,
                {str(screen.get("file") or "") for screen in system.get("screens") or []},
            ),
            structural_sources=sorted(inbound.get(primary["path"], set())),
            occurrences=occurrences_by_title.get(
                primary["title"],
                [
                    {
                        "file": primary["path"],
                        "line": primary["line"],
                        "screen": "",
                        "procedure": "",
                        "shape": "",
                    }
                ],
            ),
            method_note=primary["method_note"],
            graph_files=len(file_list),
            graph_edges=len(dependency_list),
        )

        probability = estimate_row["probability"]
        for item in members:
            item["own_score"] = (
                None
                if probability is None
                else priority_score(
                    item["severity_value"],
                    item["exposure"],
                    item["centrality"],
                    probability,
                )
            )
        node_score = max(
            (item["own_score"] for item in members if item["own_score"] is not None),
            default=None,
        )

        evidence_nodes.append(
            {
                "evidence_id": node_id,
                "file": primary["path"],
                "line": primary["line"],
                "statement": (
                    primary["statement"].describe() if primary["statement"] else ""
                ),
                "probability": probability,
                "claim": estimate_row.get("claim", ""),
                "execution_kind": estimate_row.get("execution_kind", ""),
                "reachability": estimate_row.get("reachability"),
                "execution": estimate_row.get("execution"),
                "confidence": estimate_row["confidence"],
                "finding_ids": [item["finding"]["id"] for item in members],
                "rules": [item["title"] for item in members],
                "node_score": node_score,
                "node_marginal_contribution": node_score,
            }
        )

        for item in members:
            others = [
                other["own_score"]
                for other in members
                if other is not item and other["own_score"] is not None
            ]
            without_this = max(others, default=0.0)
            marginal = (
                None
                if node_score is None
                else round(float(node_score) - float(without_this), 2)
            )
            own_confidence = item["detector_confidence"]
            if probability is None:
                own_change = "unknown"
            elif probability > own_confidence + 1e-9:
                own_change = "rose"
            elif probability < own_confidence - 1e-9:
                own_change = "fell"
            else:
                own_change = "unchanged"
            own_reason = (
                estimate_row["change_reason"]
                if own_change == estimate_row["change"]
                else reason_for(
                    own_change,
                    estimate_row["mechanism"],
                    estimate_row["higher"],
                    estimate_row["lower"],
                    estimate_row["placeholder_note"],
                )
                + f" The detector's confidence in the match for this finding was "
                f"{own_confidence}."
            )

            rows.append(
                {
                    "finding_id": item["finding"]["id"],
                    "title": item["title"],
                    "file": item["path"],
                    "line": item["line"],
                    "severity": item["finding"].get("severity"),
                    "severity_value": item["severity_value"],
                    # The business impact, decided once, by the risk that
                    # aggregates this finding. The review block and the answer
                    # panel both read this row rather than computing it again.
                    "impact": impact_state(
                        risk_by_id.get(
                            (item["finding"].get("risk_ids") or [None])[0]
                        )
                        if item["finding"].get("risk_ids")
                        else None
                    ),
                    "exposure": item["exposure"],
                    "centrality": item["centrality"],
                    "current_score": item["current_score"],
                    "probability": probability,
                    "claim": estimate_row.get("claim", ""),
                    "structure": estimate_row.get("structure", {}),
                    "reachability_established": estimate_row.get(
                        "reachability_established", False
                    ),
                    "reachability": estimate_row.get("reachability"),
                    "execution": estimate_row.get("execution"),
                    "occurrence": estimate_row.get("occurrence", {}),
                    "evidence_classes": estimate_row.get("evidence_classes", []),
                    "execution_kind": estimate_row.get("execution_kind", ""),
                    "observation": estimate_row.get("observation", {}),
                    "execution_weight": estimate_row.get("execution_weight"),
                    "confidence": estimate_row["confidence"],
                    "status": estimate_row["status"],
                    "proposed_score": item["own_score"],
                    "change": own_change,
                    "change_reason": own_reason,
                    "contexts": estimate_row["contexts"],
                    "contexts_ref": estimate_row.get("contexts_ref", ""),
                    "context_count": estimate_row["context_count"],
                    "further_contexts": estimate_row["further_contexts"],
                    "context_partition": estimate_row["context_partition"],
                    "independence_score": estimate_row["independence_score"],
                    "support_factors": estimate_row["support_factors"],
                    "basis": estimate_row["basis"],
                    "evidence_id": node_id,
                    "evidence_role": (
                        "primary" if item is primary else "derived"
                    ),
                    "derived_from": (
                        ""
                        if item is primary
                        else primary["finding"]["id"]
                    ),
                    "evidence_rules": [other["title"] for other in members],
                    "node_score": node_score,
                    "marginal_contribution": marginal,
                }
            )

    counts = Counter(row["change"] for row in rows)
    summary = {
        "findings": len(rows),
        "unchanged": counts.get("unchanged", 0),
        "rose": counts.get("rose", 0),
        "fell": counts.get("fell", 0),
        "could_not_estimate": counts.get("unknown", 0),
        "severity_changed": 0,
        "bands_changed": 0,
        "evidence_nodes": len(evidence_nodes),
        "findings_on_shared_evidence": sum(
            1 for row in rows if row["evidence_role"] == "derived"
        ),
        "total_proposed_score": round(
            sum(
                float(node["node_score"])
                for node in evidence_nodes
                if node["node_score"] is not None
            ),
            2,
        ),
        "total_if_each_finding_counted_separately": round(
            sum(
                float(row["proposed_score"])
                for row in rows
                if row["proposed_score"] is not None
            ),
            2,
        ),
    }

    def _example(change: str) -> dict[str, Any] | None:
        candidates = [row for row in rows if row["change"] == change]
        if not candidates:
            return None
        if change == "unknown":
            return candidates[0]
        return max(
            candidates,
            key=lambda row: abs(
                float(row["proposed_score"] or 0) - float(row["current_score"])
            ),
        )

    examples = {
        "rose": _example("rose"),
        "fell": _example("fell"),
        "unknown": _example("unknown"),
        "unchanged": _example("unchanged"),
    }

    return {
        "method": METHOD,
        "summary": summary,
        "items": rows,
        "occurrence_table": occurrence_table.rows(),
        "evidence_nodes": evidence_nodes,
        "examples": examples,
    }


def view_without(view: Mapping[str, Any], finding_id: str) -> dict[str, Any]:
    """The same table with one finding removed.

    The probability of an evidence node is a function of the evidence, not of how
    many findings cite it, so removing a finding leaves the other findings on the
    same node exactly as they were. Only the node's score and the remaining
    marginals can change.
    """

    # Copy each row: this helper must never change the view it was handed, or a
    # caller comparing before and after would be reading its own edit.
    rows = [
        dict(row) for row in view.get("items") or [] if row["finding_id"] != finding_id
    ]
    removed = [
        row for row in view.get("items") or [] if row["finding_id"] == finding_id
    ]
    if not removed:
        return {"items": rows, "evidence_nodes": view.get("evidence_nodes") or []}

    evidence_id = removed[0]["evidence_id"]
    node_rows = [row for row in rows if row["evidence_id"] == evidence_id]
    node_score = max(
        (float(row["proposed_score"]) for row in node_rows if row["proposed_score"]),
        default=None,
    )
    for row in node_rows:
        others = [
            float(other["proposed_score"] or 0.0)
            for other in node_rows
            if other["finding_id"] != row["finding_id"]
        ]
        row["node_score"] = node_score
        row["marginal_contribution"] = (
            None
            if node_score is None
            else round(node_score - max(others, default=0.0), 2)
        )

    nodes = [
        dict(node, node_score=node_score, finding_ids=[
            item for item in node["finding_ids"] if item != finding_id
        ])
        if node["evidence_id"] == evidence_id
        else node
        for node in view.get("evidence_nodes") or []
    ]
    total = round(
        sum(float(node["node_score"]) for node in nodes if node["node_score"] is not None),
        2,
    )
    return {"items": rows, "evidence_nodes": nodes, "total": total}
