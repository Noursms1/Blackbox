"""The facts only the owner can answer, recorded with where they came from.

Business impact needs six things the code cannot know: how many people use a
screen, what happens to their work when it is down, which obligations depend on
a table, what an hour of downtime costs, whether there is a deadline, and how
long an outage may last. The analysis asks for each one by name and leaves the
value empty. This module is where an answer goes when the owner gives one, and it
holds four rules that keep an answer from becoming a guess:

- an answer belongs to one project. It is stored with the project's identity and
  a lookup never falls back to another project's answer; copying one across is a
  separate, explicit act that has to say so;
- an answer carries its source and the date it was recorded. An answer without a
  source is refused, because "documented" is the only thing that separates it
  from a guess;
- a missing answer is missing. It is reported as NOT PROVIDED and never as zero,
  an empty string or an estimate;
- the technical half of a fact and the commercial or regulatory half are kept
  apart. What the tree shows about a table is proven by the analysis; what an
  obligation outside the tree is, only the owner can say.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

SCHEMA = "blackbox.owner_facts.v1"
DEFAULT_NAME = "owner_facts.json"

# What each fact is, and which side of the line it sits on. `technical` facts are
# the ones the analysis can establish from the tree; the rest are the owner's.
FACT_CATALOGUE: dict[str, dict[str, str]] = {
    "screen_usage": {
        "class": "commercial",
        "field": "usage of {subject}",
        "question": "How many people use {subject} each day?",
    },
    "downtime_effect": {
        "class": "commercial",
        "field": "effect of losing {subject}",
        "question": "What happens to their work when {subject} is unavailable?",
    },
    "table_dependents_technical": {
        "class": "technical",
        "field": "code that depends on {subject}",
        "question": "",
    },
    "table_dependents_obligations": {
        "class": "regulatory",
        "field": "obligations on {subject}",
        "question": "Which reports or obligations outside this codebase depend on "
        "the {subject} table?",
    },
    "cost_of_unavailability": {
        "class": "commercial",
        "field": "cost of unavailability",
        "question": "What does one hour of this system being unavailable cost?",
    },
    "hard_deadline": {
        "class": "regulatory",
        "field": "deadline that must not be missed",
        "question": "Is there a deadline this system must not miss, and what is it?",
    },
    "tolerable_downtime": {
        "class": "commercial",
        "field": "tolerable downtime",
        "question": "How long may this system be unavailable before the business "
        "is affected?",
    },
}

# The six facts the business-impact layer asks for, and the catalogue keys each
# one is made of. The third is deliberately two keys: what the tree proves about
# a table is not what an obligation outside the tree is.
SIX_FACTS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("daily users of a screen", ("screen_usage",)),
    ("what an outage does to their work", ("downtime_effect",)),
    (
        "what depends on a table",
        ("table_dependents_technical", "table_dependents_obligations"),
    ),
    ("cost of an hour of downtime", ("cost_of_unavailability",)),
    ("a deadline that must not be missed", ("hard_deadline",)),
    ("tolerable downtime", ("tolerable_downtime",)),
)

NOT_PROVIDED = "NOT PROVIDED"


class OwnerFactError(ValueError):
    """An answer that cannot be stored as it stands."""


def project_identity(project: str | Path) -> str:
    """A stable identity for the project an answer belongs to.

    The path is resolved before hashing so the same project reached two ways is
    the same project; it is hashed so the report does not carry a filesystem path
    as an identity.
    """

    resolved = str(Path(project).resolve())
    return hashlib.sha256(resolved.encode("utf-8")).hexdigest()[:16]


def default_path() -> Path:
    """Where answers live unless a run names another file."""

    home = os.environ.get("BLACKBOX_HOME")
    base = Path(home).expanduser() if home else Path.home() / ".blackbox"
    return base / DEFAULT_NAME


@dataclass(frozen=True)
class Answer:
    """One recorded fact: the value, where it came from, when, and for what."""

    project_id: str
    project_path: str
    fact: str
    subject: str
    value: str
    source: str
    recorded_at: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "project_id": self.project_id,
            "project_path": self.project_path,
            "fact": self.fact,
            "subject": self.subject,
            "value": self.value,
            "source": self.source,
            "recorded_at": self.recorded_at,
        }


class OwnerFacts:
    """The store of answers, read and written one project at a time."""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path is not None else default_path()

    # -- reading ---------------------------------------------------------

    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"schema": SCHEMA, "answers": []}
        try:
            document = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise OwnerFactError(f"{self.path} cannot be read: {exc}") from exc
        if not isinstance(document, dict) or not isinstance(
            document.get("answers"), list
        ):
            raise OwnerFactError(f"{self.path} is not an owner-facts document")
        return document

    def entries(self, project: str | Path) -> list[Answer]:
        identity = project_identity(project)
        return [
            Answer(**entry)
            for entry in self._load()["answers"]
            if entry.get("project_id") == identity
        ]

    def get(self, project: str | Path, fact: str, subject: str = "") -> Answer | None:
        """The answer for this project, this fact and this subject, or nothing.

        There is no fallback to another project's answer and none to another
        subject: an answer given for one screen is not an answer for the system.
        """

        for answer in self.entries(project):
            if answer.fact == fact and answer.subject == subject:
                return answer
        return None

    # -- writing ---------------------------------------------------------

    def record(
        self,
        project: str | Path,
        fact: str,
        value: str,
        source: str,
        subject: str = "",
        recorded_at: str | None = None,
    ) -> Answer:
        if fact not in FACT_CATALOGUE:
            raise OwnerFactError(
                f"{fact!r} is not one of the facts this layer asks for: "
                + ", ".join(sorted(FACT_CATALOGUE))
            )
        if not str(source).strip():
            raise OwnerFactError(
                "an answer needs a source: where it came from and who said it. "
                "Without one it is a guess with a date on it."
            )
        if str(value).strip() == "":
            raise OwnerFactError(
                "an empty value is not an answer. Leave the fact unrecorded and "
                "the report will say NOT PROVIDED."
            )
        answer = Answer(
            project_id=project_identity(project),
            project_path=str(Path(project).resolve()),
            fact=fact,
            subject=str(subject),
            value=str(value),
            source=str(source),
            recorded_at=recorded_at or datetime.now(timezone.utc).isoformat(),
        )
        document = self._load()
        document["answers"] = [
            entry
            for entry in document["answers"]
            if not (
                entry.get("project_id") == answer.project_id
                and entry.get("fact") == answer.fact
                and entry.get("subject") == answer.subject
            )
        ]
        document["answers"].append(answer.as_dict())
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        return answer

    def forget(self, project: str | Path, fact: str, subject: str = "") -> bool:
        identity = project_identity(project)
        document = self._load()
        before = len(document["answers"])
        document["answers"] = [
            entry
            for entry in document["answers"]
            if not (
                entry.get("project_id") == identity
                and entry.get("fact") == fact
                and entry.get("subject") == subject
            )
        ]
        removed = before != len(document["answers"])
        if removed:
            self.path.write_text(
                json.dumps(document, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
        return removed

    def copy(
        self,
        source_project: str | Path,
        target_project: str | Path,
        fact: str,
        subject: str = "",
        confirm: bool = False,
    ) -> Answer:
        """Carry an answer to another project, and only when told to in so many words.

        The copy is a new record with its own provenance: it names the project it
        came from, so a reader can see that this answer was carried rather than
        measured here.
        """

        if not confirm:
            raise OwnerFactError(
                "copying an answer to another project needs explicit approval: "
                "pass confirm=True (CLI: --confirm). An answer given for one "
                "system is not an answer for another."
            )
        answer = self.get(source_project, fact, subject)
        if answer is None:
            raise OwnerFactError(
                f"no answer recorded for {fact!r} on {answer_project_label(source_project)}"
            )
        return self.record(
            target_project,
            fact=fact,
            value=answer.value,
            source=(
                f"copied from {answer.project_path} with explicit approval; "
                f"originally recorded {answer.recorded_at} from {answer.source}"
            ),
            subject=subject,
        )

    # -- what the report asks --------------------------------------------

    def answer_for(
        self, project: str | Path | None, fact: str, subject: str = ""
    ) -> Answer | None:
        if project is None:
            return None
        return self.get(project, fact, subject)


def answer_project_label(project: str | Path) -> str:
    return Path(project).resolve().name or str(project)


def entry(
    fact: str,
    *,
    subject: str = "",
    answer: Answer | None = None,
    derived: str | None = None,
    derived_source: str = "",
    project: str | Path | None = None,
) -> dict[str, Any]:
    """One owner-fact row for the report: the question, and what is known of it.

    `derived` carries a value the analysis established itself (the technical half
    of the table fact); everything else comes from a recorded answer or is NOT
    PROVIDED. A missing answer never becomes a zero.
    """

    spec = FACT_CATALOGUE[fact]
    row: dict[str, Any] = {
        "fact": fact,
        "class": spec["class"],
        "subject": subject,
        "field": spec["field"].format(subject=subject or "this system"),
        "question": spec["question"].format(subject=subject or "this system"),
        "value": None,
        "status": NOT_PROVIDED,
        "established_by": "",
        "source": "",
        "recorded_at": "",
        "project": str(Path(project).resolve()) if project is not None else "",
    }
    if answer is not None:
        row.update(
            {
                "value": answer.value,
                "status": "provided",
                "established_by": "owner",
                "source": answer.source,
                "recorded_at": answer.recorded_at,
            }
        )
    elif derived is not None:
        row.update(
            {
                "value": derived,
                "status": "provided",
                "established_by": "analysis",
                "source": derived_source or "the analysed tree",
                "recorded_at": "",
            }
        )
    return row


def open_questions(rows: Iterable[Mapping[str, Any]]) -> list[str]:
    """The questions still unanswered, deduplicated, in the order they arise."""

    seen: list[str] = []
    for row in rows:
        if row.get("status") == NOT_PROVIDED and row.get("question"):
            question = str(row["question"])
            if question not in seen:
                seen.append(question)
    return seen
