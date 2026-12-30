"""A reviewer's perspective is an input the judge loads, never a conclusion it prints.

A verdict is read by somebody, and who reads it decides what has to be asked
before it is worth reading at all. A sceptical security reviewer asks where a
value that came from outside the process reaches a statement. The maintainer of
a legacy VB6 tree asks what will not run on the machine the application is
installed on. A compliance reviewer asks what the tree holds that has to be
declared. Those are different questions about the same code, and none of them is
a different reading of it.

So a perspective is a record of questions, not a record of answers. It carries
the mental models that decide what is looked for, the heuristics that decide
what is asked first, what it refuses to accept as an answer, and the boundaries
of what the distillation cannot do. What it may never carry is a conclusion: a
sentence that asserts something about the client's tree.

The rule this module exists to hold is one sentence, and it is code rather than
a document:

    A perspective may shape what the judge looks for and how it asks. It may
    never assert a fact the run does not hold. A conclusion that would be
    printed with no line behind it is withheld, and the run records a refusal
    naming the perspective, the question, and the evidence that was missing.

Three locks hold it, and each one closes a way the rule could be satisfied on
paper while being broken in the sentence:

- a conclusion is allowed only beside the rows the record names as the fact it
  rests on (`rests_on`), never beside a row that merely shares a signal with the
  question. A record that concludes without naming what it rests on does not
  load, and a record whose named rows are absent from the run is refused. This
  is the lock that stops a citation being decorative: the reader is shown the
  line that says what the sentence says, not a line near it.
- `review` withholds the conclusion and records the refusal, with what was
  missing in the reader's terms, so a confidently-worded verdict with nothing
  under it never reaches the report;
- `check` is the invariant over the finished section: a conclusion or an
  answered panel without a source that resolves to a file and a line is
  refused, a question that both refused and concluded is refused, and a refusal
  that does not say what was missing is refused. `check` runs inside `review`,
  so a caller cannot produce a section that skips it.

The locks are formal, and the limit belongs beside them rather than in a
footnote. The field check is a check on names: it refuses `verdict`,
`conclusion`, `claim`, `finding` and `answer`, and it does not read the wording
of a question. A question can carry a judgement inside its own phrasing without
any of those fields - "does this tree leak credentials?" presupposes one - and
`rests_on` binds only the questions that declare `concludes`. What the locks buy
is that leaking a judgement takes a deliberate shape and that shape is visible;
they do not make a perspective incapable of leaking one.

What this layer does not do, stated because a reader will ask: it does not
decide anything. It adds questions to the run and refuses to let a perspective
answer one of them itself. Every conclusion it emits is a sentence the record
supplied, printed only beside the rows of this run that the record named as its
support; a question the run cannot answer says so and cites nothing, and a
question the record would have concluded says why it was withheld.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterator, Mapping, Sequence

from blackbox.answer import source_rows
from blackbox.limits import value_of

RECORD_SCHEMA = "blackbox.perspective.v1"
SECTION_SCHEMA = "blackbox.perspective_review.v1"

METHOD = (
    "A perspective record is a set of questions. Each question names the signals "
    "that make it apply to a run, optionally a selector for the rows that answer "
    "it, and - when the record would conclude something - the selector for the "
    "rows the conclusion rests on. The engine asks the questions whose signals "
    "this run records, cites the rows that carry a file and a line, and prints a "
    "conclusion only beside the rows the record named as its support. A question "
    "the run records the signal for but cannot locate the named rows for is "
    "answered 'not answered' when it asserts nothing, and refused - with the "
    "conclusion withheld and the missing evidence named - when it would have "
    "concluded."
)

# What a signal may be about. A signal is `kind:value` and it is read against
# this run: the languages the inventory recorded, the stacks those languages
# make up, the categories and severities the findings carry. A kind that is not
# here is refused when the record is loaded, so a record cannot invent a fact
# about a run that nothing measures.
SIGNAL_KINDS: tuple[str, ...] = ("language", "stack", "category", "severity")

# A stack is a label over the language names the inventory recorded, matched by
# substring. It is a shorthand for a set of languages and nothing more: it is
# not a reading of the code, and a language the inventory did not name is not in
# any stack.
STACKS: dict[str, tuple[str, ...]] = {
    "vb6": ("Visual Basic 6",),
    "plsql": ("PL/SQL",),
    "cobol": ("COBOL",),
    "delphi": ("Delphi", "Object Pascal"),
    "classic-asp": ("Classic ASP",),
    "csharp": ("C#",),
    "java": ("Java",),
}

# The report sections a selector may read rows from. Only sections that carry a
# file and a line per row are here: a question about a count of something has no
# line to point at, and this layer has nothing to add to it.
SECTIONS: tuple[str, ...] = ("findings", "risks")

# A field on a record that would make it assert something about the tree. A
# perspective shapes the question; the answer is the judge's, and it needs a
# line. These are refused at load with the reason named, rather than ignored, so
# a record cannot carry a conclusion the engine quietly drops.
ASSERTION_FIELDS: tuple[str, ...] = (
    "verdict",
    "verdicts",
    "conclusion",
    "conclusions",
    "assertion",
    "assertions",
    "claim",
    "claims",
    "finding",
    "findings",
    "answer",
    "answers",
)

REQUIRED_FIELDS: tuple[str, ...] = (
    "schema",
    "id",
    "title",
    "summary",
    "distilled_from",
    "mental_models",
    "heuristics",
    "refuses_to_accept",
    "questions",
    "boundaries",
    "owner",
    "review_by",
)


class PerspectiveRecordError(ValueError):
    """A perspective record the engine will not load, and why."""


class ConclusionWithoutEvidence(RuntimeError):
    """A perspective conclusion was printed with no line behind it."""


def _is_id(value: object) -> bool:
    text = str(value or "")
    return (
        bool(text)
        and not text.startswith("-")
        and not text.endswith("-")
        and all(
            character.islower() or character.isdigit() or character == "-"
            for character in text
        )
    )


def _signal_problem(signal: object) -> str | None:
    text = str(signal or "")
    kind, separator, value = text.partition(":")
    if not separator or not value:
        return f"signal {text!r} is not written as kind:value"
    if kind not in SIGNAL_KINDS:
        return (
            f"signal {text!r} names kind {kind!r}, which is not one of "
            f"{', '.join(SIGNAL_KINDS)}; a signal is a fact this run measures"
        )
    if kind == "stack" and value not in STACKS:
        return (
            f"signal {text!r} names stack {value!r}, which is not one of "
            f"{', '.join(sorted(STACKS))}"
        )
    return None


def _selector_problems(selector: object, where: str) -> list[str]:
    if not isinstance(selector, Mapping):
        return [f"{where}': not an object"]
    problems: list[str] = []
    sections = selector.get("sections")
    if not isinstance(sections, list) or not sections:
        problems.append(f"{where}.sections': missing")
    else:
        for section in sections:
            if section not in SECTIONS:
                problems.append(
                    f"{where}.sections': {section!r} is not one of "
                    f"{', '.join(SECTIONS)}"
                )
    for signal in selector.get("match") or []:
        problem = _signal_problem(signal)
        if problem:
            problems.append(f"{where}.match': {problem}")
    titles = selector.get("title_contains")
    if titles is not None:
        if not isinstance(titles, list) or not titles:
            problems.append(f"{where}.title_contains': empty; drop it or name a phrase")
        else:
            for title in titles:
                if not str(title).strip():
                    problems.append(f"{where}.title_contains': an empty phrase matches every row")
    mode = selector.get("match_mode", "all")
    if mode not in ("all", "any"):
        problems.append(f"{where}.match_mode': {mode!r} is not all or any")
    return problems


def validate(record: Mapping[str, Any], source: str = "record") -> list[str]:
    """Every problem with a record, named by the field it is in.

    The list is returned rather than raised so a caller can show a reader all of
    them at once; `load` raises with the list joined.
    """

    problems: list[str] = []

    for field in ASSERTION_FIELDS:
        if field in record:
            problems.append(
                f"{field!r}: a perspective may shape what is looked for; it may not "
                "carry a conclusion, and a sentence that asserts something about "
                "the tree is the judge's to state with a line behind it"
            )

    for field in REQUIRED_FIELDS:
        if field not in record:
            problems.append(f"{field!r}: missing")

    if record.get("schema") not in (None, RECORD_SCHEMA):
        problems.append(f"'schema': {record.get('schema')!r} is not {RECORD_SCHEMA!r}")
    if "id" in record and not _is_id(record.get("id")):
        problems.append(
            f"'id': {record.get('id')!r} is not lowercase letters, digits and hyphens"
        )

    provenance = record.get("distilled_from")
    if provenance is not None:
        if not isinstance(provenance, Mapping):
            problems.append("'distilled_from': not an object")
        else:
            for field in ("source", "date", "note"):
                if not provenance.get(field):
                    problems.append(f"'distilled_from.{field}': missing")

    for field in ("mental_models", "heuristics", "refuses_to_accept", "boundaries"):
        value = record.get(field)
        if value is not None and (not isinstance(value, list) or not value):
            problems.append(
                f"{field!r}: must be a non-empty list; a perspective with no "
                f"{field.replace('_', ' ')} asks a question it cannot justify"
            )

    for index, model in enumerate(record.get("mental_models") or []):
        if isinstance(model, Mapping):
            for field in ("name", "model", "asks"):
                if not model.get(field):
                    problems.append(f"'mental_models[{index}].{field}': missing")
        elif not str(model).strip():
            problems.append(f"'mental_models[{index}]': empty")

    for index, heuristic in enumerate(record.get("heuristics") or []):
        if isinstance(heuristic, Mapping):
            for field in ("id", "when", "then"):
                if not heuristic.get(field):
                    problems.append(f"'heuristics[{index}].{field}': missing")
        elif not str(heuristic).strip():
            problems.append(f"'heuristics[{index}]': empty")

    questions = record.get("questions")
    if isinstance(questions, list):
        if not questions:
            problems.append(
                "'questions': empty; a perspective with no question asks nothing"
            )
        seen: set[str] = set()
        for index, question in enumerate(questions):
            where = f"'questions[{index}]"
            if not isinstance(question, Mapping):
                problems.append(f"{where}': not an object")
                continue
            for field in ("id", "ask", "when"):
                if not question.get(field):
                    problems.append(f"{where}.{field}': missing")
            question_id = str(question.get("id") or "")
            if question_id:
                if not _is_id(question_id):
                    problems.append(f"{where}.id': {question_id!r} is not a slug")
                if question_id in seen:
                    problems.append(f"{where}.id': {question_id!r} is used twice")
                seen.add(question_id)
            when = question.get("when")
            if isinstance(when, list):
                if not when:
                    problems.append(
                        f"{where}.when': empty; a question that always applies is not "
                        "a perspective"
                    )
                for signal in when:
                    problem = _signal_problem(signal)
                    if problem:
                        problems.append(f"{where}.when': {problem}")
            elif when is not None:
                problems.append(f"{where}.when': not a list")

            rows = question.get("rows")
            if rows is not None:
                problems.extend(_selector_problems(rows, f"{where}.rows"))
            rests_on = question.get("rests_on")
            concludes = question.get("concludes")
            if rests_on is not None:
                problems.extend(_selector_problems(rests_on, f"{where}.rests_on"))
            if concludes is not None and not str(concludes).strip():
                problems.append(f"{where}.concludes': empty")
            if concludes is not None and rests_on is None:
                problems.append(
                    f"{where}.concludes': a conclusion must name the rows it rests on "
                    "in 'rests_on'; a sentence with no selector behind it is the "
                    "conclusion this layer exists to refuse"
                )
            if rests_on is not None and concludes is None:
                problems.append(
                    f"{where}.rests_on': a selector with no 'concludes' says what a "
                    "sentence would rest on and there is no sentence"
                )
    elif questions is not None:
        problems.append("'questions': not a list")

    return [f"{source}: {problem}" for problem in problems]


def load(path: Path | str) -> list[dict[str, Any]]:
    """Every record in a file or a directory of records, ordered by id.

    A record that does not validate stops the load: a perspective the engine
    half-understands is a perspective whose questions would be asked in a shape
    nobody wrote.
    """

    location = Path(path)
    if location.is_dir():
        files = sorted(location.glob("*.json"))
    elif location.is_file():
        files = [location]
    else:
        raise PerspectiveRecordError(f"{location}: no such file or directory")

    records: list[dict[str, Any]] = []
    seen: dict[str, str] = {}
    for file in files:
        try:
            record = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise PerspectiveRecordError(
                f"{file}: {type(error).__name__}: {error}"
            ) from error
        if not isinstance(record, Mapping):
            raise PerspectiveRecordError(f"{file}: the record is not an object")
        problems = validate(record, source=str(file))
        if problems:
            raise PerspectiveRecordError("; ".join(problems))
        identifier = str(record["id"])
        if identifier in seen:
            raise PerspectiveRecordError(
                f"{file}: id {identifier!r} is already used by {seen[identifier]}; two "
                "records with one id make a question's provenance unreadable"
            )
        seen[identifier] = str(file)
        records.append(dict(record))

    records.sort(key=lambda item: str(item["id"]))
    return records


def context_of(report: Mapping[str, Any]) -> dict[str, Any]:
    """The facts about this run a signal is read against, each from the report.

    A stack is derived from the language names the inventory recorded. It is a
    label over those names and nothing else: nothing here reads the code again
    to decide what a tree is.
    """

    summary = report.get("summary") or {}
    languages = sorted({str(name) for name in (summary.get("languages") or {})})
    files = {
        str(row.get("path")): str(row.get("language") or "")
        for row in report.get("files") or []
    }
    findings = report.get("findings") or []
    risks = report.get("risks") or []
    categories = sorted(
        {str(item.get("category")) for item in findings if item.get("category")}
    )
    severities = sorted(
        {str(item.get("severity")) for item in findings if item.get("severity")}
        | {str(item.get("severity")) for item in risks if item.get("severity")}
    )
    stacks = [
        name
        for name in sorted(STACKS)
        if any(needle in language for language in languages for needle in STACKS[name])
    ]
    return {
        "languages": languages,
        "stacks": stacks,
        "categories": categories,
        "severities": severities,
        "files": files,
    }


def _signal_matches(signal: str, context: Mapping[str, Any]) -> bool:
    kind, _, value = str(signal).partition(":")
    if kind == "language":
        return value in context["languages"]
    if kind == "stack":
        return value in context["stacks"]
    if kind == "category":
        return value in context["categories"]
    if kind == "severity":
        return value in context["severities"]
    return False


def _row_matches(signal: str, row: Mapping[str, Any], context: Mapping[str, Any]) -> bool:
    kind, _, value = str(signal).partition(":")
    language = context["files"].get(str(row.get("file") or "")) or ""
    if kind == "language":
        return language == value
    if kind == "stack":
        return any(needle in language for needle in STACKS.get(value, ()))
    if kind == "category":
        return str(row.get("category") or "") == value
    if kind == "severity":
        return str(row.get("severity") or "") == value
    return False


def _finding_rows(report: Mapping[str, Any]) -> Iterator[dict[str, Any]]:
    for finding in report.get("findings") or []:
        yield {
            "section": "findings",
            "id": finding.get("id"),
            "title": finding.get("title"),
            "file": finding.get("file"),
            "line": finding.get("line"),
            "category": finding.get("category"),
            "severity": finding.get("severity"),
            "excerpt": finding.get("excerpt"),
        }


def _risk_rows(report: Mapping[str, Any]) -> Iterator[dict[str, Any]]:
    for risk in report.get("risks") or []:
        for item in risk.get("evidence") or []:
            yield {
                "section": "risks",
                "id": risk.get("id"),
                "title": item.get("title") or risk.get("title"),
                "file": item.get("file"),
                "line": item.get("line"),
                "category": None,
                "severity": risk.get("severity"),
                "excerpt": item.get("excerpt"),
            }


def _located(row: Mapping[str, Any]) -> bool:
    return bool(row.get("file")) and row.get("line") not in (None, "")


def _select(
    report: Mapping[str, Any],
    context: Mapping[str, Any],
    selector: Mapping[str, Any],
) -> tuple[int, list[dict[str, Any]]]:
    """The rows a selector matches, and the ones of them that locate a line.

    Both numbers are returned because they are different facts: a selector can
    match three rows and none of them can be cited, and that is the case the
    refusal exists for.
    """

    sections = set(selector.get("sections") or ())
    signals = list(selector.get("match") or ())
    titles = [str(phrase) for phrase in selector.get("title_contains") or ()]
    mode = selector.get("match_mode", "all")

    matched: list[dict[str, Any]] = []
    for row in (*_finding_rows(report), *_risk_rows(report)):
        if row["section"] not in sections:
            continue
        if signals:
            hits = [_row_matches(signal, row, context) for signal in signals]
            if not (all(hits) if mode == "all" else any(hits)):
                continue
        if titles:
            title = str(row.get("title") or "")
            if not all(phrase.lower() in title.lower() for phrase in titles):
                continue
        matched.append(row)
    return len(matched), [row for row in matched if _located(row)]


def _numbers(
    rows: Sequence[Mapping[str, Any]],
    by_location: Mapping[tuple[str, Any], int],
    bound: int,
    seen: list[int] | None = None,
) -> list[int]:
    numbers = seen if seen is not None else []
    for row in rows:
        number = by_location.get((str(row["file"]), row["line"]))
        if number is None or number in numbers:
            continue
        numbers.append(number)
        if len(numbers) >= bound:
            break
    return numbers


def _evidence_sentence(rows: Sequence[Mapping[str, Any]]) -> str:
    first = rows[0]
    sentence = f"{first.get('title') or 'a row'} at {first['file']}:{first['line']}"
    if len(rows) > 1:
        sentence += f", and {len(rows) - 1} more at the sources cited"
    return sentence


def _missing(
    selector: Mapping[str, Any],
    matched: int,
    located: int,
    because: Sequence[str],
    name: str,
) -> dict[str, Any]:
    """What was missing, in the terms a reader needs to close it.

    The counts are separate on purpose: "no row matched" and "three rows matched
    and none of them carries a line" are different gaps, and only the second one
    is a defect in what the run recorded.
    """

    terms = [str(signal) for signal in selector.get("match") or ()]
    terms += [
        f"a title containing {str(phrase)!r}"
        for phrase in selector.get("title_contains") or ()
    ]
    what = (
        "a row in "
        + (", ".join(str(section) for section in selector.get("sections") or ()) or "no section")
        + " that carries a file and a line"
        + (" and matches " + " and ".join(terms) if terms else "")
    )
    return {
        "what": what,
        "selector": name,
        "sections_searched": list(selector.get("sections") or ()),
        "match": list(selector.get("match") or ()),
        "title_contains": list(selector.get("title_contains") or ()),
        "rows_matched": matched,
        "rows_with_a_location": located,
        "asked_because": list(because),
    }


def review(
    report: Mapping[str, Any],
    records: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """The perspective section of a report: who was asked, what was cited, what was refused."""

    context = context_of(report)
    sources = source_rows(report)
    by_location = {(str(row["file"]), row["line"]): row["number"] for row in sources}
    bound = value_of("perspective_sources")
    coverage = report.get("coverage") or {}
    contract = coverage.get("input_contract") or {}
    refused_run = report.get("refused") or []

    perspectives: list[dict[str, Any]] = []
    panels: list[dict[str, Any]] = []
    conclusions: list[dict[str, Any]] = []
    refusals: list[dict[str, Any]] = []

    for record in records:
        identifier = str(record["id"])
        asked_any = False
        questions: list[dict[str, Any]] = []

        for question in record.get("questions") or []:
            question_id = str(question["id"])
            because = [
                signal
                for signal in question.get("when") or ()
                if _signal_matches(signal, context)
            ]
            if not because:
                questions.append(
                    {
                        "id": question_id,
                        "ask": question["ask"],
                        "state": "not asked",
                        "reason": (
                            "this run records none of the signals it asks for: "
                            + ", ".join(
                                str(signal) for signal in question.get("when") or ()
                            )
                        ),
                    }
                )
                continue
            asked_any = True

            if refused_run:
                questions.append(
                    {
                        "id": question_id,
                        "ask": question["ask"],
                        "state": "not answered",
                        "because": because,
                        "reason": (
                            "the run was refused at a run budget, so nothing was "
                            "concluded about this tree"
                        ),
                    }
                )
                continue

            rows_selector = question.get("rows")
            rests_selector = question.get("rests_on")
            concludes = question.get("concludes")

            rows_matched, rows_located = (
                _select(report, context, rows_selector) if rows_selector else (0, [])
            )
            rests_matched, rests_located = (
                _select(report, context, rests_selector) if rests_selector else (0, [])
            )

            if concludes:
                numbers = _numbers(rests_located, by_location, bound)
                if not numbers:
                    missing = _missing(
                        rests_selector or {}, rests_matched, len(rests_located),
                        because, "rests_on",
                    )
                    refusals.append(
                        {
                            "refused": True,
                            "perspective": identifier,
                            "question": question_id,
                            "ask": question["ask"],
                            "would_have_concluded": concludes,
                            "missing": missing,
                            "reason": (
                                "the record would conclude this and the rows it names "
                                "as the fact it rests on are not in this run, so the "
                                "conclusion is withheld and what is missing is named "
                                "here"
                            ),
                        }
                    )
                    questions.append(
                        {
                            "id": question_id,
                            "ask": question["ask"],
                            "state": "refused",
                            "because": because,
                            "reason": (
                                "the record would have concluded this question and the "
                                "rows it names as its support are not in this run"
                            ),
                        }
                    )
                    continue

                _numbers(rows_located, by_location, bound, numbers)
                evidence = _evidence_sentence(rests_located)
                questions.append(
                    {
                        "id": question_id,
                        "ask": question["ask"],
                        "state": "answered",
                        "because": because,
                        "sources": list(numbers),
                    }
                )
                panels.append(
                    {
                        "perspective": identifier,
                        "question": question_id,
                        "ask": question["ask"],
                        "state": "answered",
                        "answer": f"{concludes} Evidence: {evidence}.",
                        "sources": list(numbers),
                    }
                )
                conclusions.append(
                    {
                        "perspective": identifier,
                        "question": question_id,
                        "statement": concludes,
                        "rests_on": evidence,
                        "sources": _numbers(rests_located, by_location, bound),
                        "because": because,
                    }
                )
                continue

            if rows_selector is None:
                # A question with no selector is asked of the reader, not of the
                # run: the record is saying what a reader of this report should
                # check. It asserts nothing and cites nothing.
                questions.append(
                    {
                        "id": question_id,
                        "ask": question["ask"],
                        "state": "not answered",
                        "because": because,
                        "reason": (
                            "the record asks this of the reader: it names no row of "
                            "this run that would answer it, and this layer does not "
                            "answer a question with a sentence"
                        ),
                    }
                )
                continue

            numbers = _numbers(rows_located, by_location, bound)
            if not numbers:
                questions.append(
                    {
                        "id": question_id,
                        "ask": question["ask"],
                        "state": "not answered",
                        "because": because,
                        "reason": (
                            f"{rows_matched} row(s) matched the selector this question "
                            "names and none of them carries a file and a line, so the "
                            "question is asked and not answered"
                        ),
                    }
                )
                continue

            evidence = _evidence_sentence(rows_located)
            questions.append(
                {
                    "id": question_id,
                    "ask": question["ask"],
                    "state": "answered",
                    "because": because,
                    "sources": list(numbers),
                }
            )
            panels.append(
                {
                    "perspective": identifier,
                    "question": question_id,
                    "ask": question["ask"],
                    "state": "answered",
                    "answer": (
                        f"The selector this question names matches {len(rows_located)} "
                        f"row(s) in this run: {evidence}."
                    ),
                    "sources": list(numbers),
                }
            )

        perspectives.append(
            {
                "id": identifier,
                "title": record.get("title"),
                "state": "invoked" if asked_any else "not invoked",
                "reason": (
                    ""
                    if asked_any
                    else (
                        "this run records none of the signals its questions ask for: "
                        + ", ".join(
                            sorted(
                                {
                                    str(signal)
                                    for question in record.get("questions") or ()
                                    for signal in question.get("when") or ()
                                }
                            )
                        )
                        + "; it records languages "
                        + ", ".join(context["languages"])
                        + ", categories "
                        + (", ".join(context["categories"]) or "none")
                    )
                ),
                "questions": questions,
            }
        )

    section = {
        "schema": SECTION_SCHEMA,
        "method": METHOD,
        "tree": {
            "subject_hash": contract.get("subject_hash"),
            "schema_version": contract.get("schema_version"),
            "head": contract.get("head"),
            "boundary": contract.get("boundary"),
        },
        "perspectives": perspectives,
        "panels": panels,
        "conclusions": conclusions,
        "refusals": refusals,
        "sources": sources,
        "limits": [
            "A perspective shapes the questions and nothing else. Every conclusion "
            "here is a sentence the record supplied, printed beside the rows the "
            "record named as its support; the judgement is the report's, and this "
            "section neither adds a finding nor changes one.",
            "A question is asked only when this run records one of its signals. A "
            "record whose signals this run does not record is listed as not invoked "
            "with the signals it wanted, so a silent perspective is visible rather "
            "than absent.",
            "A signal is a fact about the inventory: the languages recorded, the "
            "stacks those names make up, the categories and severities of the "
            "findings. Nothing here reads the code to decide what a tree is, so a "
            "stack label is a label over language names.",
            "A row locates a line or it does not. A question whose selector matched "
            "rows and none of which carries a file and a line is 'not answered' when "
            "the record asserts nothing, and refused - conclusion withheld, missing "
            "evidence named - when the record would have concluded.",
            "A question with no selector is a question for the reader: the record is "
            "saying what a reader of this report should check, and it is printed as "
            "not answered because this layer does not answer a question with a "
            "sentence.",
            "A refusal here is a refusal to print a perspective's conclusion. It is "
            "not the run's verdict: the report's verdict, its findings and its "
            "sources are unchanged by this section.",
        ],
    }
    check(section)
    return section


def check(section: Mapping[str, Any]) -> None:
    """Refuse a section in which a perspective concluded without a line.

    This is the invariant as code, and it is the same rule the answer layer
    holds: a statement that claims something must cite a source, and a source
    must locate a file and a line. It also refuses the two shapes that would
    make a refusal cosmetic - a question that both refused and concluded, and a
    refusal that does not say what was missing.
    """

    numbers = {row["number"]: row for row in section.get("sources") or []}
    tree = section.get("tree") or {}
    if numbers and not tree.get("subject_hash"):
        raise ConclusionWithoutEvidence(
            "the section cites locations but does not carry the tree hash they "
            "were read from, so a reader cannot tell which tree they belong to"
        )

    def cited(entry: Mapping[str, Any], kind: str) -> None:
        where = (
            f"perspective {entry.get('perspective')!r}, "
            f"question {entry.get('question')!r}"
        )
        sources = entry.get("sources") or []
        if not sources:
            raise ConclusionWithoutEvidence(
                f"the {kind} at {where} claims something and cites no source"
            )
        for number in sources:
            row = numbers.get(number)
            if row is None:
                raise ConclusionWithoutEvidence(
                    f"the {kind} at {where} cites source {number}, which the section "
                    "does not list"
                )
            if not row.get("file") or row.get("line") in (None, ""):
                raise ConclusionWithoutEvidence(
                    f"the {kind} at {where} cites source {number}, which locates no "
                    "file and line"
                )

    for conclusion in section.get("conclusions") or []:
        if not str(conclusion.get("statement") or "").strip():
            raise ConclusionWithoutEvidence(
                f"the conclusion at perspective {conclusion.get('perspective')!r}, "
                f"question {conclusion.get('question')!r} states nothing"
            )
        if not conclusion.get("rests_on"):
            raise ConclusionWithoutEvidence(
                f"the conclusion at perspective {conclusion.get('perspective')!r}, "
                f"question {conclusion.get('question')!r} does not say which row it "
                "rests on"
            )
        cited(conclusion, "conclusion")

    for panel in section.get("panels") or []:
        if panel.get("state") != "answered":
            continue
        cited(panel, "panel")

    refused = {
        (str(item.get("perspective")), str(item.get("question")))
        for item in section.get("refusals") or []
    }
    for conclusion in section.get("conclusions") or []:
        key = (str(conclusion.get("perspective")), str(conclusion.get("question")))
        if key in refused:
            raise ConclusionWithoutEvidence(
                f"perspective {key[0]!r}, question {key[1]!r} was refused for having "
                "no line behind it and also concluded; a refusal that lets the "
                "conclusion through is not a refusal"
            )
    for refusal in section.get("refusals") or []:
        if not refusal.get("missing"):
            raise ConclusionWithoutEvidence(
                f"the refusal at perspective {refusal.get('perspective')!r}, question "
                f"{refusal.get('question')!r} does not say what was missing, so a "
                "reader cannot close the gap"
            )
