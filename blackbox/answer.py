"""Gate 9's answer shape, emitted by the engine and never authored by a model.

Gate 9's exit condition is one sentence: *an answer without evidence is a test
failure, not an incomplete answer.* The shape here is archify's - conclusion
first, one panel per question, numbered sources - with its authoring workflow
deliberately not taken: there, a model writes the IR and the CLI validates it.
Here the engine writes it, from the report it just computed, and the questions
are the report's own six. Nothing in this module asks a model anything.

The rule is enforced, not documented. `build_answer` refuses to return a panel
that claims an answer while citing nothing, and refuses a source that is not a
file, a line and the tree it was read from. A refusal is a failure of the run,
which is what the gate asks for: an answer that cannot point at a line is not a
weaker answer, it is a defect.
"""

from __future__ import annotations

from typing import Any, Mapping

from blackbox.limits import value_of
from blackbox.review import SIX_QUESTIONS, UNKNOWN

SCHEMA_ID = "blackbox.answer.v1"

METHOD = (
    "Each panel is computed from the report by the engine. A panel that states an "
    "answer cites at least one numbered source, and a source is a file, a line, an "
    "excerpt and the tree it was read from. A panel whose question the report "
    "cannot answer says so, with the reason, and cites nothing."
)


class AnswerWithoutEvidence(RuntimeError):
    """A panel claimed an answer and could not point at a line."""


def _tree_identity(report: Mapping[str, Any]) -> dict[str, Any]:
    coverage = report.get("coverage") or {}
    contract = coverage.get("input_contract") or {}
    return {
        "subject_hash": contract.get("subject_hash"),
        "schema_version": contract.get("schema_version"),
        "head": contract.get("head"),
        "boundary": contract.get("boundary"),
    }


def _source_rows(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Every cited location in the report, numbered, in a stable order."""

    rows: list[dict[str, Any]] = []
    by_location: dict[tuple[str, Any], dict[str, Any]] = {}

    def add(file: Any, line: Any, excerpt: Any, title: Any, finding_id: Any) -> None:
        if not file or line in (None, ""):
            return
        # One number per place, not per finding: two findings at the same file and
        # line are one location, and a panel that cites it cites it once.
        key = (str(file), line)
        row = by_location.get(key)
        if row is None:
            row = {
                "number": len(rows) + 1,
                "file": str(file),
                "line": line,
                "excerpt": str(excerpt or ""),
                "title": str(title or ""),
                "finding_ids": [],
            }
            by_location[key] = row
            rows.append(row)
        if excerpt and not row["excerpt"]:
            row["excerpt"] = str(excerpt)
        if finding_id and finding_id not in row["finding_ids"]:
            row["finding_ids"].append(finding_id)

    for finding in report.get("findings") or []:
        add(
            finding.get("file"),
            finding.get("line"),
            finding.get("excerpt"),
            finding.get("title"),
            finding.get("id"),
        )
    for risk in report.get("risks") or []:
        for item in risk.get("evidence") or []:
            add(
                item.get("file"),
                item.get("line"),
                item.get("excerpt"),
                item.get("title") or risk.get("title"),
                risk.get("id"),
            )
    bound = value_of("answer_sources")
    return rows[:bound]


def source_rows(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The report's numbered locations, for any section that has to cite them.

    The perspective layer numbers the same places with the same function, so a
    reader comparing an answer panel with a perspective panel is comparing two
    readings of one list rather than two lists that happen to look alike.
    """

    return _source_rows(report)


def _numbers_for(sources: list[dict[str, Any]], finding_ids: set[str], limit: int = 8) -> list[int]:
    """The numbers of the places these findings point at, and nothing else.

    No fallback to "every source": a panel that cannot say which lines support it
    has not attributed anything, and citing the whole list would satisfy the
    gate's rule while telling the reader nothing. An empty result is answered by
    the caller as "not answered", with the reason.
    """

    chosen = [
        row["number"]
        for row in sources
        if any(identifier in finding_ids for identifier in row.get("finding_ids") or [])
    ]
    return chosen[:limit]


def build_answer(report: Mapping[str, Any], questions: tuple[tuple[str, str], ...] = SIX_QUESTIONS) -> dict[str, Any]:
    """The answer IR: a conclusion, one panel per question, numbered sources."""

    tree = _tree_identity(report)
    refused = report.get("refused") or []
    if refused:
        # A refused run answers nothing. Every count the answer would otherwise
        # state is a count of a tree this run did not finish reading, so the
        # answer is the refusal itself and each panel says it was not answered.
        named = "; ".join(
            f"{item.get('budget')} (bound {item.get('limit')}, observed "
            f"{'at least ' if item.get('observed_is_at_least') else ''}"
            f"{item.get('observed')})"
            for item in refused
        )
        reason = (
            "the run was refused at a run budget, so nothing was concluded "
            "about this tree"
        )
        refused_panels = [
            {
                "question": key,
                "label": label,
                "answer": "Not answered: the run was refused.",
                "sources": [],
                "state": "not answered",
                "reason": reason,
            }
            for key, label in questions
        ]
        refused_answer = {
            "schema": SCHEMA_ID,
            "method": METHOD,
            "tree": tree,
            "conclusion": (
                f"This run was refused: it reached the run budget {named}, so no "
                f"count of the tree and no conclusion about it is stated here."
            ),
            "panels": refused_panels,
            "sources": [],
            "answered": 0,
            "not_answered": len(refused_panels),
        }
        check(refused_answer)
        return refused_answer
    sources = _source_rows(report)
    summary = report.get("summary") or {}
    findings = report.get("findings") or []
    priorities = report.get("priorities") or {}
    probability = report.get("probability") or {}
    coverage = report.get("coverage") or {}

    top = (priorities.get("items") or [None])[0]
    # A ranked row names its finding as `finding`, not `title`, and the source it
    # points at is the row's own file and line.
    top_title = (top or {}).get("finding") or (top or {}).get("title") or ""
    top_number = next(
        (
            row["number"]
            for row in sources
            if top is not None
            and row.get("file") == top.get("file")
            and row.get("line") == top.get("line")
        ),
        None,
    )
    # A finding's location is on the finding; the excerpt it cites lives in the
    # risk evidence beside it, so the count of findings that point at a line and
    # the count that carry an excerpt are two facts and are reported as two.
    with_location = sum(
        1
        for finding in findings
        if finding.get("file") and finding.get("line") not in (None, "")
    )
    with_excerpt = sum(1 for row in sources if row.get("excerpt"))
    estimated = int((probability.get("summary") or {}).get("findings", 0)) - int(
        (probability.get("summary") or {}).get("could_not_estimate", 0)
    )

    panels: list[dict[str, Any]] = []

    def panel(
        key: str,
        label: str,
        answer: str,
        numbers: list[int],
        state: str = "answered",
        reason: str = "",
    ) -> None:
        # A panel that would claim an answer without a source is downgraded here
        # rather than at the check: the rule is the same one, applied where the
        # panel is made, so a report with findings but no citable location
        # produces an honest "not answered" instead of a refusal to write a page.
        if state == "answered" and not numbers:
            state = "not answered"
            reason = (
                "the report carries no location this answer could cite, so the "
                "answer is not stated"
            )
        entry = {
            "question": key,
            "label": label,
            "answer": answer,
            "sources": numbers if state == "answered" else [],
            "state": state,
        }
        if reason:
            entry["reason"] = reason
        panels.append(entry)

    counts = (
        f"{summary.get('total_files', 0)} files in the tree, "
        f"{coverage.get('files_analysed', 0)} analysed; "
        f"{summary.get('compatibility_findings', 0)} compatibility findings and "
        f"{summary.get('risks', 0)} risks."
    )

    if findings:
        panel(
            "problem",
            "the problem",
            counts
            + (
                f" The highest-priority finding is {top_title}."
                if top_title
                else ""
            ),
            _numbers_for(
                sources, {str((top or {}).get("id"))} if top else set()
            ),
        )
        # The evidence panel is the one whose subject *is* the location list, so
        # it cites all of them and says that is what it is doing.
        panel(
            "evidence",
            "the evidence and its location",
            f"{with_location} of {len(findings)} findings name a file and a line, "
            f"which is {len(sources)} distinct locations; this panel cites all of "
            f"them, and {with_excerpt} carry the excerpt the line was read as.",
            [row["number"] for row in sources],
        )
    else:
        for key, label in (("problem", "the problem"), ("evidence", "the evidence and its location")):
            panel(
                key,
                label,
                f"No finding was recorded for this tree. {counts}",
                [],
                state="not answered",
                reason=(
                    "nothing was found, so there is no line to point at; this is an "
                    "absence of findings, not a proof that the system is sound"
                ),
            )

    if estimated > 0:
        panel(
            "probability",
            "the probability and what it rests on",
            f"{estimated} of {len(findings)} findings carry an estimate and name what "
            "it rests on; they point at the locations this panel cites, and the rest "
            "are reported as not estimated rather than defaulted.",
            _numbers_for(
                sources,
                {
                    str(item.get("finding_id"))
                    for item in (probability.get("items") or [])
                    if item.get("probability") is not None
                },
            ),
        )
    else:
        panel(
            "probability",
            "the probability and what it rests on",
            "No finding carries a probability estimate in this run.",
            [],
            state="not answered",
            reason="no estimate exists for any finding, so no source states one",
        )

    impact_known = sum(
        1
        for item in (probability.get("items") or [])
        if (item.get("impact") or {}).get("state") == "known"
    )
    if impact_known:
        panel(
            "impact",
            "the business impact",
            f"{impact_known} findings carry a business impact the owner's answers made "
            "known; the rest are UNKNOWN with the question stated.",
            _numbers_for(
                sources,
                {
                    str(item.get("finding_id"))
                    for item in (probability.get("items") or [])
                    if (item.get("impact") or {}).get("state") == "known"
                },
            ),
        )
    else:
        panel(
            "impact",
            "the business impact",
            "Business impact is UNKNOWN for every finding in this run.",
            [],
            state="not answered",
            reason=(
                "impact comes from the owner, not from the code; the questions are in "
                "owner_facts_needed and no answer was supplied"
            ),
        )

    banded = [item for item in (priorities.get("items") or []) if item.get("band")]
    if banded:
        panel(
            "priority",
            "the severity and priority",
            f"{len(banded)} of {len(findings)} findings carry a priority band, and they "
            "point at the locations this panel cites; the list is ordered by the same "
            "ranking the report prints.",
            _numbers_for(sources, {str(item.get("id")) for item in banded}),
        )
        panel(
            "justification",
            "the justification for that priority",
            "Each band carries the evidence it was computed from, at the locations this "
            "panel cites; a band without a reason is reported as such rather than "
            "filled in.",
            _numbers_for(sources, {str(item.get("id")) for item in banded}),
        )
    else:
        for key, label in (("priority", "the severity and priority"), ("justification", "the justification for that priority")):
            panel(
                key,
                label,
                "No finding carries a priority band in this run.",
                [],
                state="not answered",
                reason="nothing was ranked, so there is no band to justify",
            )

    conclusion = (
        f"{counts} "
        + (
            f"The highest-priority finding is {top_title} at source {top_number}."
            if top_title and top_number
            else "No finding carries a priority band, so no conclusion is drawn from "
            "the ranking."
        )
        + f" {with_location} of {len(findings)} findings point at a line, and "
        f"{with_excerpt} of the cited sources carry their excerpt."
    )

    answer = {
        "schema": SCHEMA_ID,
        "method": METHOD,
        "tree": tree,
        "conclusion": conclusion,
        "panels": panels,
        "sources": sources,
        "answered": sum(1 for item in panels if item["state"] == "answered"),
        "not_answered": sum(1 for item in panels if item["state"] != "answered"),
    }
    check(answer)
    return answer


def check(answer: Mapping[str, Any]) -> None:
    """Refuse an answer that claims something it cannot point at.

    This is the gate's rule as code: a panel that says it answered a question
    must cite at least one numbered source, and every source must carry a file, a
    line and the tree hash of the run that read it.
    """

    sources = {row["number"]: row for row in answer.get("sources") or []}
    tree = answer.get("tree") or {}
    if sources and not tree.get("subject_hash"):
        raise AnswerWithoutEvidence(
            "the answer cites locations but does not carry the tree hash they were "
            "read from, so a reader cannot tell which tree they belong to"
        )
    for panel in answer.get("panels") or []:
        if panel.get("state") != "answered":
            continue
        numbers = panel.get("sources") or []
        if not numbers:
            raise AnswerWithoutEvidence(
                f"the panel for {panel.get('question')!r} claims an answer and cites "
                "no source"
            )
        for number in numbers:
            row = sources.get(number)
            if row is None:
                raise AnswerWithoutEvidence(
                    f"the panel for {panel.get('question')!r} cites source {number}, "
                    "which the answer does not list"
                )
            if not row.get("file") or row.get("line") in (None, ""):
                raise AnswerWithoutEvidence(
                    f"source {number} has no file and line, so it locates nothing"
                )
