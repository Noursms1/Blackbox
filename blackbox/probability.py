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

import re
from typing import Any, Iterable, Mapping

from blackbox.scoring import centrality_for, exposure_for, priority_score
from blackbox.statements import Statement, enclosing_procedure, logical_statement

METHOD = (
    "Each finding keeps the score it has today (severity x exposure x centrality "
    "x the detector's confidence). The proposed score applies the same severity, "
    "exposure and centrality with an estimated probability in place of the "
    "detector's confidence. Severity is never changed here, probability never "
    "enters a priority band, and a finding whose evidence is not available gets "
    "no estimate at all rather than a low one."
)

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


# The scale leaves room for every signal to show: no single signal can reach the
# ceiling, and only the strongest combination of independent evidence does.
BASE = 0.45
WEIGHT_CONSTRUCT = 0.30
WEIGHT_FORMAT = 0.20
WEIGHT_REACHABLE = 0.12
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


def estimate(
    *,
    finding: Mapping[str, Any],
    severity_value: int,
    detector_confidence: float,
    excerpt: str,
    file: str,
    line: Any,
    statement: Statement | None,
    path: list[str] | None,
    occurrences: list[dict[str, Any]],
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
            "contexts": [],
            "context_count": 0,
            "further_contexts": 0,
            "context_partition": [],
            "independence_score": 0.0,
            "support_factors": [],
        }

    total = BASE
    basis: list[str] = []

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
    basis.append(
        f"statement at {file} {span}: {statement_text.strip()[:220]!r} - "
        + "; ".join(signals["notes"])
        + f"; {construct_note}"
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

    if path:
        total += WEIGHT_REACHABLE
        basis.append(
            "execution path: " + " -> ".join(path) + " (dependency edges)"
        )
    else:
        basis.append(
            f"reachability: no path to {file} was found in the analysed dependency "
            f"graph ({graph_files} files, {graph_edges} edges, built from "
            f"{GRAPH_SOURCES}). That graph does not represent {GRAPH_LIMITS}. "
            "Reachability is unproven, not disproved"
        )

    occurrence_count = len(occurrences)
    contexts: dict[tuple[str, str, str], list[str]] = {}
    for item in occurrences:
        key = (
            str(item.get("screen") or ""),
            str(item.get("procedure") or ""),
            str(item.get("shape") or ""),
        )
        contexts.setdefault(key, []).append(f"{item.get('file')}:{item.get('line')}")
    distinct_contexts = len(contexts)

    # The cited occurrence's own context is already priced by the path signal:
    # the path weight says the file is reachable, and that reachability is what
    # puts the cited occurrence in its context. Only contexts beyond the cited
    # one are independent evidence, so the same edge is never counted twice.
    further_contexts = max(0, distinct_contexts - 1)
    if further_contexts >= 2:
        recurrence_weight = WEIGHT_REPEAT_MANY
    elif further_contexts == 1:
        recurrence_weight = WEIGHT_REPEAT
    else:
        recurrence_weight = WEIGHT_REPEAT_SAME_CONTEXT
    total += recurrence_weight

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
            + (
                "Differs: " + ", ".join(differed) + ". "
                if differed
                else ""
            )
            + (
                "Does not differ: " + ", ".join(shared) + ", so the repeats are "
                "not independent evidence. "
                if shared
                else ""
            )
            + f"Weight {_signed(recurrence_weight)} "
            + (
                "(one context, so repetition adds nothing)"
                if recurrence_weight == 0.0
                else "(independent contexts, so it is systemic)"
            )
        )
    else:
        basis.append("recurrence: this is the only occurrence in the project")

    if signals["placeholder"]:
        total += WEIGHT_PLACEHOLDER
        basis.append(
            f"value at {location} reads as a placeholder rather than a live secret"
        )

    probability = round(min(CEILING, max(FLOOR, total)), 2)
    deltas: list[float] = [BASE]
    deltas.append(
        WEIGHT_CONSTRUCT
        if signals["direct"]
        else (WEIGHT_FORMAT if signals["format"] else 0.0)
    )
    deltas.append(WEIGHT_REACHABLE if path else 0.0)
    deltas.append(recurrence_weight)
    if signals["placeholder"]:
        deltas.append(WEIGHT_PLACEHOLDER)
    basis.append(
        "working: "
        + " ".join(_signed(delta) for delta in deltas)
        + f" = {total:.2f}"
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
        + ("" if path else " (reachability unproven, so that factor is absent)")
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
    if path:
        strong.append("it sits on an execution path from a screen (" + " -> ".join(path) + ")")
    if distinct_contexts > 1:
        strong.append(
            f"the same construction appears in {distinct_contexts} independent "
            f"contexts"
        )

    missing: list[str] = []
    if not signals["direct"]:
        missing.append(
            "the cited line does not show the problem itself"
            + (" (it is the file's own format declaration)" if signals["format"] else "")
        )
    if not path:
        missing.append(
            "reachability is unproven because the analysed graph found no path to "
            "the file"
        )
    if occurrence_count == 1:
        missing.append("the pattern appears only once")
    elif distinct_contexts == 1:
        missing.append(
            f"all {occurrence_count} occurrences share one context, so repetition "
            "is not independent evidence"
        )

    if signals["direct"] and path:
        higher = "a request that reaches the operation with no validation step in between"
        lower = "a validation or parameterisation step the analysis did not read"
    elif signals["direct"]:
        higher = "a dependency edge that puts this file on a path from a screen"
        lower = "evidence that the file is dead code"
    elif path:
        higher = "a cited line that shows the call itself, with the data it receives"
        lower = "evidence that the reachable code never uses this line"
    else:
        higher = "a dependency edge that puts the file on a path from a screen"
        lower = "evidence that the file is not deployed at all"

    placeholder_note = (
        ", and the value reads as a placeholder, which points to a sample rather "
        "than a live credential"
        if signals["placeholder"]
        else ""
    )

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
            "The score did not move because the path that causes the risk did not "
            "change and the evidence is what the detector already assumed: "
            + "; ".join(strong or missing)
            + ". No new evidence would justify reclassifying it."
        )

    return {
        "probability": probability,
        "confidence": confidence,
        "status": "estimated",
        "basis": basis,
        "change": change,
        "change_reason": reason,
        "contexts": [
            {
                "screen": key[0],
                "procedure": key[1],
                "shape": key[2],
                "occurrences": places,
            }
            for key, places in contexts.items()
        ],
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
    occurrences_by_title: dict[str, list[dict[str, Any]]] = {}
    for finding in findings:
        occurrence_file = str(finding.get("file") or "")
        occurrence_line = finding.get("line")
        screen_path = reach_paths.get(occurrence_file)
        occurrence_body = texts.get(occurrence_file, "")
        occurrence_statement = (
            logical_statement(occurrence_body, int(occurrence_line))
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

    rows: list[dict[str, Any]] = []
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
            severity = str((risk or {}).get("severity") or finding.get("severity") or "medium")
            severity_value = SEVERITY_VALUE.get(severity.lower(), 3)
            detector_confidence = float((risk or {}).get("confidence") or 0.0)
            current_score = priority_score(
                severity_value, exposure, centrality, detector_confidence
            )
            method_note = "the risk rule that raised this evidence"

        excerpt = str(finding.get("excerpt") or "") or excerpts.get((path, line), "")
        statement = (
            logical_statement(texts.get(path, ""), int(line))
            if texts.get(path) and line
            else None
        )

        estimate_row = estimate(
            finding=finding,
            severity_value=severity_value,
            detector_confidence=round(detector_confidence, 2),
            excerpt=excerpt,
            file=path,
            line=line,
            statement=statement,
            path=reach_paths.get(path),
            occurrences=occurrences_by_title.get(
                title,
                [{"file": path, "line": line, "screen": "", "procedure": "", "shape": ""}],
            ),
            method_note=method_note,
            graph_files=len(file_list),
            graph_edges=len(dependency_list),
        )

        if estimate_row["probability"] is None:
            proposed_score = None
        else:
            proposed_score = priority_score(
                severity_value, exposure, centrality, estimate_row["probability"]
            )

        rows.append(
            {
                "finding_id": finding["id"],
                "title": title,
                "file": path,
                "line": line,
                "severity": finding.get("severity"),
                "severity_value": severity_value,
                "exposure": exposure,
                "centrality": centrality,
                "current_score": current_score,
                "probability": estimate_row["probability"],
                "confidence": estimate_row["confidence"],
                "status": estimate_row["status"],
                "proposed_score": proposed_score,
                "change": estimate_row["change"],
                "change_reason": estimate_row["change_reason"],
                "contexts": estimate_row["contexts"],
                "context_count": estimate_row["context_count"],
                "further_contexts": estimate_row["further_contexts"],
                "context_partition": estimate_row["context_partition"],
                "independence_score": estimate_row["independence_score"],
                "support_factors": estimate_row["support_factors"],
                "basis": estimate_row["basis"],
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

    return {"method": METHOD, "summary": summary, "items": rows, "examples": examples}
