"""What the tool could not read, and what to build next.

A gap record is evidence, not an apology. Every run writes the files it could
not analyse, what each one turned out to be when its content was read, and which
adapter would close the largest real gap. The next adapter is chosen from that
record rather than from a hunch, and the record is written to a file so a series
of runs can be compared.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any, Iterable, Mapping

# Kinds a content sniff can return that carry something worth analysing.
ANALYSABLE_KINDS = {
    "HTML document": "an HTML page adapter reads the screen, its forms and its assets",
    "CSS stylesheet": "a stylesheet adapter reads selectors; there is nothing to analyse beyond that",
    "JSON document": "a JSON adapter reads configuration keys and versions",
    "JavaScript source": "a JavaScript adapter reads modules, calls and globals",
    "script with a shebang": "a script adapter reads the interpreter and the calls",
    "Markdown or plain text": "a document adapter reads stated requirements",
    "single-file component (template plus script)": (
        "a component adapter reads the template, its script and its styles as one unit"
    ),
    "plain text": "nothing to analyse until the content is identified more precisely",
    "text that starts like JSON but does not parse": "the file is broken JSON; a reader should report it, not analyse it",
}

# Kinds that are a file type, not a gap: they are read and accounted for.
NOT_A_GAP = {
    "PNG image": "image asset, read as an asset",
    "JPEG image": "image asset, read as an asset",
    "GIF image": "image asset, read as an asset",
    "licence text": "licence text, nothing to analyse",
    "repository control file": "repository control file, nothing to analyse",
}


def capability_gaps(
    *,
    project: str,
    files: Iterable[Any],
    sniffed: Mapping[str, Mapping[str, Any]],
    coverage: Mapping[str, Any],
) -> dict[str, Any]:
    """The gap record for one run."""

    file_list = list(files)
    groups: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"count": 0, "kinds": Counter(), "files": []}
    )
    for record in file_list:
        if record.language != "Unknown":
            continue
        extension = record.extension or "(no extension)"
        group = groups[extension]
        group["count"] += 1
        identity = sniffed.get(record.path) or {}
        kind = str(identity.get("kind") or "unidentified")
        group["kinds"][kind] += 1
        if len(group["files"]) < 12:
            group["files"].append({"path": record.path, "kind": kind})

    gaps: list[dict[str, Any]] = []
    for extension, group in sorted(
        groups.items(), key=lambda item: (-item[1]["count"], item[0])
    ):
        kinds = dict(group["kinds"].most_common())
        worth = [
            kind
            for kind in kinds
            if kind in ANALYSABLE_KINDS and kind not in NOT_A_GAP
        ]
        gaps.append(
            {
                "extension": extension,
                "count": group["count"],
                "kinds": kinds,
                "examples": group["files"],
                "worth_an_adapter": bool(worth),
                "note": (
                    ANALYSABLE_KINDS.get(worth[0], "")
                    if worth
                    else NOT_A_GAP.get(next(iter(kinds), ""), "read and accounted for; nothing to analyse")
                ),
            }
        )

    candidates = [gap for gap in gaps if gap["worth_an_adapter"]]
    next_adapter = None
    if candidates:
        chosen = candidates[0]
        next_adapter = {
            "target": chosen["extension"],
            "files": chosen["count"],
            "kinds": chosen["kinds"],
            "why": (
                f"{chosen['count']} file(s) with this extension were not analysed "
                f"and content reads them as {', '.join(chosen['kinds'])}. "
                + ANALYSABLE_KINDS.get(next(iter(chosen["kinds"])), "")
            ).strip(),
        }

    return {
        "project": project,
        "files_total": coverage.get("files_total", len(file_list)),
        "files_analysed": coverage.get("files_analysed", 0),
        "coverage_percent": coverage.get("coverage_percent", 0),
        "files_not_analysed": coverage.get("files_not_analysed", 0),
        "gaps": gaps,
        "next_adapter": next_adapter,
    }


def gap_markdown(record: Mapping[str, Any]) -> str:
    """The same record as a file a person can read and compare across runs."""

    lines = [
        f"# Capability gaps: {record.get('project')}",
        "",
        f"Files analysed: {record.get('files_analysed')} of {record.get('files_total')} "
        f"({record.get('coverage_percent')}%).",
        "",
        "| Extension | Files | What they turned out to be | Worth an adapter | Note |",
        "| --- | --- | --- | --- | --- |",
    ]
    for gap in record.get("gaps") or []:
        kinds = ", ".join(
            f"{kind} ({count})" for kind, count in (gap.get("kinds") or {}).items()
        )
        lines.append(
            f"| {gap['extension']} | {gap['count']} | {kinds} | "
            f"{'yes' if gap.get('worth_an_adapter') else 'no'} | {gap.get('note')} |"
        )
    if not record.get("gaps"):
        lines.append("| - | 0 | every file was analysed | - | - |")
    lines.append("")
    next_adapter = record.get("next_adapter")
    if next_adapter:
        lines.append(
            f"Next adapter, from the evidence: **{next_adapter['target']}** "
            f"({next_adapter['files']} file(s)). {next_adapter['why']}"
        )
    else:
        lines.append("Next adapter: none. Every file was read or accounted for.")
    lines.append("")
    return "\n".join(lines)


def _call_layer_languages() -> dict[str, str]:
    """The parser the call layer reads each language with, from its own table.

    Read lazily so this module does not import the call layer at import time.
    """

    from blackbox.callgraph import LANGUAGES

    return dict(LANGUAGES)


class _CallLayerLanguages(dict):
    """A dict that fills itself from the call layer's table on first lookup."""

    _loaded = False

    def _ensure(self) -> None:
        if not self._loaded:
            dict.update(self, _call_layer_languages())
            self._loaded = True

    def get(self, key, default=None):
        self._ensure()
        return dict.get(self, key, default)

    def __contains__(self, key):
        self._ensure()
        return dict.__contains__(self, key)


CALL_LAYER_LANGUAGES: dict[str, str] = _CallLayerLanguages()


LIMIT_BY_MATURITY = {
    "heuristic": (
        "read with regular expressions; a zero count means no rule fired, not "
        "that the code is compatible"
    ),
    "experimental": (
        "read with experimental rules; a zero count means no rule fired, and the "
        "rules are known to be incomplete"
    ),
    "discovery-only": (
        "inventoried, not read; a zero count means nothing was checked"
    ),
    "understood, nothing to analyse": (
        "read in full; there is nothing in the format to analyse, so a zero count "
        "is the expected answer"
    ),
    "unsupported": (
        "not analysed; a zero count is a statement about the tool, not the code"
    ),
}


def adapter_limits(
    files: Iterable[Any],
    analysed_languages: Mapping[str, int],
    registry: Any = None,
) -> list[dict[str, Any]]:
    """Per adapter: what it is, how many files it read, and what a zero means.

    When an adapter declares a parser, the row names it and says the file was
    read from a parse tree, because "read with regular expressions" would then
    be a false description of what read it.
    """

    maturity: dict[str, str] = {}
    counts: Counter[str] = Counter()
    for record in files:
        counts[record.language] += 1
        maturity.setdefault(record.language, record.maturity)
    rows = []
    for language, count in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
        level = maturity.get(language, "unsupported")
        row: dict[str, Any] = {
            "language": language,
            "files": count,
            "analysed": analysed_languages.get(language, 0),
            "maturity": level,
            "what_a_zero_means": LIMIT_BY_MATURITY.get(
                level, LIMIT_BY_MATURITY["unsupported"]
            ),
        }
        parser = ""
        if registry is not None and level != "discovery-only":
            try:
                adapter = registry.resolve(language)
                parser = adapter.parser_for(language) or ""
            except Exception:  # pragma: no cover - a registry that cannot resolve
                parser = ""
        # The call layer reads some languages with a parser their adapter does not
        # name, and on those the two sections described the same file differently:
        # this row said "read with regular expressions" while the call graph said
        # `ast`. The call layer's own table is the one the capability baseline is
        # compared against, so it is the one both rows read.
        call_layer_parser = CALL_LAYER_LANGUAGES.get(language, "")
        if parser:
            row["parser"] = parser
            row["what_a_zero_means"] = (
                f"read with a parse tree ({parser}); a zero count means no rule "
                "fired, not that the code is compatible"
            )
        elif call_layer_parser:
            row["parser"] = call_layer_parser
            row["what_a_zero_means"] = (
                f"read with a parse tree ({call_layer_parser}) by the call layer and "
                "the taint analysis, and with regular expressions for symbols, "
                "dependencies and findings; a zero count means no rule fired in "
                "either, not that the code is compatible"
            )
        rows.append(row)
    return rows


PIPELINE = (
    ("scan", "built", "every file is inventoried with its size and hash"),
    ("identify", "built", "extension, then content, decides what a file is"),
    ("analyse", "built", "dependencies, symbols and compatibility signals per adapter"),
    ("understand", "partial", "screens, forms, data model and documents where an adapter exists; not every language has one"),
    ("detect", "built", "risk rules over the findings, each with its evidence"),
    ("verify", "not built", "no test execution, no runtime observation unless a trace is supplied"),
    ("modernize", "partial", "a plan per technology present; no target architecture is chosen"),
    ("generate", "not built", "no source is generated or modified without an approved patch"),
    ("validate", "not built", "no behavioural equivalence check exists"),
)
