from __future__ import annotations

import csv
import json
import re
import shutil
from html import escape
from pathlib import Path
from typing import Any

from blackbox.gaps import gap_markdown
from blackbox.ledger.mapping import redact_secret

def redact_tree(value: Any) -> Any:
    """Redact secrets in every string a report emits.

    Report artefacts are shared with clients, so a credential that appears in
    a source excerpt must never leave in one. The fact of the credential is
    kept as a risk finding; the value is not.
    """

    if isinstance(value, str):
        return redact_secret(value)
    if isinstance(value, dict):
        return {key: redact_tree(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact_tree(item) for item in value]
    return value


def redact_in_place(value: Any) -> Any:
    """Redact every string in place and return the same object.

    The same guarantee as `redact_tree` without a second copy of the report:
    a large report is tens of megabytes, and copying it to redact it cost more
    memory than the report itself. Only the strings change; the shape does not.
    """

    if isinstance(value, dict):
        for key, item in value.items():
            if isinstance(item, str):
                value[key] = redact_secret(item)
            else:
                redact_in_place(item)
        return value
    if isinstance(value, list):
        for index, item in enumerate(value):
            if isinstance(item, str):
                value[index] = redact_secret(item)
            else:
                redact_in_place(item)
        return value
    return value


def _write_indented(stream: Any, value: Any, prefix: str = "  ") -> None:
    """Write one JSON value at nesting depth one, without building its string."""

    encoder = json.JSONEncoder(indent=2, ensure_ascii=False)
    for chunk in encoder.iterencode(value):
        stream.write(chunk.replace("\n", "\n" + prefix))


class Spooled(dict):
    """A report section whose bytes are already on disk.

    A section that is written once and never read again does not have to be held
    in memory until the writer reaches it. The bytes are produced when the value
    is complete, and the writer copies them into place; the view this carries is
    only what the page and the CSV writers still read. It is a `dict` because a
    reader of the report expects one, and `write_json` is what knows the
    difference.
    """

    def __init__(self, section_path: Path, artefact_path: Path, **view: Any) -> None:
        super().__init__(**view)
        self.section_path = Path(section_path)
        self.artefact_path = Path(artefact_path)


def spool_section(value: Any, path: Path, prefix: str = "  ") -> Path:
    """Write one report section in exactly the bytes `write_json` would emit.

    The same encoder, the same indent and the same prefix, so the file can be
    copied into the document without the document changing by a byte.
    """

    with Path(path).open("w", encoding="utf-8") as stream:
        _write_indented(stream, value, prefix=prefix)
    return Path(path)


def write_json(
    report: dict[str, Any],
    output: Path,
    already_redacted: bool = False,
    with_derived: bool = False,
) -> None:
    """Write the report as JSON, streaming it to the file.

    `json.dumps` built the whole document as one string and then encoded it
    again, so a 115 MB report needed a 115 MB string plus its bytes on top of
    the report itself. `json.dump` writes as it goes.
    """

    payload = report if already_redacted else redact_tree(report)

    # The derived sections are written last and one at a time: each is built,
    # written and dropped before the next is built, so a scan that did not build
    # them never holds all three. In a full report they are already the last
    # three keys, so the document keeps its order either way.
    derived = (
        [key for key in DERIVED_SECTIONS if key not in payload]
        if with_derived
        else []
    )

    with output.open("w", encoding="utf-8") as stream:
        if not derived:
            json.dump(payload, stream, indent=2, ensure_ascii=False)
            return

        stream.write("{")
        first = True
        for key, value in payload.items():
            if not first:
                stream.write(",")
            first = False
            stream.write("\n  " + json.dumps(key, ensure_ascii=False) + ": ")
            if isinstance(value, Spooled):
                with value.section_path.open("r", encoding="utf-8") as source:
                    shutil.copyfileobj(source, stream, 1024 * 1024)
            else:
                _write_indented(stream, value)

        builders = _derived_builders()
        # The review is the input to the other two derived sections, so it is
        # built once, written first, and kept only for as long as they need it.
        review = payload.get("finding_review")
        if review is None and "finding_review" in derived:
            review = builders["finding_review"](payload)
        context = payload if review is None else {**payload, "finding_review": review}
        for key in derived:
            value = (
                review if key == "finding_review" and review is not None
                else builders[key](context)
            )
            if not first:
                stream.write(",")
            first = False
            stream.write("\n  " + json.dumps(key, ensure_ascii=False) + ": ")
            _write_indented(stream, value)
            del value
        stream.write("\n}\n")

DERIVED_SECTIONS = ("finding_review", "six_question_check", "criteria_status")


def _derived_builders() -> dict[str, Any]:
    from blackbox.review import criteria_status, finding_review, six_question_check

    return {
        "finding_review": finding_review,
        "six_question_check": six_question_check,
        "criteria_status": criteria_status,
    }

def write_csv(
    rows: list[dict[str, Any]],
    output: Path,
    fields: list[str],
) -> None:
    with output.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=fields,
            extrasaction="ignore",
        )
        writer.writeheader()

        for row in rows:
            flattened = dict(row)

            for key, value in flattened.items():
                if isinstance(value, (dict, list)):
                    flattened[key] = json.dumps(
                        redact_tree(value),
                        ensure_ascii=False,
                    )
                elif isinstance(value, str):
                    flattened[key] = redact_secret(value)

            writer.writerow(flattened)

def _action_cell(item: dict[str, Any]) -> str:
    action_id = item.get("action_id")
    phase_id = escape(str(item.get("id", "")))
    if not action_id:
        return f'<span class="empty">{phase_id}</span>'
    anchor = escape(str(action_id))
    return f'<a href="#action-{anchor}" id="action-{anchor}">{anchor}</a><br><span class="empty">{phase_id}</span>'


def _claim_label(item: dict) -> str:
    """What the probability number is a probability of."""

    claim = str(item.get("claim") or "")
    kind = str((item.get("structure") or {}).get("entry_kind") or "")
    if claim == "execution":
        if str(item.get("execution_kind") or "") == "observed":
            return "execution, observed in the trace"
        return (
            "execution, startup path"
            if kind == "startup"
            else "execution, screen call"
        )
    if claim == "structure":
        return "structure only: linked, but no entry point reaches it"
    if claim == "none":
        return "no path found: unproven, not disproved"
    return ""


def _impact_cell(item: dict) -> str:
    """One line per class: what was proven, what was inferred, what is unknown."""

    impact = item.get("business_impact") or {}
    level = str(item.get("impact", ""))
    proven: list[str] = []
    for entry in impact.get("proven") or []:
        statement = str(entry.get("statement") or "")
        match = re.match(r"(\d+ of \d+ screens?)", statement)
        if match:
            proven.append(match.group(1))
            continue
        match = re.match(r"(\d+ of \d+ tables?)", statement)
        if match:
            proven.append(match.group(1))
            continue
        if statement.startswith("the files are on the startup path"):
            proven.append("on the startup path")
        elif statement.startswith("the files are not on the startup path"):
            proven.append("not on the startup path")
    # One short line: what is still missing, by name where it matters and by
    # count where there are many. An unprovided fact is never rendered as a
    # number, and a provided one is never hidden behind "unknown".
    unknown: list[str] = []
    for entry in impact.get("owner") or []:
        if entry.get("status") != "NOT PROVIDED":
            continue
        field = str(entry.get("field") or "")
        if field in {"cost of unavailability", "tolerable downtime"}:
            unknown.append("cost" if field == "cost of unavailability" else "downtime")
        else:
            unknown.append("owner facts")
    unknown = list(dict.fromkeys(unknown))
    status = str(impact.get("level_status") or "inferred")
    return (
        f"<b>{escape(level)}</b>, {escape(status)}"
        + ("<br>proven: " + escape(", ".join(proven)) if proven else "")
        + (
            "<br>unknown: " + escape(", ".join(dict.fromkeys(unknown)))
            if unknown
            else ""
        )
    )


def _impact_block(impact: dict) -> str:
    """Business impact in its three classes, never mixed."""

    if not impact:
        return ""
    proven = "".join(
        f"<li>{escape(str(entry.get('statement') or ''))}"
        f'<br><span class="empty">evidence: '
        f"{escape(str(entry.get('evidence') or ''))}</span></li>"
        for entry in impact.get("proven") or []
    )
    inferred = "".join(
        f"<li>{escape(str(entry.get('statement') or ''))}"
        f'<br><span class="empty">basis: '
        f"{escape(str(entry.get('basis') or ''))}</span></li>"
        for entry in impact.get("inferred_from") or []
    )
    owner_parts: list[str] = []
    for entry in impact.get("owner") or []:
        field = escape(str(entry.get("field") or ""))
        if entry.get("status") == "provided":
            # A recorded answer shows its value and where it came from, so a
            # reader can weigh it the same way the analysis weighs its own facts.
            source = escape(str(entry.get("source") or ""))
            when = escape(str(entry.get("recorded_at") or ""))
            owner_parts.append(
                f"<li>{field}: {escape(str(entry.get('value') or ''))}"
                f'<br><span class="empty">'
                f"{escape(str(entry.get('class') or ''))} fact, source: {source}"
                + (f", recorded {when}" if when else "")
                + "</span></li>"
            )
        else:
            owner_parts.append(
                f"<li>{field}: <b>NOT PROVIDED</b>"
                f'<br><span class="empty">question for the owner: '
                f"{escape(str(entry.get('question') or ''))}</span></li>"
            )
    owner = "".join(owner_parts)
    return (
        "<h4>Business impact, in three classes</h4>"
        "<p><b>Proven by the analysis</b></p>"
        f"<ul>{proven or '<li>Nothing about the business was proven.</li>'}</ul>"
        "<p><b>Inferred, with its basis</b></p>"
        f"<ul>{inferred or '<li>No inference was made.</li>'}</ul>"
        "<p><b>Unknown until the owner answers</b></p>"
        f"<ul>{owner or '<li>The analysis needed no fact from the owner.</li>'}</ul>"
        '<p class="empty">No cost and no downtime figure is estimated here. '
        "They stay empty until the owner supplies the data.</p>"
    )



def _write_document(report: dict[str, Any], output: Path, chunks: list[str]) -> None:
    """Write the page one chunk at a time, with the same bytes as before.

    The page used to be one f-string, so the whole document existed as a string
    on top of the sections that built it. Each chunk is now written as it is
    produced, and the navigation the page needs is computed from the headings
    first, so the result is identical byte for byte.
    """

    prepared: list[tuple[str, list[tuple[int, int, str]]]] = []
    links: list[str] = []
    used: set[str] = set()
    index = 0

    for chunk in chunks:
        replacements: list[tuple[int, int, str]] = []
        for match in re.finditer(r"<section>\s*<h2>(.*?)</h2>", chunk, re.S):
            index += 1
            heading = re.sub(r"<[^>]+>", "", match.group(1)).strip()
            slug = (
                re.sub(r"[^a-z0-9]+", "-", heading.lower()).strip("-")
                or f"section-{index}"
            )
            while slug in used:
                slug = f"{slug}-{index}"
            used.add(slug)
            links.append(f'<li><a href="#{slug}">{escape(heading)}</a></li>')
            replacements.append(
                (
                    match.start(),
                    match.end(),
                    f'<section id="{slug}">\n<h2>{match.group(1)}</h2>',
                )
            )
        prepared.append((chunk, replacements))

    nav = (
        '<nav class="toc"><p class="empty">Contents</p><ol>'
        + "".join(links)
        + "</ol></nav>"
    )

    with output.open("w", encoding="utf-8") as stream:
        for position, (chunk, replacements) in enumerate(prepared):
            pieces: list[str] = []
            cursor = 0
            for begin, stop, replacement in replacements:
                pieces.append(chunk[cursor:begin])
                pieces.append(replacement)
                cursor = stop
            pieces.append(chunk[cursor:])
            text = "".join(pieces)
            if position == 0:
                text = text.replace("<main>", "<main>" + nav, 1)
            stream.write(text)
            # Chunks were split at section boundaries; the newline between them
            # is written here so a chunk that already ends with one is not
            # given a second.
            if not text.endswith("\n"):
                stream.write("\n")


def _add_navigation(html: str) -> str:
    """Give every section an id and a nav list, so the file navigates offline.

    The report is one local file: no stylesheet, no script, no font and no image
    is loaded from anywhere. Navigation is in-page anchors and nothing else, so
    it works with the network switched off.
    """

    sections = list(re.finditer(r"<section>\s*<h2>(.*?)</h2>", html, re.S))
    if not sections:
        return html
    links = []
    used: set[str] = set()
    rebuilt = []
    cursor = 0
    for index, match in enumerate(sections, start=1):
        heading = re.sub(r"<[^>]+>", "", match.group(1)).strip()
        slug = re.sub(r"[^a-z0-9]+", "-", heading.lower()).strip("-") or f"section-{index}"
        while slug in used:
            slug = f"{slug}-{index}"
        used.add(slug)
        links.append(f'<li><a href="#{slug}">{escape(heading)}</a></li>')
        rebuilt.append(html[cursor:match.start()])
        rebuilt.append(f'<section id="{slug}">\n<h2>{match.group(1)}</h2>')
        cursor = match.end()
    rebuilt.append(html[cursor:])
    html = "".join(rebuilt)
    nav = (
        '<nav class="toc"><p class="empty">Contents</p><ol>'
        + "".join(links)
        + "</ol></nav>"
    )
    return html.replace("<main>", "<main>" + nav, 1)


def _coverage_warning(coverage: dict) -> str:
    """Say what the unread files could change, not only how many there are."""

    not_analysed = int(coverage.get("files_not_analysed") or 0)
    discovery_only = int(coverage.get("files_discovery_only") or 0)
    if not not_analysed and not discovery_only:
        return ""
    total = int(coverage.get("files_total") or 0)
    percent = coverage.get("coverage_percent", 0)
    by_extension = coverage.get("not_analysed_by_extension") or {}
    reasons = coverage.get("not_analysed_reasons") or {}
    breakdown = ", ".join(
        f"{count} {extension}"
        + (f" ({reasons[extension]})" if extension in reasons else "")
        for extension, count in by_extension.items()
    )
    return (
        '<div class="warning">'
        f"<p><b>{not_analysed} of {total} files were not analysed ({100 - float(percent):.1f}% "
        "of the project).</b> "
        + (f"By extension: {escape(breakdown)}. " if breakdown else "")
        + (
            f"{discovery_only} more "
            + ("file was" if discovery_only == 1 else "files were")
            + " read and identified but no rule analyses it"
            + (". " if discovery_only == 1 else ". ")
            if discovery_only
            else ""
        )
        + "A conclusion that the code is compatible, or that nothing was found, is "
        "not supported by this coverage: no rule could read those files. Treat "
        "every count in this report as a count over the files it read, not over "
        "the project.</p></div>"
    )



def _six_state_html(coverage: dict) -> str:
    """The six gate 1 states, when the report has a manifest behind it.

    The coverage line above is one number. The six states are the same number
    split the way gate 1 splits it, and the subject hash beside them is what a
    reader checks the total against. A source with no manifest has no six states
    and this renders nothing rather than inventing a table for it.
    """
    six = coverage.get("six_state") or {}
    states = six.get("states") or {}
    if not states:
        return ""
    contract = coverage.get("input_contract") or {}
    head = str(contract.get("head") or "")
    subject = str(contract.get("subject_hash") or "")
    line = "Gate 1 states: " + ", ".join(
        f"{escape(str(name))} {count}" for name, count in states.items()
    )
    line += f", over a subject of {six.get('denominator')} file(s)"
    if six.get("pending_count"):
        line += f", {six['pending_count']} pending until the run settles them"
    if head and subject:
        line += (
            f". The inventory is the input manifest's, of the working tree at "
            f"<code>{escape(head[:12])}</code> with subject hash "
            f"<code>{escape(subject[:23])}</code>"
        )
    line += ". The report counts nothing itself."
    return f"<p class=\"coverage\">{line}</p>"


def _graphs_html(report: dict) -> str:
    """The two graphs, drawn, labelled, and honest about what they leave out.

    A reader must be able to tell an import edge from a call edge without being
    told twice, so each diagram is titled with the question it answers and the
    layer it is, and each carries the count it was drawn from and the cap it was
    drawn to.

    The import layer draws only the edges that resolve to a file in this tree.
    An import the engine could not resolve to a file is a module name, and a
    column of module names says nothing about the shape of the tree, so those are
    counted and ranked in the text instead of drawn. They are not called external:
    the engine does not resolve a module of this tree to its file either, and this
    page will not guess which names are the tree's own.
    """

    from collections import Counter

    from blackbox.graphsvg import render

    import_edges = [
        (str(edge.get("source") or ""), str(edge.get("target") or ""))
        for edge in (report.get("dependency_graph") or {}).get("edges", [])
    ]
    edge_rows = (report.get("dependency_graph") or {}).get("edges", [])
    import_total = len(import_edges)
    # An import that matches more than one file is reported once per candidate, so
    # the number of edges and the number of import statements are two different
    # numbers. Both are stated, and neither is presented as the other.
    statements = len({str(edge.get("evidence_id") or edge.get("id")) for edge in edge_rows})
    ambiguous_edges = sum(1 for edge in edge_rows if edge.get("ambiguous"))
    to_file = [(source, target) for source, target in import_edges if target.startswith("file:")]
    to_module = [
        target.split(":", 1)[1]
        for source, target in import_edges
        if target and not target.startswith("file:")
    ]
    module_rank = Counter(to_module).most_common(8)
    modules_named = len(set(to_module))
    ranked = ", ".join(f"{name} ({count})" for name, count in module_rank)
    if modules_named > len(module_rank):
        ranked += f", and {modules_named - len(module_rank)} more modules"

    graph_stats = (report.get("dependency_graph") or {}).get("stats") or {}
    ambiguous = int(graph_stats.get("modules_ambiguous") or 0)
    unplaced = int(graph_stats.get("modules_unplaced") or len(to_module))
    stdlib_unplaced = int(graph_stats.get("modules_unplaced_standard_library") or 0)

    call_graph = report.get("call_graph") or {}
    call_edges = [
        (str(edge.get("caller") or edge.get("source") or ""), str(edge.get("target") or ""))
        for edge in call_graph.get("edges", [])
    ]
    call_total = len(call_edges)

    parts = [
        """    <section id="two-graphs">
        <h2>Two graphs, two questions</h2>
        <p>These are different layers of the same tree, and they are not
        interchangeable. The first says which file needs which file. The second
        says which function calls which. Both drop the prefix their labels share,
        so a row shows the part that differs; the file a name belongs to is in
        the dependency evidence below.</p>"""
    ]

    counts = (
        f"Import edges: {import_total}, from {statements} import statements: an "
        f"import that matches more than one file is one statement and one edge "
        f"per candidate. {len(to_file)} edges resolve to a file in this tree. "
        f"{ambiguous} statements name a module that matches more than one file in "
        f"this tree ({ambiguous_edges} edges), and every candidate is named rather "
        f"than guessed, because picking one of two copies would be an invention. "
        f"{unplaced} name a module that is not in this tree: {escape(ranked)}. "
        f"{stdlib_unplaced} of those are Python standard-library modules, which no "
        f"tree contains; the rest are third-party or otherwise outside it."
    )

    if len(to_file) >= 3:
        import_svg, import_shown, import_nodes = render(to_file)
        parts.append(
            f"""        <h3>Import layer: which file needs which file</h3>
        <p class="empty">One edge per import statement, and one more for each
        additional candidate of an import that matches more than one file. {counts}
        The drawing shows
        {import_shown} of the resolved edges across {import_nodes} files, one edge
        per file before a second from any file. The full list is in the
        machine-readable dependency graph.</p>
        {import_svg}"""
        )
    else:
        parts.append(
            f"""        <h3>Import layer: which file needs which file</h3>
        <p class="empty">One edge per import statement. {counts} Too few of them
        reach a file in this tree to draw. The full list is in the machine-readable
        dependency graph.</p>"""
        )

    if call_total:
        call_svg, call_shown, call_nodes = render(call_edges, max_edges=60)
        unresolved = (call_graph.get("unresolved") or {}).get("count", 0)
        by_reason = (call_graph.get("unresolved") or {}).get("by_reason") or {}
        reasons = ", ".join(f"{name} {count}" for name, count in by_reason.items())
        parts.append(
            f"""        <h3>Call layer: which function calls which</h3>
        <p class="empty">One edge per call this engine could resolve, from the
        caller's qualified name to the definition it reaches. Resolved call
        edges: {call_total}. The drawing shows {call_shown} of them across
        {call_nodes} names, one edge per caller before a second from any caller.
        Names are shortened by dropping whole leading segments, and the cut is
        marked with a leading ellipsis. Unresolved calls, not drawn: {unresolved}
        ({escape(reasons)}). A line here is a call written in the source, not a
        call observed at run time.</p>
        {call_svg}"""
        )
    else:
        parts.append(
            """        <h3>Call layer: which function calls which</h3>
        <p class="empty">No call edge was resolved in this tree, so there is
        nothing to draw. That is a result, not a gap: the call layer reads
        Python, Ruby and Go, and the unresolved calls are counted by reason in the
        machine-readable call graph.</p>"""
        )

    parts.append("    </section>")
    return "\n".join(parts)


def _vb6_dependencies_html(report: dict) -> str:
    """What a VB6 project says it needs, and what this analysis cannot prove.

    A row here is a declaration with its evidence, not an installation. The two
    things a reader would otherwise assume - that the component is installed and
    that it is called at run time - are stated as NOT_PROVEN on every row, and a
    tree with no VB6 project says that instead of showing an empty table that
    reads like a clean result.
    """

    block = report.get("vb6_dependencies") or {}
    stats = block.get("stats") or {}
    rows = block.get("dependencies") or []
    projects = int(stats.get("vb6_project_count") or 0)

    if not projects or not rows:
        return f"""    <section id="vb6-section">
        <h2>VB6 dependencies</h2>
        <p class="empty">No VB6 project is in this tree, so no VB6 dependency was
        identified. That is a result about this tree, not a clean bill: nothing
        here was checked for VB6 components, and a project outside this tree
        would carry its own.</p>
    </section>"""

    by_status = stats.get("by_status") or {}
    statuses = ", ".join(f"{name}: {count}" for name, count in by_status.items() if count)
    with_version = int(stats.get("with_version") or 0)
    with_vendor = int(stats.get("with_vendor") or 0)
    present = int(stats.get("present_in_tree") or 0)

    header = (
        "<tr><th>Name</th><th>Type</th><th>Version</th><th>GUID</th>"
        "<th>ProgID</th><th>In tree</th><th>Status</th><th>Evidence</th></tr>"
    )
    body_rows = []
    not_stated = '<span class="muted">not stated</span>'
    for row in rows[:80]:
        evidence = row.get("evidence") or {}
        where = str(row.get("source_file") or "")
        if evidence.get("line"):
            where += f":{evidence['line']}"
        version = str(row.get("version") or "")
        if version and row.get("version_source"):
            note = " (" + escape(str(row["version_source"])) + ")"
            version += ' <span class="muted">' + note + "</span>"
        body_rows.append(
            "<tr>"
            f"<td>{escape(str(row.get('name') or ''))}</td>"
            f"<td>{escape(str(row.get('identity_type') or ''))}</td>"
            f"<td>{version or not_stated}</td>"
            f"<td>{escape(str(row.get('guid') or ''))}</td>"
            f"<td>{escape(str(row.get('prog_id') or ''))}</td>"
            f"<td>{escape(str(row.get('presence') or ''))}</td>"
            f"<td>{escape(str(row.get('resolution_status') or ''))}</td>"
            f"<td>{escape(where)}</td>"
            "</tr>"
        )
    projects_label = f"{projects} VB6 project file" + ("" if projects == 1 else "s")
    rows_label = f"{len(rows)} dependenc" + ("y" if len(rows) == 1 else "ies")
    shown_note = ""
    if len(rows) > 80:
        shown_note = (
            f" The table shows 80 of {len(rows)} rows; the rest are in the "
            "machine-readable report."
        )

    return f"""    <section id="vb6-section">
        <h2>VB6 dependencies</h2>
        <p class="empty">{projects_label} in this tree, {rows_label} declared or
        carried: {escape(statuses)}. With a version and the source that states it:
        {with_version}. With a vendor: {with_vendor}. Naming an artefact that is
        in this tree: {present}. A version or a vendor appears only where a source
        states it, with the source named.
        <strong>Installation and run-time reachability are NOT_PROVEN on every
        row</strong>: a project reference says the project needs the component, and
        proves neither that it is installed nor that it is called. A row whose
        artefact is absent from this tree is not a component missing from the
        machine.{shown_note}</p>
        <table>{header}{''.join(body_rows)}</table>
    </section>"""


def _gaps_html(report: dict) -> str:
    """The capability gap record, the sniffed identities, and the limits."""

    gaps = report.get("capability_gaps") or {}
    gap_rows = [
        [
            str(gap.get("extension")),
            str(gap.get("count")),
            (", ".join(
                f"{kind} ({count})" for kind, count in (gap.get("kinds") or {}).items()
            )),
            "yes" if gap.get("worth_an_adapter") else "no",
            str(gap.get("note") or ""),
        ]
        for gap in gaps.get("gaps") or []
    ]
    next_adapter = gaps.get("next_adapter")
    next_line = (
        f"<p><b>Next adapter, from the evidence:</b> "
        f"{escape(str(next_adapter.get('target')))} "
        f"({next_adapter.get('files')} file(s)). "
        f"{escape(str(next_adapter.get('why')))}</p>"
        if next_adapter
        else "<p><b>Next adapter, from the evidence:</b> none. Every file was "
        "read, or read and accounted for as a type with nothing to analyse.</p>"
    )

    sniffed_rows = [
        [
            str(item.get("path")),
            str(item.get("kind")),
            str(item.get("evidence")),
        ]
        for item in report.get("sniffed_unknowns") or []
    ]

    limit_rows = [
        [
            str(item.get("language")),
            str(item.get("files")),
            str(item.get("analysed")),
            str(item.get("maturity")),
            str(item.get("what_a_zero_means")),
        ]
        for item in report.get("adapter_limits") or []
    ]

    pipeline_rows = [
        [
            str(item.get("stage")),
            f"<b>{escape(str(item.get('status')))}</b>",
            str(item.get("what_it_produces")),
        ]
        for item in report.get("pipeline") or []
    ]

    return (
        f"<p>Files analysed: {gaps.get('files_analysed', 0)} of "
        f"{gaps.get('files_total', 0)} ({gaps.get('coverage_percent', 0)}%). "
        "The files that were not analysed are listed below with what they turned "
        "out to be, so the next adapter is chosen from evidence.</p>"
        + _table(
            ["Extension", "Files", "What they turned out to be", "Worth an adapter", "Note"],
            gap_rows,
            raw_columns={3},
            empty_text="Every file was analysed.",
        )
        + next_line
        + "<h3>What each unidentified file turned out to be</h3>"
        + _table(
            ["File", "Identified as", "Evidence"],
            sniffed_rows,
            empty_text="No file needed identifying by content.",
        )
        + "<h3>Per-adapter limits: what a zero count means</h3>"
        + _table(
            ["Language", "Files", "Analysed", "Adapter", "What a zero count means"],
            limit_rows,
            empty_text="No file was inventoried.",
        )
        + "<h3>The pipeline, and which stages are built</h3>"
        + _table(
            ["Stage", "Status", "What it produces"],
            pipeline_rows,
            raw_columns={1},
            empty_text="No stage is built.",
        )
    )


def _dependence_cell(dependence: dict | None) -> str:
    """One key read's consequence, in the shortest honest form."""

    if not dependence:
        return "not stated"
    absent = str(dependence.get("absent_value") or "unknown")
    consumer = str(dependence.get("consumer") or "unknown")
    line = dependence.get("line") or ""
    then = str(dependence.get("then") or "")
    on_absent = str(dependence.get("on_absent") or "unknown")
    parts = [f"absent gives {absent}", f"then {consumer}"]
    if line:
        parts[-1] += f" at line {line}"
    if then:
        parts.append(f"then {then}")
    parts.append(on_absent)
    return "; ".join(parts)


def _refusal_html(report: dict[str, Any]) -> str:
    """A refused run says so before anything else on the page."""

    refused = report.get("refused") or []
    if not refused:
        return ""
    rows = "".join(
        f"<li><b>{escape(str(item.get('budget')))}</b>: observed "
        f"{'at least ' if item.get('observed_is_at_least') else ''}"
        f"{escape(str(item.get('observed')))}, bound "
        f"{escape(str(item.get('limit')))}"
        f"{' (' + escape(str(item.get('stage'))) + ')' if item.get('stage') else ''}. "
        f"{escape(str(item.get('reason') or ''))}</li>"
        for item in refused
    )
    return (
        '<div class="warning"><b>This run was refused.</b> The tree crossed a run '
        "budget, so the run stopped, its conclusions were discarded and the verdict "
        "is <code>cannot_determine</code> - not that the system is sound. "
        f"<ul>{rows}</ul>"
        "Raise the bound, or run with `--allow-over-budget` naming the budget, and "
        "the report will carry that permission.</div>"
    )


def _answer_html(report: dict[str, Any]) -> str:
    """Gate 9's answer, at the top of the page: conclusion, panels, sources.

    The IR is built by the engine from this report - nothing here is authored -
    and every panel that states an answer points at a numbered source a reader
    can open.
    """

    from blackbox.answer import AnswerWithoutEvidence, build_answer

    try:
        answer = build_answer(report)
    except AnswerWithoutEvidence as exc:  # pragma: no cover - the builder downgrades first
        return f'<p class="empty">The answer was refused: {escape(str(exc))}</p>'

    panels = ""
    for position, panel in enumerate(answer["panels"], start=1):
        if panel["state"] == "answered":
            cited = ", ".join(str(number) for number in panel["sources"])
            panels += (
                '<article class="panel">'
                f'<h3>{position}. {escape(str(panel["label"]))}</h3>'
                f'<p>{escape(str(panel["answer"]))}</p>'
                f'<p class="citation">Sources: {escape(cited)}</p>'
                "</article>"
            )
        else:
            panels += (
                '<article class="panel panel-unknown">'
                f'<h3>{position}. {escape(str(panel["label"]))}</h3>'
                f'<p class="empty">Not answered: {escape(str(panel.get("reason") or ""))}</p>'
                "</article>"
            )

    sources = ""
    for row in answer["sources"]:
        excerpt = (
            f'<br><span class="empty">{escape(str(row["excerpt"]))}</span>'
            if row.get("excerpt")
            else ""
        )
        sources += (
            f'<li value="{int(row["number"])}"><code>'
            f'{escape(str(row["file"]))}:{escape(str(row["line"]))}</code>'
            f"{excerpt}</li>"
        )

    tree = answer.get("tree") or {}
    subject = escape(str(tree.get("subject_hash") or ""))
    schema = escape(str(tree.get("schema_version") or ""))
    boundary = escape(str(tree.get("boundary") or ""))
    tree_line = (
        '<p class="empty">Tree: '
        + subject
        + " ("
        + schema
        + "), boundary "
        + boundary
        + ".</p>"
        if tree.get("subject_hash")
        else ""
    )
    conclusion = escape(str(answer["conclusion"]))
    answered_count = escape(str(answer["answered"]))
    not_answered_count = escape(str(answer["not_answered"]))
    panel_count = len(answer["panels"])
    return (
        '<p class="conclusion">'
        + conclusion
        + "</p>"
        + '<div class="panels">'
        + panels
        + "</div>"
        + '<h3>Sources</h3><ol class="sources">'
        + sources
        + "</ol>"
        + '<p class="empty">'
        + answered_count
        + " of "
        + str(panel_count)
        + " questions answered, "
        + not_answered_count
        + " not answered. A question the report cannot answer is named as such and "
        "cites nothing.</p>"
        + tree_line
    )


def _perspective_html(report: dict[str, Any]) -> str:
    """The perspective section: the questions asked, the lines cited, the refusals.

    The refusals are printed before the conclusions, because the point of the
    section is that a perspective never speaks for the code: a reader who sees
    two conclusions and stops has read a page that withheld a third, and this
    order makes that impossible to do by scrolling.
    """

    section = report.get("perspective_review") or {}
    perspectives = section.get("perspectives") or []
    if not perspectives:
        return (
            '<p class="empty">No perspective record was loaded for this run, so no '
            "reviewer's questions were asked. A report with no perspective is "
            "unchanged by this layer.</p>"
        )

    sources = {row["number"]: row for row in section.get("sources") or []}

    def cite(numbers: list[int]) -> str:
        # The numbers are the answer's own source list, built from the same rows by
        # the same function, so a reader compares the two sections by number and
        # not by looking a place up twice.
        listed = [str(number) for number in numbers if number in sources]
        return f'<span class="citation">Sources: {escape(", ".join(listed))}</span>'

    refused = section.get("refusals") or []
    body = ""
    if refused:
        body += '<h3>Refused: a conclusion the run could not stand behind</h3><ul class="panels">'
        for refusal in refused:
            missing = refusal.get("missing") or {}
            body += (
                "<li>"
                f'<b>{escape(str(refusal.get("perspective")))}</b>'
                f' / <code>{escape(str(refusal.get("question")))}</code><br>'
                f'<span class="empty">{escape(str(refusal.get("ask") or ""))}</span><br>'
                f'Would have concluded: <i>{escape(str(refusal.get("would_have_concluded") or ""))}</i>'
                f'<br><span class="empty">Withheld because nothing in this run '
                f'locates it: {escape(str(missing.get("rows_matched")))} row(s) matched '
                f'in {escape(", ".join(missing.get("sections_searched") or []))}, '
                f'{escape(str(missing.get("rows_with_a_location")))} of them carry a '
                "file and a line.</span></li>"
            )
        body += "</ul>"

    for record in perspectives:
        heading = (
            f'<h3>{escape(str(record.get("title") or record.get("id")))}'
            f' <span class="empty">({escape(str(record.get("id")))})</span></h3>'
        )
        if record.get("state") != "invoked":
            body += heading + (
                '<p class="empty">Not invoked: '
                + escape(str(record.get("reason") or ""))
                + "</p>"
            )
            continue
        body += heading + '<ul class="panels">'
        for question in record.get("questions") or []:
            state = str(question.get("state"))
            if state == "answered":
                body += (
                    f'<li><b>{escape(str(question.get("ask")))}</b><br>'
                    f'{cite(question.get("sources") or [])}</li>'
                )
            elif state == "not asked":
                body += (
                    f'<li><b>{escape(str(question.get("ask")))}</b><br>'
                    f'<span class="empty">Not asked: '
                    f'{escape(str(question.get("reason") or ""))}</span></li>'
                )
            else:
                body += (
                    f'<li><b>{escape(str(question.get("ask")))}</b><br>'
                    f'<span class="empty">{escape(state.capitalize())}: '
                    f'{escape(str(question.get("reason") or ""))}</span></li>'
                )
        body += "</ul>"

    conclusions = section.get("conclusions") or []
    if conclusions:
        body += '<h3>What a perspective concluded, beside the line it rests on</h3><ul class="panels">'
        for conclusion in conclusions:
            body += (
                f'<li>{escape(str(conclusion.get("statement")))}'
                f'<br><span class="empty">{escape(str(conclusion.get("rests_on")))}</span>'
                f'<br>{cite(conclusion.get("sources") or [])}</li>'
            )
        body += "</ul>"

    body += (
        '<p class="empty">A perspective shapes what is looked for and how it is '
        "asked. Every conclusion above is a sentence the record supplied, printed "
        "beside the rows of this run that stand behind it, and a question the run "
        "could not locate an answer to was refused rather than answered. Nothing "
        "in this section adds or changes a finding.</p>"
    )
    return body


def _business_rules_html(report: dict[str, Any]) -> str:
    """The candidates as a list, grouped by file, in source order.

    A list, not a diagram: no columns, no links between neighbours, and no claim
    that one candidate leads to the next. Each row carries the pattern it matched,
    the line it matched at, and where it sits - in its file and in the tree - so a
    reader can tell a first row from a third without counting.
    """

    section = report.get("business_rules") or {}
    rows = section.get("rows") or []
    if not rows:
        return (
            '<p class="empty">No business-rule candidate matched in this tree. '
            "That means no pattern matched, not that the tree holds no rules."
            "</p>"
        )

    examined = section.get("examined") or {}
    counts = ", ".join(
        f"{escape(str(name))} {count}"
        for name, count in sorted((section.get("by_type") or {}).items())
    )
    header = (
        '<p class="empty">'
        + escape(str(section.get("candidates")))
        + " candidates across "
        + escape(str(section.get("files_with_candidates")))
        + " files"
        + (
            f", from {escape(str(examined.get('files')))} files and "
            f"{escape(str(examined.get('lines')))} lines examined"
            if examined
            else ""
        )
        + (f" ({escape(counts)})." if counts else ".")
        + "</p>"
    )

    body = ""
    current = None
    for row in rows:
        if row["file"] != current:
            if current is not None:
                body += "</ul>"
            current = row["file"]
            body += (
                f'<h3>{escape(str(row["file"]))}</h3><ul class="candidates">'
            )
        body += (
            "<li>"
            f'<span class="candidate-rank">{escape(str(row["rank_in_file"]))} of '
            f'{escape(str(row["count_in_file"]))} in the file, out of '
            f'{escape(str(row["total_in_tree"]))} in the tree</span>'
            f' <b>{escape(str(row["pattern"]))}</b>'
            f' <code>{escape(str(row["cited"]))}</code>'
            + (
                f'<br><span class="empty">{escape(str(row["excerpt"]))}</span>'
                if row.get("excerpt")
                else ""
            )
            + "</li>"
        )
    if current is not None:
        body += "</ul>"

    omitted = section.get("omitted") or 0
    bound_line = (
        '<p class="empty">These are the first '
        + escape(str(section.get("shown")))
        + " ordered by file and source, not a representative sample: "
        + escape(str(omitted))
        + " further candidates are omitted. The bound is "
        + escape(str(section.get("bound")))
        + ", named `rule_candidates` in the limits register.</p>"
        if omitted
        else '<p class="empty">Every candidate in this tree is listed, ordered by '
        "file and source. The bound is "
        + escape(str(section.get("bound")))
        + ", named `rule_candidates` in the limits register, and it was not "
        "reached.</p>"
    )
    return header + body + bound_line + f'<p class="empty">{escape(str(section.get("note") or ""))}</p>'


def _trace_html(report: dict[str, Any]) -> str:
    """The recorded events, in order, as a sequence a reader can check.

    A waterfall is normally a picture of time. This trace format records events
    and not timings, so what is drawn is the order the events ran in and the page
    says so in the same breath as the drawing. Each row is a location the trace
    recorded executing, which is the one thing static analysis cannot state.
    """

    waterfall = report.get("trace_waterfall") or {}
    if not waterfall.get("available"):
        return (
            '<p class="empty">'
            + escape(str(waterfall.get("why_not") or "no trace was supplied"))
            + "</p>"
        )

    rows = waterfall.get("rows") or []
    total = max(len(rows), 1)
    body = ""
    for row in rows:
        offset = round(100 * (int(row["index"]) - 1) / total, 1)
        body += (
            "<tr>"
            f"<td>{int(row['index'])}</td>"
            f"<td>{escape(str(row['file']))}:{escape(str(row['line']))}</td>"
            '<td><span class="trace-track">'
            f'<span class="trace-bar" style="margin-left:{offset}%"></span>'
            "</span></td>"
            f"<td>{escape(str(row['state']))}</td>"
            "</tr>"
        )
    coverage = waterfall.get("coverage") or {}
    coverage_line = ""
    if coverage:
        named = list(coverage.get("watched") or [])
        watched = (
            ", ".join(named)
            if named
            else (
                "the trace does not declare which files it watched, so its coverage "
                "is not stated by the file itself"
            )
        )
        coverage_line = (
            f'<p class="empty">Watched: {escape(watched)}. '
            f"Complete: {'yes' if coverage.get('complete') else 'no'}"
            + (
                "."
                if named
                else " - without a declared watch set, the absence of an event is "
                "not evidence that a line did not run."
            )
            + (
                f" Limits: {escape(str(coverage.get('limits')))}."
                if coverage.get("limits")
                else ""
            )
            + "</p>"
        )
    truncation = (
        f'<p class="empty">Showing the first {len(rows)} of '
        f"{escape(str(waterfall.get('records')))} recorded events.</p>"
        if waterfall.get("truncated")
        else ""
    )
    return (
        f'<p class="empty">{escape(str(waterfall.get("note") or ""))}</p>'
        '<div class="table-wrap"><table class="trace-table"><thead><tr>'
        "<th>#</th><th>Location</th><th>Position in the run</th><th>State</th>"
        f"</tr></thead><tbody>{body}</tbody></table></div>"
        + truncation
        + coverage_line
    )


def _data_file_keys_html(report: dict) -> str:
    """The data files, the keys they define, and the code that reads them."""

    section = report.get("data_file_keys") or {}
    if not section:
        return "<p>No data-file section was built for this run.</p>"

    stats = section.get("stats") or {}
    reader_rows = [
        [
            str(row.get("data_file")),
            str(row.get("function")),
            f"{row.get('file')}:{row.get('line')}",
            str(len(row.get("keys") or [])),
            ", ".join(item.get("entry_point", "") for item in row.get("entry_points") or [])
            or "none resolved",
        ]
        for row in section.get("readers") or []
    ]
    key_rows = [
        [
            str(row.get("data_file")),
            str(key.get("key")),
            str(row.get("function")),
            str(key.get("line")),
            str(key.get("binding")),
            _dependence_cell(key.get("dependence")),
        ]
        for row in section.get("readers") or []
        for key in row.get("keys") or []
    ]
    unread_rows = [
        [
            str(row.get("data_file")),
            str(row.get("keys_total")),
            str(row.get("keys_read")),
            str(row.get("keys_read_through_a_parent")),
            str(row.get("unread_count")),
        ]
        for row in section.get("unread") or []
    ]
    limits = "".join(f"<li>{escape(str(item))}</li>" for item in section.get("limits") or [])

    return (
        f"<p>Data files in this tree: <b>{stats.get('data_files', 0)}</b>. Keys they "
        f"define: <b>{stats.get('keys', 0)}</b>. Keys the code reads: "
        f"<b>{stats.get('keys_read', 0)}</b>, plus "
        f"<b>{sum(row.get('keys_read_through_a_parent') or 0 for row in section.get('unread') or [])}</b> "
        "under a key the code reads and selects at run time. "
        f"Reader functions: <b>{stats.get('reader_functions', 0)}</b>. "
        f"Key reads whose document could not be traced: "
        f"<b>{stats.get('key_reads_unattached', 0)}</b>"
        + (
            " ("
            + ", ".join(
                f"{count} {cause}"
                for cause, count in (stats.get("key_reads_unattached_by_cause") or {}).items()
            )
            + ")"
            if stats.get("key_reads_unattached_by_cause")
            else ""
        )
        + ". "
        "Of the key reads, the consequence of a missing or wrong value is stated for "
        f"<b>{stats.get('dependence_known', 0)}</b> and left unknown for "
        f"<b>{stats.get('dependence_unknown', 0)}</b>, because the value leaves the "
        "statement for a call this layer cannot follow.</p>"
        + _table(
            ["Data file", "Read by", "Site", "Keys read", "Entry point"],
            reader_rows,
            empty_text="No code in this tree reads a key of a data file.",
        )
        + "<h3>Every key read, with the function and line</h3>"
        + _table(
            ["Data file", "Key", "Function", "Line", "Read from", "Missing or wrong"],
            key_rows,
            empty_text="No key read was attached to a data file.",
        )
        + "<h3>Per file: keys defined, keys read, keys under a read key, keys unread</h3>"
        + _table(
            ["Data file", "Keys", "Read", "Under a read key", "Unread"],
            unread_rows,
            empty_text="No data file was found.",
        )
        + "<h3>What this section does not do</h3><ul>" + limits + "</ul>"
    )


def _criteria_html(report: dict) -> str:
    """The six criteria, each met, partial or not met, with the measured reason."""

    criteria = report.get("criteria_status") or []
    if not criteria:
        return ""
    rows = [
        [
            str(item.get("number")),
            escape(str(item.get("criterion") or "")),
            f"<b>{escape(str(item.get('status') or '').upper())}</b>",
            escape(str(item.get("answered") or "")),
            escape(str(item.get("reason") or "")),
        ]
        for item in criteria
    ]
    trace = (report.get("analysis") or {}).get("execution_trace") or None
    evidence_line = (
        f"<p>Execution evidence: trace <code>{escape(str(trace.get('path')))}</code>, "
        f"{trace.get('records')} record(s) over {trace.get('files')} file(s), "
        f"sha256 {escape(str(trace.get('sha256'))[:16])}.</p>"
        if trace
        else "<p>Execution evidence: none supplied. Every estimate in this report "
        "rests on static analysis alone, which is why the likelihood criterion "
        "stays partial.</p>"
    )
    partial = [item for item in criteria if item.get("status") != "met"]
    banner = (
        "<p><b>This report is not a statement of completeness.</b> "
        + (
            f"{len(partial)} of the {len(criteria)} criteria "
            + ("is" if len(partial) == 1 else "are")
            + " not met in full: "
            + ", ".join(
                f"{item.get('criterion')} ({item.get('status')})" for item in partial
            )
            + "."
            if partial
            else "All six criteria are met on this project."
        )
        + "</p>"
    )
    return banner + evidence_line + _table(
        ["#", "Criterion", "Status", "Answered", "Why"],
        rows,
        raw_columns={2},
        empty_text="No criterion was assessed.",
    )


def _six_question_html(report: dict) -> str:
    """One row per finding: which of the six it answers, and what is UNKNOWN."""

    check = report.get("six_question_check") or {}
    rows = check.get("rows") or []
    if not rows:
        return ""
    labels = (
        ("problem", "problem"),
        ("evidence", "evidence"),
        ("probability", "probability"),
        ("impact", "impact"),
        ("priority", "priority"),
        ("justification", "why"),
    )
    table_rows = []
    for row in rows:
        answers = row.get("answers") or {}
        cells = [
            "answered" if answers.get(key) else "<b>UNKNOWN</b>"
            for key, _ in labels
        ]
        missing = "; ".join(
            f"{item.get('field')}: {item.get('reason')}"
            for item in row.get("missing") or []
        )
        table_rows.append(
            [escape(str(row.get("finding_id") or ""))]
            + cells
            + [f"{row.get('answered')} of 6", escape(missing) or "nothing is UNKNOWN"]
        )
    total = check.get("total") or len(rows)
    all_six = check.get("all_six") or 0
    return (
        f'<p><b>{all_six} of {total} findings answer all six questions.</b> '
        f"{total - all_six} do not, and the row says which field is UNKNOWN and "
        "why. UNKNOWN is an answer, not a gap: it says the evidence for that field "
        "does not exist in this analysis, rather than filling it with a guess.</p>"
        + _table(
            ["Finding"]
            + [label for _, label in labels]
            + ["Answered", "What is UNKNOWN, and why"],
            table_rows,
            raw_columns=set(range(1, 7)),
            empty_text="No finding to check.",
        )
    )


def _check_provenance(report: dict[str, Any]) -> None:
    """Refuse a report whose numbers do not all resolve to a provenance entry."""

    from blackbox import provenance

    block = report.get("provenance") or {}
    problems = provenance.validate_block(block)
    problems.extend(
        provenance.validate_measurements(
            block,
            report.get("measurements") or [],
            expected=provenance.numeric_keys(report),
        )
    )
    problems.extend(
        provenance.validate_measurements(block, report.get("capability_measurements") or [])
    )
    if problems:
        raise ValueError("the report's provenance does not hold: " + "; ".join(problems[:5]))


def _with_provenance(
    report: dict[str, Any], rows: list[dict[str, Any]], provenance_id: str
) -> list[dict[str, Any]]:
    from blackbox.provenance import csv_projection

    projection = csv_projection(report.get("provenance") or {}, provenance_id)
    return [{**row, **projection} for row in rows]


def _measurement_index(report: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(row.get("key") or ""): row for row in report.get("measurements") or []}


def _provenance_id_for(report: dict[str, Any], key: str) -> str:
    row = _measurement_index(report).get(key)
    return str(row.get("provenance_id") or "") if row else ""


def _state_text(state: str) -> str:
    return escape(state.replace("_", " "))


def _source_line(entry: dict[str, Any]) -> str:
    """One line naming where a number came from, written once per entry."""

    source = entry.get("source") or {}
    state = entry.get("state")
    if state == "measured_this_run":
        manifest_hash = str(source.get("manifest_sha256") or "")
        checkout = (
            f"commit {str(source.get('commit'))[:7]}"
            + (" (dirty)" if source.get("dirty") else "")
            if source.get("commit")
            else "no checkout"
        )
        digests = source.get("digests") or {}
        return (
            f"manifest {manifest_hash[:12]}, {checkout}, "
            f"engine {source.get('engine_version')} at "
            f"{str(source.get('engine_commit') or '')[:7]}, "
            f"analyser {', '.join(sorted(str(item.get('digest')) for item in digests.values())) or 'not recorded'}, "
            f"measured {source.get('measured_at')}"
        )
    if state in ("carried_verified", "stale"):
        return (
            f"{source.get('tree')} at {str(source.get('commit') or '')[:7]}, "
            f"engine {source.get('engine_version')} at "
            f"{str(source.get('engine_commit') or '')[:7]}, "
            f"measured {source.get('measured_at')}"
        )
    return str(source.get("tree") or "nothing recorded")


def _why_text(entry: dict[str, Any]) -> str:
    from blackbox.provenance import REASONS, _short

    reasons = list(entry.get("reasons") or [])
    if reasons:
        return "; ".join(REASONS.get(reason, reason) for reason in reasons)
    invalidators = list(entry.get("invalidated_by") or [])
    if invalidators:
        return "; ".join(
            f"{item.get('what')} changed: {_short(str(item.get('was')))} to "
            f"{_short(str(item.get('now')))}"
            for item in invalidators
        )
    moved = entry.get("engine_moved")
    if moved:
        # Information, not an invalidator: the commit moved and the analyser did
        # not, so the number is still the measurement it was.
        return (
            f"the engine commit moved from {_short(str(moved.get('was')))} to "
            f"{_short(str(moved.get('now')))} and the analyser digest did not change"
        )
    return ""


def _metric_card(report: dict[str, Any], label: str, value: Any, key: str) -> str:
    """One card in the strip, with the state of the number it prints.

    An unverified number is not printed at all: the card says so and prints the
    reason, because a number with no provenance is worse than no number.
    """

    from blackbox.provenance import describe

    block = report.get("provenance") or {}
    info = describe(block, _provenance_id_for(report, key))
    state = str(info["state"])
    if info["value_allowed"]:
        body = f"<strong>{value}</strong>"
    else:
        body = '<strong class="empty">not printed</strong>'
    note = escape(str(info["text"]))
    return f"""
        <article class="metric">
            <span>{escape(label)}</span>
            {body}
            <small class="state-{escape(state)}">{_state_text(state)}: {note}</small>
        </article>
        """


def _provenance_html(report: dict[str, Any]) -> str:
    """The block once, the states, and the capability numbers it classifies."""

    from blackbox.provenance import STATE_MEANINGS, describe

    block = report.get("provenance") or {}
    entries = list(block.get("entries") or [])
    if not entries:
        return (
            '<p class="empty">This report carries no provenance block, so no number '
            "in it can be traced to a measurement and none is printed above.</p>"
        )

    states = _table(
        ["State", "What it says"],
        [[state, STATE_MEANINGS.get(state, "")] for state in STATE_MEANINGS],
    )
    entry_rows = [
        [
            entry.get("provenance_id"),
            entry.get("state"),
            entry.get("subject"),
            _source_line(entry),
            _why_text(entry) or str(entry.get("note") or ""),
        ]
        for entry in entries
    ]
    entries_table = _table(
        ["Provenance", "State", "What it is about", "Where it came from", "Why"],
        entry_rows,
        empty_text="The block carries no entry.",
        table_class="prov-table",
    )

    capability = list(report.get("capability_measurements") or [])
    if capability:
        capability_rows = []
        for item in capability:
            info = describe(block, str(item.get("provenance_id") or ""))
            numerator = item.get("numerator")
            denominator = item.get("denominator")
            unit = escape(str(item.get("unit") or ""))
            if not info["value_allowed"] or numerator is None:
                printed = "not printed"
            elif denominator is None:
                printed = f"{numerator} {unit}"
            else:
                printed = f"{numerator} of {denominator} {unit}"
            capability_rows.append(
                [
                    item.get("key"),
                    printed,
                    info["state"],
                    str(info["text"]),
                ]
            )
        capability_table = _table(
            ["Number", "Value", "State", "Why"], capability_rows
        )
    else:
        capability_table = '<p class="empty">This engine carries no recorded measurement.</p>'

    return f"""
        <p class="empty">Every number in this report references one entry below by
        its id. The entry is written once, so the tree, the commit and the date are
        not repeated beside each number, and a number with no provenance is not
        printed at all.</p>
        {states}
        {entries_table}
        <p class="empty">What this engine has measured about itself. A stale number
        is old, not unknown: it keeps its value and names what moved. An unverified
        one is not printed, and the reason stands where the value would be.</p>
        {capability_table}
        """


def _truncation_note(total: int, shown: int, noun: str) -> str:
    """Say so when a table shows fewer rows than the summary counts."""
    if total <= shown:
        return ""
    return (
        f'<p class="empty">Showing the first {shown} of {total} {noun}s in this '
        f"table. The count in the summary is the full {total}; the table is "
        "truncated for size, and the remaining rows are in report.json.</p>"
    )


def _table(
    headers: list[str],
    rows: list[list[Any]],
    empty_text: str = "No findings",
    raw_columns: set[int] | None = None,
    table_class: str = "",
) -> str:
    raw_columns = raw_columns or set()
    head = "".join(f"<th>{escape(str(item))}</th>" for item in headers)
    body = ""

    for row in rows:
        cells = "".join(
            "<td>"
            + (
                str(value if value is not None else "")
                if index in raw_columns
                else escape(str(value if value is not None else ""))
            )
            + "</td>"
            for index, value in enumerate(row)
        )
        body += f"<tr>{cells}</tr>"

    if not rows:
        body = (
            f'<tr><td colspan="{len(headers)}" class="empty">'
            f"{escape(empty_text)}</td></tr>"
        )

    class_attr = f' class="{table_class}"' if table_class else ""
    return (
        f'<div class="table-wrap"><table{class_attr}>'
        f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody>"
        "</table></div>"
    )

def write_html(
    report: dict[str, Any], output: Path, already_redacted: bool = False
) -> None:
    if not already_redacted:
        report = redact_tree(report)
    summary = report["summary"]

    # Each card names the measurement it prints, so the page can show the
    # number's provenance state beside it instead of repeating the tree, the
    # commit and the date under every one.
    metrics = [
        ("Files", summary["total_files"], "summary.total_files"),
        ("Legacy files", summary["legacy_files"], "summary.legacy_files"),
        ("Dependencies", summary["dependencies"], "summary.dependencies"),
        ("Symbols", summary["symbols"], "summary.symbols"),
        ("Compatibility findings", summary["compatibility_findings"], "summary.compatibility_findings"),
        ("Risks", summary["risks"], "summary.risks"),
        ("Graph edges", summary.get("graph_edges", 0), "summary.graph_edges"),
        ("Evidence items", summary.get("evidence_items", 0), "summary.evidence_items"),
        ("Ranked findings", summary.get("priority_items", 0), "summary.priority_items"),
        *(
            [
                (
                    "Of those, occurrences of the same content",
                    summary.get("finding_occurrences"),
                    "summary.finding_occurrences",
                )
            ]
            if summary.get("finding_occurrences")
            else []
        ),
    ]
    coverage_block = report.get("coverage") or {}
    if coverage_block:
        metrics.append(
            (
                "Coverage",
                f"{coverage_block.get('files_analysed', 0)} of "
                f"{coverage_block.get('files_total', 0)} files "
                f"({coverage_block.get('coverage_percent', 0)}%)",
                "coverage.coverage_percent",
            )
        )

    coverage = report.get("coverage") or {}
    if coverage:
        not_analysed = coverage.get("files_not_analysed", 0)
        total = coverage.get("files_total", 0)
        coverage_html = (
            f"<p class=\"coverage\">Coverage: {coverage.get('files_analysed', 0)} of {total} "
            f"files were analysed for symbols and dependencies. "
            + (
                f"{not_analysed} were not analysed "
                f"({coverage.get('unknown_format', 0)} unrecognised format, "
                f"{coverage.get('unreadable', 0)} unreadable, "
                f"{coverage.get('analysis_errors', 0)} analysis errors). "
                if not_analysed
                else "Every file was analysed. "
            )
            + "No runtime was executed and no accuracy measurement exists."
            "</p>"
            + _six_state_html(coverage)
            + _coverage_warning(coverage)
        )
    else:
        coverage_html = ""

    metric_html = "".join(
        _metric_card(report, label, value, key) for label, value, key in metrics
    )

    languages = _table(
        ["Technology", "Files"],
        [[name, count] for name, count in summary["languages"].items()],
    )

    dependencies = _table(
        ["Source", "Target", "Type", "Language", "Confidence"],
        [
            [
                item["source"],
                item["target"],
                item["dependency_type"],
                item["language"],
                item["confidence"],
            ]
            for item in report["dependencies"][:1000]
        ],
    ) + _truncation_note(len(report["dependencies"]), 1000, "dependency")

    compatibility = _table(
        [
            "Finding",
            "Technology",
            "Severity",
            "File",
            "Line",
            "Occurrences",
            "Recommendation",
        ],
        [
            [
                item["title"],
                item["technology"],
                item["severity"],
                item["evidence"]["file"],
                item["evidence"]["line"],
                item.get("occurrences", 1),
                item["recommendation"],
            ]
            for item in report["compatibility"][:1000]
        ],
        empty_text="No compatibility finding matched.",
    ) + _truncation_note(len(report["compatibility"]), 1000, "compatibility finding")

    rules = (report.get("coverage") or {}).get("compatibility_rules") or {}
    compat_rules_html = ""

    if rules:
        def _languages(entries: list[dict[str, Any]]) -> str:
            if not entries:
                return "none"
            return ", ".join(
                f"{item['language']} ({item['files']} "
                f"{'file' if item['files'] == 1 else 'files'})"
                for item in entries
            )

        limited_or_uncovered = bool(rules.get("limited") or rules.get("uncovered"))
        css = ' class="warning"' if limited_or_uncovered else ""
        compat_rules_html = f"""
        <div{css}>
            <p>
                <b>Rule coverage.</b>
                Targeted: {escape(_languages(rules.get("targeted", [])))}.
                Limited: {escape(_languages(rules.get("limited", [])))}.
                No rules: {escape(_languages(rules.get("uncovered", [])))}.
            </p>
            <p>{escape(str(rules.get("note", "")))}</p>
        </div>
        """

    risks = _table(
        [
            "ID",
            "Risk",
            "Category",
            "Priority",
            "Business impact",
            "Severity",
            "Likelihood of materialising (from execution evidence)",
            "Match confidence (the rule, not the evidence)",
            "Recommendation",
            "Owner action",
        ],
        [
            [
                item.get("id", ""),
                item["title"],
                item.get("category", ""),
                item.get("priority", ""),
                _impact_cell(item),
                item["severity"],
                item["likelihood"],
                item["confidence"],
                item["recommendation"],
                item.get("owner_action", ""),
            ]
            for item in report["risks"]
        ],
        raw_columns={4},
    )

    if report["risks"]:
        risk_html = risks
    else:
        risk_html = (
            "<p>No risk was raised from the evidence collected. That is a statement "
            "about what was checked, not a clean bill of health: see coverage above "
            "for what was not analysed.</p>"
        )

    actions_by_risk: dict[str, list[str]] = {}
    for action in report.get("actions") or (report.get("roadmap") or {}).get(
        "actions"
    ) or []:
        for risk_id in action.get("risk_ids") or []:
            actions_by_risk.setdefault(str(risk_id), []).append(
                str(action["action_id"])
            )

    index = report.get("evidence_index") or {}
    findings_index = index.get("findings") or {}
    ids_at: dict[tuple[Any, Any], list[str]] = {}
    ids_by_title: dict[tuple[Any, Any, Any], list[str]] = {}
    for finding_id, finding in findings_index.items():
        key = (finding.get("file"), finding.get("line"))
        ids_at.setdefault(key, []).append(finding_id)
        if finding.get("title"):
            ids_by_title.setdefault((finding["title"],) + key, []).append(finding_id)

    def _finding_ids(evidence: dict[str, Any]) -> list[str]:
        location = (evidence.get("file"), evidence.get("line"))
        title = evidence.get("title")
        if title:
            named = ids_by_title.get((title,) + location)
            if named:
                return named
        located = ids_at.get(location, [])
        own = [
            finding_id
            for finding_id in located
            if (findings_index.get(finding_id) or {}).get("source") == "risk evidence"
        ]
        return own or located

    evidence_blocks: list[str] = []
    for item in report["risks"]:
        rows = []
        for evidence in item.get("evidence") or []:
            if not evidence.get("file"):
                continue
            uses = evidence.get("uses") or []
            rows.append(
                [
                    ", ".join(sorted(_finding_ids(evidence))),
                    f"{evidence.get('file')}:{evidence.get('line')}",
                    evidence.get("excerpt") or "",
                    (
                        f"{len(uses)} use site(s): "
                        + ", ".join(
                            f"{evidence.get('file')}:{use.get('line')}"
                            for use in uses[:6]
                        )
                        if uses
                        else "no other use site found"
                    ),
                ]
            )
        if not rows:
            continue
        why = str(item.get("justification") or "")
        fixing = actions_by_risk.get(str(item.get("id")), [])
        fix_line = (
            '<p class="empty">Actions that fix this risk: '
            + ", ".join(
                f'<a href="#action-{action_id}">{escape(action_id)}</a>'
                for action_id in fixing
            )
            + "</p>"
            if fixing
            else '<p class="empty">No action in the roadmap fixes this risk.</p>'
        )
        risk_anchor = f"risk-{item.get('id', '')}"
        table_rows = ""
        for finding_ids, location, code, used_at in rows:
            linked = ", ".join(
                f'<a href="#finding-{finding_id}" id="finding-{finding_id}">'
                f"{escape(finding_id)}</a>"
                for finding_id in [
                    part.strip() for part in finding_ids.split(",") if part.strip()
                ]
            )
            table_rows += (
                "<tr>"
                f"<td>{linked}</td>"
                f"<td>{escape(str(location))}</td>"
                f"<td>{escape(str(code))}</td>"
                f"<td>{escape(str(used_at))}</td>"
                "</tr>"
            )
        evidence_table = (
            '<div class="table-wrap"><table><thead><tr>'
            "<th>Finding</th><th>Location</th><th>Code</th><th>Used at</th>"
            f"</tr></thead><tbody>{table_rows}</tbody></table></div>"
        )
        evidence_blocks.append(
            f'<article class="risk-block" id="{escape(risk_anchor)}">'
            f"<p><b>"
            f'<a href="#{escape(risk_anchor)}">{escape(str(item.get("id", "")))}</a> '
            f"{escape(str(item['title']))}</b> - "
            f"{escape(str(item.get('priority', '')))}</p>"
            + (f'<p class="empty">{escape(why)}</p>' if why else "")
            + (
                f'<p class="empty">Likelihood {escape(str(item.get("likelihood")))}: '
                f'{escape(str(item.get("likelihood_basis") or ""))}</p>'
                if item.get("likelihood_basis")
                else ""
            )
            + evidence_table
            + fix_line
            + _impact_block(item.get("business_impact") or {})
            + "</article>"
        )

    evidence_html = ""
    if evidence_blocks:
        evidence_html = (
            "<h3>Evidence behind each risk</h3>" + "".join(evidence_blocks)
        )

    priorities = report.get("priorities") or {}
    # One row per ranked finding: this is the collection summary.priority_items
    # counts, so the table and the count cannot disagree.
    ranked_items = priorities.get("items") or []
    priority_rows = [
        [
            item.get("rank", ""),
            item.get("score", ""),
            item.get("band", ""),
            item.get("finding", ""),
            item.get("file", ""),
            item.get("line", ""),
        ]
        for item in ranked_items[:1000]
    ]
    priority_table = _table(
        ["Rank", "Score", "Band", "Finding", "File", "Line"],
        priority_rows,
        empty_text="No finding to rank.",
    ) + _truncation_note(len(ranked_items), 1000, "ranked finding")

    file_rows = [
        [
            item["rank"],
            item["score"],
            item["findings"],
            item["file"],
            item["worst_finding"],
            item["worst_line"],
        ]
        for item in (priorities.get("files") or [])
    ]
    file_table = _table(
        ["Rank", "Score", "Findings", "File", "Worst finding", "Line"],
        file_rows,
        empty_text="No file to rank.",
    )
    priority_html = (
        priority_table
        + '<h3>Files by worst finding</h3>'
        + file_table
        + f'<p class="empty">{escape(str(priorities.get("method", "")))}</p>'
    )

    owner_facts_needed = report.get("owner_facts_needed") or []
    needs_html = ""
    if owner_facts_needed:
        needs_html = (
            "<h3>Facts this report needs from the owner</h3><ul>"
            + "".join(f"<li>{escape(str(need))}</li>" for need in owner_facts_needed)
            + "</ul>"
        )

    system = report.get("system") or {}
    entry = system.get("entry_point") or {}
    screens = system.get("screens") or []
    data_model = system.get("data_model") or []
    documents = system.get("documents") or []

    entry_html = (
        "<p>"
        f"<b>Entry point:</b> {escape(str(entry.get('startup') or 'not declared'))}"
        f" &nbsp; <b>Project:</b> {escape(str(entry.get('title') or entry.get('project_name') or ''))}"
        f" &nbsp; <b>Executable:</b> {escape(str(entry.get('exe_name') or ''))}"
        f" &nbsp; <b>Version:</b> {escape(str(entry.get('version') or ''))}"
        "</p>"
        if entry
        else "<p class=\"empty\">No project file was read.</p>"
    )

    screens_html = _table(
        ["Screen", "Caption", "Controls", "Event handlers"],
        [
            [
                item["name"] or item["file"],
                item.get("caption", ""),
                ", ".join(
                    control["name"] if isinstance(control, dict) else str(control)
                    for control in item.get("controls") or []
                )
                or "none",
                ", ".join(
                    f"{handler['control']}.{handler['event']}"
                    for handler in item.get("handlers") or []
                )
                or ", ".join(str(target) for target in item.get("event_handlers") or [])
                or "none",
            ]
            for item in screens
        ],
        empty_text="No screen definition was read.",
    )

    model_html = _table(
        ["Table", "Columns", "Keys and references"],
        [
            [
                table["name"],
                ", ".join(
                    f"{column['name']} {column['type']}" for column in table["columns"]
                ),
                ", ".join(
                    [
                        *[
                            column["name"]
                            for column in table["columns"]
                            if column.get("primary_key")
                        ],
                        *[
                            f"{column['name']} -> {column['references']}"
                            for column in table["columns"]
                            if column.get("references")
                        ],
                    ]
                )
                or "none declared",
            ]
            for table in data_model
        ],
        empty_text="No table definition was read.",
    )

    documents_html = ""
    for document in documents:
        items = "".join(
            f"<li>{escape(item['text'])}</li>"
            for item in document["requirements"][:50]
        )
        documents_html += f"""
        <article class="plan">
            <h3>{escape(document["title"] or document["file"])}</h3>
            <p class="empty">{escape(document["file"])}</p>
            <ul>{items or "<li>No stated requirement found.</li>"}</ul>
        </article>
        """
    if not documents_html:
        documents_html = '<p class="empty">No written document was read.</p>'

    system_html = f"""
        {entry_html}
        <h3>Screens</h3>
        {screens_html}
        <h3>Data model</h3>
        {model_html}
        <h3>Documented requirements</h3>
        {documents_html}
    """

    def _review_html() -> str:
        # Built when its section is written; the review rows are the largest
        # table on the page and are not needed before that point.
        review_rows = []
        for item in report.get("finding_review") or []:
            impact = item.get("impact") or {}
            if impact.get("state") == "known":
                impact_cell = (
                    f"<b>{escape(str(impact.get('level') or ''))}</b>"
                    + "<br><span class=\"empty\">proven: "
                    + escape("; ".join(str(line) for line in impact.get("proven") or []))
                    + "</span>"
                    + "<br><span class=\"empty\">unknown: "
                    + escape(", ".join(str(field) for field in impact.get("unknown") or []))
                    + "</span>"
                )
            else:
                impact_cell = (
                    "<b>UNKNOWN</b><br><span class=\"empty\">"
                    + escape(str(impact.get("reason") or ""))
                    + "</span>"
                )
            probability = item.get("probability") or {}
            review_rows.append(
                [
                    escape(str(item.get("finding_id") or "")),
                    escape(str(item.get("problem") or "")),
                    f"{escape(str((item.get('evidence') or {}).get('location') or ''))}"
                    f"<br><span class=\"empty\">"
                    f"{escape(str((item.get('evidence') or {}).get('excerpt') or ''))}</span>",
                    f"<b>{escape(str(probability.get('value')))}</b>"
                    f"<br><span class=\"empty\">{escape(str(probability.get('claim') or ''))}"
                    f", estimate confidence {escape(str(probability.get('confidence')))}</span>"
                    + "".join(
                        f"<br><span class=\"empty\">{escape(str(line))}</span>"
                        for line in probability.get("rests_on") or []
                    ),
                    impact_cell,
                    f"{escape(str((item.get('severity') or {}).get('value') or ''))}"
                    f" / {escape(str((item.get('priority') or {}).get('value') or ''))}",
                    escape(str((item.get('priority') or {}).get("justification") or "")),
                ]
            )
        unknown_impact = sum(
            1
            for item in report.get("finding_review") or []
            if (item.get("impact") or {}).get("state") != "known"
        )
        review_html = (
            '<p class="empty">Every finding answers the six questions below, or says '
            "UNKNOWN and gives the reason. A finding with no risk aggregating it has no "
            "business impact and no priority band, and says so rather than borrowing "
            "one from a neighbour.</p>"
            + _table(
                [
                    "Finding",
                    "The problem",
                    "The evidence",
                    "Probability, and what it rests on",
                    "Business impact",
                    "Severity / priority",
                    "Why that priority",
                ],
                review_rows,
                raw_columns={0, 2, 3, 4},
                empty_text="No finding to review.",
            )
            + (
                f'<p class="empty">{unknown_impact} finding(s) carry UNKNOWN for business '
                "impact and priority because no risk aggregates them.</p>"
                if unknown_impact
                else ""
            )
        )
        return review_html

    def _probability_html() -> str:
        # Built when the chunk that prints it is written, so the table is not
        # held while the rest of the page is assembled.
        probability = report.get("probability") or {}
        probability_html = ""
        if probability.get("items"):
            counts = probability.get("summary") or {}
            count_line = (
                f"{counts.get('findings', 0)} findings: "
                f"{counts.get('rose', 0)} rose, {counts.get('fell', 0)} fell, "
                f"{counts.get('unchanged', 0)} did not change, "
                f"{counts.get('could_not_estimate', 0)} could not be estimated. "
                f"Severity changed: {counts.get('severity_changed', 0)}. "
                f"Priority bands changed: {counts.get('bands_changed', 0)}. "
                f"The {counts.get('findings', 0)} findings rest on "
                f"{counts.get('evidence_nodes', 0)} independent pieces of evidence: "
                f"{counts.get('findings_on_shared_evidence', 0)} finding(s) cite "
                "evidence another finding already states, so that evidence is "
                "counted once. The score if every finding were priced separately "
                f"would be "
                f"{counts.get('total_if_each_finding_counted_separately', 0)}, "
                f"against {counts.get('total_proposed_score', 0)} when each piece of "
                "evidence is counted once."
            )
            score_rows = [
                [
                    f"{escape(str(item.get('finding_id', '')))} "
                    f"{escape(str(item.get('title') or ''))}"
                    f'<br><span class="empty">{escape(str(item.get("file") or ""))}'
                    f":{escape(str(item.get('line') or ''))}</span>"
                    f'<br><span class="empty">evidence {escape(str(item.get("evidence_id") or ""))}'
                    f" {escape(str(item.get('evidence_role') or ''))}"
                    + (
                        f", derived from {escape(str(item.get('derived_from')))}"
                        if item.get("derived_from")
                        else ""
                    )
                    + f"; marginal {escape(str(item.get('marginal_contribution')))}</span>",
                    item.get("current_score", ""),
                    "Unknown" if item.get("probability") is None else item["probability"],
                    item.get("confidence", ""),
                    escape(_claim_label(item)),
                    "not estimated"
                    if item.get("proposed_score") is None
                    else item["proposed_score"],
                    (
                        "not estimated"
                        if item.get("node_score") is None
                        else (
                            item["node_score"]
                            if item.get("evidence_role") == "primary"
                            else f"0.00, counted under "
                            f"{escape(str(item.get('derived_from') or ''))}"
                        )
                    ),
                ]
                for item in probability["items"]
            ]
            evidence_rows = [
                [
                    f"{escape(str(item.get('finding_id', '')))} "
                    f"{escape(str(item.get('title') or ''))}",
                    "".join(
                        f"<div>{escape(str(line))}</div>"
                        for line in item.get("basis") or []
                    ),
                    f"<b>{escape(str(item.get('change') or ''))}</b> - "
                    f"{escape(str(item.get('change_reason') or ''))}",
                ]
                for item in probability["items"]
            ]
            examples_html = ""
            for label, example in (probability.get("examples") or {}).items():
                if not example:
                    continue
                basis = "; ".join(str(line) for line in example.get("basis") or [])
                examples_html += (
                    f"<p><b>{escape(label.capitalize())}: {escape(str(example.get('finding_id', '')))}</b> "
                    f"{escape(str(example.get('title') or ''))} at "
                    f"{escape(str(example.get('file') or ''))}:{escape(str(example.get('line') or ''))}. "
                    f"Score {escape(str(example.get('current_score')))} to "
                    f"{escape(str(example.get('proposed_score')))}. "
                    f"{escape(str(example.get('change_reason') or ''))}"
                    + (f'<br><span class="empty">Basis: {escape(basis)}</span>' if basis else "")
                    + "</p>"
                )
            probability_html = (
                f'<p>{escape(str(probability.get("method", "")))}</p>'
                f"<p><b>{escape(count_line)}</b></p>"
                + "<h3>Scores before and after</h3>"
                + _table(
                    [
                        "Finding",
                        "Current score",
                        "Probability",
                        "Confidence in the estimate",
                        "What the number is",
                        "Proposed score",
                        "Counted once",
                    ],
                    score_rows,
                    raw_columns={0},
                )
                + "<h3>The evidence nodes</h3>"
                + '<p class="empty">Each row is one independent piece of evidence: '
                "a file, a line range and the statement at it. Findings that cite "
                "the same evidence share one row and are scored once, so the node "
                "score is what enters the total.</p>"
                + _table(
                    [
                        "Evidence",
                        "File and line",
                        "Rules that cite it",
                        "Findings",
                        "Probability",
                        "Confidence",
                        "Node score",
                    ],
                    [
                        [
                            escape(str(node.get("evidence_id") or "")),
                            f'{escape(str(node.get("file") or ""))}'
                            f':{escape(str(node.get("line") or ""))}',
                            "".join(
                                f"<div>{escape(str(rule))}</div>"
                                for rule in node.get("rules") or []
                            ),
                            ", ".join(
                                escape(str(finding))
                                for finding in node.get("finding_ids") or []
                            ),
                            "Unknown"
                            if node.get("probability") is None
                            else node["probability"],
                            node.get("confidence", ""),
                            "not estimated"
                            if node.get("node_score") is None
                            else node["node_score"],
                        ]
                        for node in probability.get("evidence_nodes") or []
                    ],
                    raw_columns={0, 2, 3},
                )
                + "<h3>The evidence behind each estimate</h3>"
                + _table(
                    ["Finding", "Basis of the estimate", "Why the score moves"],
                    evidence_rows,
                    raw_columns={1, 2},
                    table_class="evidence-table",
                )
                + (f"<h3>Worked examples</h3>{examples_html}" if examples_html else "")
            )
        else:
            probability_html = '<p class="empty">No finding was scored, so no probability can be estimated.</p>'
        return probability_html

    roadmap = report.get("roadmap") or {}
    roadmap_html = ""
    for phase in roadmap.get("phases") or []:
        def _fixes(entry: dict[str, Any]) -> str:
            risk_ids = [str(risk_id) for risk_id in entry.get("risk_ids") or []]
            if risk_ids:
                return "Fixes " + ", ".join(
                    f'<a href="#risk-{risk_id}">{escape(risk_id)}</a>'
                    for risk_id in risk_ids
                )
            return escape(str(entry.get("risk_not_applicable") or ""))

        rows = "".join(
            "<tr>"
            '<td style="white-space: nowrap">'
            + _action_cell(item)
            + "</td>"
            f"<td>{escape(str(item['title']))}"
            f'<br><span class="empty">{escape(str(item["why"]))}</span>'
            f'<br><span class="empty">{_fixes(item)}</span>'
            f'<br><span class="empty">Files: {escape(", ".join(item["files"]) or "none")}</span>'
            + "".join(
                f'<br><span class="empty">Evidence: {escape(str(step))}</span>'
                for step in item["evidence_required"]
            )
            + "</td>"
            f"<td>{escape(str(item['exit_criteria']))}</td>"
            "</tr>"
            for item in phase["items"]
        )
        roadmap_html += f"""
        <article class="plan">
            <h3>{escape(phase["id"])} {escape(phase["name"])}</h3>
            <p>{escape(phase["objective"])}</p>
            <div class="table-wrap"><table>
                <thead><tr><th>ID</th><th>Work item, files and evidence to collect</th><th>Exit criteria</th></tr></thead>
                <tbody>{rows}</tbody>
            </table></div>
        </article>
        """
    if not roadmap_html:
        roadmap_html = '<p class="empty">No roadmap could be generated from this analysis.</p>'

    plans = ""

    for plan in report["modernization"]["plans"]:
        options = "".join(
            f"<li>{escape(item)}</li>"
            for item in plan["target_options"]
        )
        evidence = "".join(
            f"<li>{escape(item)}</li>"
            for item in plan["required_evidence"]
        )
        plans += f"""
        <article class="plan">
            <h3>{escape(plan["technology_family"])}</h3>
            <p>
                <b>Detected files:</b> {plan["detected_files"]}
                &nbsp; <b>Migration risk:</b>
                {escape(plan["migration_risk"])}
            </p>
            <h4>Target options</h4>
            <ul>{options}</ul>
            <h4>Required evidence</h4>
            <ul>{evidence}</ul>
        </article>
        """

    if not plans:
        plans = '<p class="empty">No technology-specific plan generated.</p>'

    limitations = "".join(
        f"<li>{escape(item)}</li>" for item in report["limitations"]
    )

    chunks: list[str] = [
        f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>BLACKBOX Engineering Report</title>
<style>
:root {{
    color-scheme: dark;
    --background: #070b14;
    --panel: #111827;
    --border: #263247;
    --text: #e5e7eb;
    --muted: #9ca3af;
    --blue: #4d90fe;
    --purple: #603b76;
    --red: #e20909;
}}
* {{ box-sizing: border-box; }}
body {{
    margin: 0;
    background: var(--background);
    color: var(--text);
    font-family: Arial, sans-serif;
    line-height: 1.55;
}}
header {{
    padding: 44px max(24px, 6vw);
    background: linear-gradient(135deg, #111827, #172554);
    border-bottom: 3px solid var(--blue);
}}
header h1 {{
    margin: 0;
    font-family: "Courier New", monospace;
    font-size: clamp(36px, 7vw, 72px);
}}
header p {{ color: #bfdbfe; margin-bottom: 0; }}
main {{ max-width: 1500px; margin: auto; padding: 28px; }}
section {{
    margin: 24px 0;
    padding: 24px;
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 14px;
}}
h2 {{ color: #93c5fd; }}
h3 {{ color: #c4b5fd; }}
.metrics {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
    gap: 14px;
}}
.metric {{
    padding: 18px;
    background: #0b1220;
    border: 1px solid var(--border);
    border-radius: 12px;
}}
.metric span {{ display: block; color: var(--muted); }}
.metric small {{ display: block; margin-top: 6px; color: var(--muted); font-size: 12px; line-height: 1.4; }}
.metric small.state-stale {{ color: var(--amber, #fbbf24); }}
.metric small.state-unverified {{ color: var(--red); }}
.prov-table td:first-child {{ white-space: nowrap; }}
.metric strong {{
    display: block;
    margin-top: 8px;
    color: #60a5fa;
    font-size: 30px;
}}
.table-wrap {{ overflow-x: auto; }}
/* The state column is a name, not prose: at a narrow width the table scrolls
   inside its wrapper instead of breaking OBSERVED_EXECUTION into two-letter
   pieces. width:100% above is what made it crush rather than scroll. */
.trace-table {{ min-width: 560px; }}
.trace-table td:last-child, .trace-table th:last-child {{
    white-space: nowrap;
    overflow-wrap: normal;
}}
.evidence-table {{ table-layout: fixed; }}
.evidence-table th:nth-child(1) {{ width: 20%; }}
.evidence-table th:nth-child(2) {{ width: 40%; }}
.evidence-table th:nth-child(3) {{ width: 40%; }}
table {{ width: 100%; border-collapse: collapse; }}
th, td {{
    padding: 10px;
    text-align: left;
    vertical-align: top;
    border-bottom: 1px solid var(--border);
}}
td:last-child {{ overflow-wrap: anywhere; }}
th {{ color: #93c5fd; background: #0b1220; }}
.plan {{
    margin: 14px 0;
    padding: 18px;
    background: #0b1220;
    border-left: 4px solid var(--purple);
    border-radius: 8px;
}}
.empty {{ color: var(--muted); }}
.warning {{
    padding: 14px;
    border-left: 4px solid var(--red);
    background: #240b0b;
}}
.conclusion {{
    font-size: 18px;
    line-height: 1.6;
    border-left: 4px solid var(--blue);
    padding: 10px 0 10px 14px;
    margin: 0 0 18px;
}}
.panels {{
    display: flex;
    flex-wrap: wrap;
    gap: 14px;
}}
.panel {{
    flex: 1 1 260px;
    min-width: 240px;
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 12px 14px;
}}
.panel h3 {{ margin: 0 0 8px; font-size: 14px; color: #93c5fd; }}
.panel-unknown {{ border-left: 3px solid var(--red); }}
/* A citation is not a fallback: it has its own weight, so a reader sees where
   the answer came from rather than a note in the place empty text goes. */
.citation {{
    margin: 8px 0 0;
    font-size: 12px;
    letter-spacing: 0.02em;
    color: var(--text);
    border-top: 1px solid var(--border);
    padding-top: 8px;
}}
.sources li {{ margin: 6px 0; }}
.candidates {{
    margin: 6px 0 18px;
    padding-left: 18px;
}}
.candidates li {{ margin: 8px 0; }}
.candidate-rank {{ color: var(--muted); font-size: 12px; }}
.trace-track {{
    display: block;
    background: var(--border);
    border-radius: 3px;
    height: 10px;
    width: 160px;
}}
.trace-bar {{
    display: block;
    background: var(--blue);
    border-radius: 3px;
    height: 10px;
    width: 6px;
}}
footer {{
    padding: 24px;
    color: var(--muted);
    text-align: center;
}}
</style>
</head>
<body>
<header>
    <h1>BLACKBOX</h1>
    <p>Legacy System Intelligence &amp; Modernization Engineering</p>
</header>
<main>""",
        f"""    <section id="the-answer">
        <h2>The answer</h2>
        {_refusal_html(report)}
        {_answer_html(report)}
    </section>""",
        f"""    <section>
        <h2>What this tool could not read, and what it read instead</h2>
        {_gaps_html(report)}
    </section>""",
        f"""    <section>
        <h2>Criterion status</h2>
        {_criteria_html(report)}
    </section>""",
        f"""    <section>
        <h2>Executive summary</h2>
        <p>
            Project: {escape(report["analysis"]["project_path"])}<br>
            Generated: {escape(report["analysis"]["generated_at_utc"])}<br>
            Analysis mode: read-only static analysis
        </p>
        <div class="metrics">{metric_html}</div>
        {coverage_html}
    </section>""",
        f"""    <section>
        <h2>Where every number comes from</h2>
        {_provenance_html(report)}
    </section>""",
        f"""    <section><h2>System overview</h2>{system_html}</section>
""",
        f"""    <section><h2>Detected technologies</h2>{languages}</section>
""",
        f"""    <section><h2>Dependency evidence</h2>{dependencies}</section>
""",
        f"""    <section><h2>Data files and the keys read from them</h2>{_data_file_keys_html(report)}</section>
""",
        _graphs_html(report),
        f"""    <section>
        <h2>Execution trace: what was observed to run</h2>
        {_trace_html(report)}
    </section>""",
        _vb6_dependencies_html(report),
        f"""    <section>
        <h2>Compatibility findings</h2>
        {compatibility}
        {compat_rules_html}
    </section>""",
        *(
            [
                f"""    <section>
        <h2>Business rules as candidates, each with its citation</h2>
        {_business_rules_html(report)}
    </section>"""
            ]
            if report.get("business_rules") is not None
            else []
        ),
        *(
            [
                f"""    <section>
        <h2>The reviewer's questions, and what could not be answered</h2>
        {_perspective_html(report)}
    </section>"""
            ]
            if report.get("perspective_review") is not None
            else []
        ),
        f"""    <section><h2>Risk assessment</h2>
    <p class="empty">Business impact is reported in three classes and they are
    never mixed: what the analysis proved, with the reference that proves it;
    what was inferred, with the facts the inference rests on; and what is unknown
    until the owner supplies it, left empty with the question stated. No cost and
    no downtime figure is estimated from the code.</p>
    {risk_html}{evidence_html}{needs_html}</section>""",
        f"""    <section><h2>Six-question check, one row per finding</h2>{_six_question_html(report)}</section>
""",
        f"""    <section><h2>Every finding, the six questions</h2>{_review_html()}</section>
""",
        f"""    <section><h2>Probability estimate per finding</h2>{_probability_html()}</section>
""",
        f"""    <section><h2>Priority list</h2>{priority_html}</section>
""",
        f"""    <section><h2>Roadmap</h2>{roadmap_html}</section>
""",
        f"""    <section><h2>Modernization plans</h2>{plans}</section>
""",
        f"""    <section>
        <h2>Limitations</h2>
        <div class="warning">
            This report does not prove behavioural equivalence and does not
            authorise automatic source transformation.
        </div>
        <ul>{limitations}</ul>
    </section>
</main>
<footer>
    BLACKBOX v{escape(str(report["product"]["version"]))} · Understand the system.
    Preserve its knowledge. Modernize with evidence.
</footer>
</body>
</html>""",
    ]
    _write_document(report, output, chunks)


def write_bundle(report: dict[str, Any], output: Path) -> list[Path]:
    """Write every artefact of a report, redacted, and return their paths.

    The returned list is the enumeration callers and tests use, so a new
    artefact cannot be added without appearing in the redaction check.
    """

    output.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    # A report whose numbers do not resolve to a provenance entry is not
    # written: the artefacts are what a reader keeps, and a number that cannot
    # say where it came from is worse than a missing one.
    _check_provenance(report)

    # Redact once, in place, before the first artefact is written. Every writer
    # below then works on a report that already carries no secret, so none of
    # them has to hold a second copy of it.
    redact_in_place(report)

    write_json(report, output / "report.json", already_redacted=True, with_derived=True)
    written.append(output / "report.json")
    # The page reads the derived sections, so they are built here, after the
    # JSON has been written and released, and dropped again afterwards.
    builders = _derived_builders()
    added = [key for key in DERIVED_SECTIONS if key not in report]
    for key in added:
        report[key] = builders[key](report)
    write_html(report, output / "report.html", already_redacted=True)
    for key in added:
        report.pop(key, None)
    written.append(output / "report.html")
    write_json(report["dependency_graph"], output / "dependency_graph.json", already_redacted=True)
    written.append(output / "dependency_graph.json")
    # The call layer gets its own artefact for the same reason the import graph
    # has one: it is a different question about the same tree, and a reader
    # should be able to take one without the other.
    call_graph = report.get("call_graph")
    if isinstance(call_graph, Spooled):
        # Already serialised when the layer was complete, so the artefact is a
        # copy rather than a second pass over a graph the report no longer holds.
        shutil.copyfile(call_graph.artefact_path, output / "call_graph.json")
        written.append(output / "call_graph.json")
        for spooled in (call_graph.artefact_path, call_graph.section_path):
            try:
                Path(spooled).unlink()
            except FileNotFoundError:
                pass
    elif call_graph:
        from blackbox.callgraph import graph_to_json as _call_graph_json

        write_json(
            _call_graph_json(call_graph),
            output / "call_graph.json",
            already_redacted=True,
        )
        written.append(output / "call_graph.json")
    (output / "dependency_graph.mmd").write_text(
        redact_secret(report["dependency_graph_mermaid"]),
        encoding="utf-8",
    )
    written.append(output / "dependency_graph.mmd")
    write_json(report["evidence_index"], output / "evidence_index.json")
    written.append(output / "evidence_index.json")

    # The gap record is an artefact of the run, not a paragraph in the report:
    # a series of runs is what tells you which adapter to build next.
    gaps = report.get("capability_gaps") or {}
    if gaps:
        write_json(gaps, output / "capability_gaps.json")
        written.append(output / "capability_gaps.json")
        (output / "capability_gaps.md").write_text(
            redact_secret(gap_markdown(gaps)), encoding="utf-8"
        )
        written.append(output / "capability_gaps.md")

    # Every row in these three tables is a fact about the tree this run read, so
    # each carries the id of the one measurement that produced it. A CSV cell
    # cannot hold the block, so it holds the id and the state the id resolves to.
    measured = _provenance_id_for(report, "summary.total_files")

    write_csv(
        _with_provenance(report, report["files"], measured),
        output / "files.csv",
        [
            "path",
            "extension",
            "language",
            "category",
            "size_bytes",
            "legacy",
            "binary",
            "maturity",
            "sha256",
            "provenance_id",
            "provenance_state",
        ],
    )
    written.append(output / "files.csv")
    write_csv(
        _with_provenance(report, report["dependencies"], measured),
        output / "dependencies.csv",
        [
            "source",
            "target",
            "dependency_type",
            "language",
            "confidence",
            "evidence",
            "provenance_id",
            "provenance_state",
        ],
    )
    written.append(output / "dependencies.csv")
    write_csv(
        _with_provenance(report, report["risks"], measured),
        output / "risks.csv",
        [
            "title",
            "category",
            "priority",
            "impact",
            "severity",
            "likelihood",
            "confidence",
            "consequence",
            "recommendation",
            "owner_action",
            "affected_components",
            "evidence",
            "provenance_id",
            "provenance_state",
        ],
    )
    written.append(output / "risks.csv")

    return written
