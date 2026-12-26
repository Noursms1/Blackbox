"""A replacement is a kind from a closed enum, rendered only where a fixture proves it parses.

`docs/REMEDIATION-RENDERING.md` records the finding this exists for: the sanitizer wrote one
bare token into every language, and in Python, JSON and JavaScript a bare token where a value
belongs is a syntax error. A repair that breaks the file is a second kind of damage.

These tests hold the freeze and its matrix: every cell is either expressible with a parser
run over the edited fixture, or refused by name. There is no third state, and no cell falls
back from one kind to another behind the proposal's back.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from blackbox import storage
from blackbox.repo import render
from blackbox.repo.propose import ProposeError, propose_fix
from blackbox.scan import scan_project


def _seed(home: Path, *, filename: str, line: str) -> tuple[Path, Path, int]:
    import os

    os.environ["BLACKBOX_HOME"] = str(home)
    db = home / "blackbox.db"
    ws = home / "workspaces" / "demo"
    src = ws / "source"
    src.mkdir(parents=True)
    (ws / "logs").mkdir(parents=True)
    (src / filename).write_text(line, encoding="utf-8")
    (ws / "meta.json").write_text(
        '{"name":"demo","source_type":"local","source_ref":"local","commit_sha":"abc"}\n',
        encoding="utf-8",
    )
    scan_project(src, project_name="demo", db=db)
    conn = storage.open_db(db)
    try:
        row = conn.execute("SELECT id FROM projects WHERE name='demo'").fetchone()
        conn.execute(
            "UPDATE projects SET workspace_path=?, source_ref='local', source_type='local' WHERE id=?",
            (str(ws), row["id"]),
        )
        conn.commit()
        item = conn.execute(
            "SELECT id FROM update_items WHERE project_id=? AND reason_code='SEC-SECRET' LIMIT 1",
            (row["id"],),
        ).fetchone()
        assert item is not None, "the fixture produced no SEC-SECRET item"
        item_id = int(item["id"])
    finally:
        conn.close()
    return ws, db, item_id


def test_every_cell_is_proved_or_refused_by_name() -> None:
    m = render.matrix()
    assert m["cells"] == len(render.LANGUAGES) * len(render.CONTEXTS) == 18
    assert m["expressible"] + m["refused"] == m["cells"]
    # Each cell is in exactly one of the two sets, and the refused ones say why.
    for cell in render.cells():
        language, context = cell
        if f"{language}/{context}" in m["expressible_cells"]:
            render.prove(language, context)
            continue
        with pytest.raises(render.ReplacementNotExpressible) as refused:
            render.render(language, context, render.REDACT_PLACEHOLDER)
        assert refused.value.reason in {
            render.NO_RENDERING,
            render.NO_PARSER,
            render.YAML_UNPROVABLE,
        }


def test_the_proved_cells_parse_after_the_edit() -> None:
    """The parser is run, not assumed: each expressible cell edits a fixture and parses it."""

    proved = [
        (language, context)
        for language, context in render.cells()
        if (language, context) in render._PROVED
    ]
    assert proved, "no cell is proved, so nothing may be rendered at all"
    for language, context in proved:
        render.prove(language, context)  # raises if the edited fixture does not parse


def test_a_bare_token_in_python_is_refused() -> None:
    with pytest.raises(render.ReplacementNotExpressible) as refused:
        render.render("Python", render.BARE, render.REDACT_PLACEHOLDER)
    assert refused.value.reason == render.NO_RENDERING
    assert "quoting" in refused.value.detail


def test_the_unparsed_languages_are_frozen_for_the_reason_that_is_true() -> None:
    """A quoted value needs a parser to prove it; a bare one needs none, because it is a
    different type whatever the parser says."""

    # None of these four is frozen any more: each quoted cell is proved against the renderer's
    # own output in tests/test_v181, so what remains to hold here is the bare half, which is a
    # type question and not a parser question.
    assert render.render("JavaScript", render.QUOTED, render.REDACT_PLACEHOLDER)
    assert render.render("Java", render.QUOTED, render.REDACT_PLACEHOLDER)
    assert render.render("Go", render.QUOTED, render.REDACT_PLACEHOLDER)
    assert render.render("PHP", render.QUOTED, render.REDACT_PLACEHOLDER)
    for language in ("Java", "JavaScript", "Go", "PHP"):
        with pytest.raises(render.ReplacementNotExpressible) as bare:
            render.render(language, render.BARE, render.REDACT_PLACEHOLDER)
        assert bare.value.reason == render.NO_RENDERING, language


def test_a_free_text_kind_is_not_a_kind() -> None:
    with pytest.raises(ValueError):
        render.render("Python", render.QUOTED, "hunter2")
    assert set(render.KINDS) == {
        render.REMOVE_VALUE,
        render.REDACT_PLACEHOLDER,
        render.ENV_REFERENCE,
        render.CONFIG_REFERENCE,
    }


def test_propose_refuses_where_the_cell_is_not_proved(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    # A YAML file, because the four quoted cells are proved one by one and this test is about a
    # cell that is not: YAML stays refused for its own reasons, which the ruling set.
    ws, db, item_id = _seed(
        home, filename="app.yaml", line="password: SuperSecret123\n"
    )
    monkeypatch.setenv("BLACKBOX_HOME", str(home))

    with pytest.raises(ProposeError) as refused:
        propose_fix(name="demo", item_id=item_id, requested_by="blackbox", db=db)

    assert "replacement_not_expressible" in str(refused.value)
    assert list((ws / "proposals").glob("*.patch")) == [] if (ws / "proposals").exists() else True
    conn = storage.open_db(db)
    try:
        assert conn.execute("SELECT COUNT(*) FROM proposals").fetchone()[0] == 0
    finally:
        conn.close()


def test_propose_quotes_a_python_value_and_it_still_parses(tmp_path: Path, monkeypatch) -> None:
    """The proved Python cell keeps the value a string instead of putting a bare token there."""

    home = tmp_path / "home"
    ws, db, item_id = _seed(home, filename="app.py", line='password = "SuperSecret123"\n')
    monkeypatch.setenv("BLACKBOX_HOME", str(home))

    res = propose_fix(name="demo", item_id=item_id, requested_by="blackbox", db=db)

    patch_text = res["masked_patch"]
    assert '+password = "REDACTED_SECRET"' in patch_text, patch_text
    import ast

    ast.parse('password = "REDACTED_SECRET"\n')  # the cell's own probe, run here too


def test_propose_renders_a_proved_cell(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "home"
    ws, db, item_id = _seed(home, filename="config.ini", line="password=SuperSecret123\n")
    monkeypatch.setenv("BLACKBOX_HOME", str(home))

    res = propose_fix(name="demo", item_id=item_id, requested_by="blackbox", db=db)

    patch_text = res["masked_patch"]
    assert "+password=REDACTED_SECRET" in patch_text
    conn = storage.open_db(db)
    try:
        row = conn.execute("SELECT * FROM proposals WHERE id = ?", (res["proposal_id"],)).fetchone()
        assert row["renderer_version"] == render.RENDERER_VERSION
        assert "SuperSecret123" not in json.dumps(json.loads(row["evidence_json"]))
    finally:
        conn.close()


def test_a_proposal_from_an_older_renderer_is_not_applicable(tmp_path: Path, monkeypatch) -> None:
    from blackbox.repo.apply import ApplyError, apply_proposal
    from tests.test_v08_helpers import seed_ready_apply

    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    conn = storage.open_db(ctx["db"])
    try:
        conn.execute("UPDATE proposals SET renderer_version = '' WHERE id = ?", (ctx["proposal_id"],))
        conn.commit()
    finally:
        conn.close()

    with pytest.raises(ApplyError) as refused:
        apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])

    assert "proposal_predates_the_renderer" in str(refused.value)


def test_selection_is_by_identity_not_recency(tmp_path: Path, monkeypatch) -> None:
    """A newer row about a different patch says nothing about this one."""

    from blackbox.repo.apply import apply_proposal
    from tests.test_v08_helpers import seed_ready_apply

    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    conn = storage.open_db(ctx["db"])
    try:
        # Newer, and about a different patch: it must not be read as this patch's answer.
        conn.execute(
            "INSERT INTO verifications(proposal_id, project_id, item_id, patch_sha256,"
            " digest_alg, created_at, result, exit_code, summary, details_json, actor)"
            " VALUES (?, ?, ?, ?, 'hmac-sha256', '2026-02-01T00:00:00Z', 'not_fixed', 0,"
            " 'later row, other patch', '{}', 'test')",
            (
                ctx["proposal_id"],
                ctx["project_id"],
                ctx["item_id"],
                __import__("blackbox.linkdigest", fromlist=["digest"]).digest(b"another patch"),
            ),
        )
        conn.commit()
    finally:
        conn.close()

    applied = apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])
    assert applied["status"] == "applied", applied


def test_two_answers_for_one_patch_is_a_conflict(tmp_path: Path, monkeypatch) -> None:
    from blackbox.repo.apply import ApplyError, apply_proposal
    from tests.test_v08_helpers import seed_ready_apply, seed_verification_state

    ctx = seed_ready_apply(tmp_path)
    monkeypatch.setenv("BLACKBOX_HOME", str(ctx["home"]))
    conn = storage.open_db(ctx["db"])
    try:
        row = conn.execute(
            "SELECT patch_sha256 FROM verifications WHERE id = ?", (ctx["verification_id"],)
        ).fetchone()
        conn.execute(
            "INSERT INTO verifications(proposal_id, project_id, item_id, patch_sha256,"
            " digest_alg, created_at, result, exit_code, summary, details_json, actor)"
            " VALUES (?, ?, ?, ?, 'hmac-sha256', '2026-02-01T00:00:00Z', 'not_fixed', 0,"
            " 'same patch, other answer', '{}', 'test')",
            (ctx["proposal_id"], ctx["project_id"], ctx["item_id"], row["patch_sha256"]),
        )
        conn.commit()
    finally:
        conn.close()

    with pytest.raises(ApplyError) as refused:
        apply_proposal(actor="test-applier", name=ctx["name"], proposal_id=ctx["proposal_id"], yes=True, db=ctx["db"])

    assert "verification_conflict" in str(refused.value)
