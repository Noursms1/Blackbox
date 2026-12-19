"""The chain as he specified it: Finding ID -> Risk ID -> Action ID.

Every check here runs on the produced report, not on the code that builds it.
"""

from __future__ import annotations

import copy
import re
from pathlib import Path

from blackbox.scanner import analyse_project

VBP = """Type=Exe
Form=Forms\\frmMain.frm
Startup="frmMain"
"""

FRM = """VERSION 5.00
Begin VB.Form frmMain
   Caption         =   "Warehouse Control"
End
Attribute VB_Name = "frmMain"
Option Explicit
Private Sub Form_Load()
    OpenDatabase
    ExecuteSQL("INSERT INTO Products(Name) VALUES('" & txtName.Text & "')")
End Sub
"""

MOD = '''Attribute VB_Name = "modDatabase"
Option Explicit
Public Sub OpenDatabase()
    Set gConn = New ADODB.Connection
    gConn.ConnectionString = "Provider=SQLOLEDB;User ID=sa;Password=store123"
End Sub
'''

FINDING_ID = re.compile(r"^F-\d{4}$")
RISK_ID = re.compile(r"^R-\d{3}$")
ACTION_ID = re.compile(r"^A-\d{3}$")


def _project(root: Path) -> Path:
    (root / "Modules").mkdir(parents=True)
    (root / "Forms").mkdir(parents=True)
    (root / "Inventory.vbp").write_text(VBP, encoding="utf-8")
    (root / "Forms" / "frmMain.frm").write_text(FRM, encoding="utf-8")
    (root / "Modules" / "modDatabase.bas").write_text(MOD, encoding="utf-8")
    return root


def _parts(report: dict) -> tuple[dict, dict, dict]:
    findings = report["evidence_index"]["findings"]
    risks = {risk["id"]: risk for risk in report["risks"]}
    actions = {action["action_id"]: action for action in report["actions"]}
    return findings, risks, actions


def test_1_a_finding_reaches_an_action_in_two_steps(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    findings, risks, actions = _parts(report)

    walked = 0
    for finding_id, finding in findings.items():
        for risk_id in finding["risk_ids"]:
            assert risk_id in risks
            reached = [
                action_id
                for action_id, action in actions.items()
                if risk_id in action["risk_ids"]
            ]
            assert reached, (finding_id, risk_id)
            walked += 1

    assert walked


def test_2_no_link_depends_on_a_risk_name(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    _, risks, actions = _parts(report)

    for action in actions.values():
        for risk_id in action["risk_ids"]:
            assert RISK_ID.match(risk_id), risk_id
            title = risks[risk_id]["title"]
            for field in ("source",):
                assert title not in str(action[field]), (action["action_id"], field)
            assert "risk:" not in str(action["source"])

    for item in [
        item for phase in report["roadmap"]["phases"] for item in phase["items"]
    ]:
        for risk_id in item["risk_ids"]:
            assert RISK_ID.match(risk_id)
            assert risks[risk_id]["title"] not in str(item["source"])


def test_3_no_duplicate_ids_and_no_broken_references(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    findings, risks, actions = _parts(report)

    finding_ids = [finding["id"] for finding in report["findings"]]
    risk_ids = [risk["id"] for risk in report["risks"]]
    action_ids = [action["action_id"] for action in report["actions"]]

    assert len(finding_ids) == len(set(finding_ids))
    assert len(risk_ids) == len(set(risk_ids))
    assert len(action_ids) == len(set(action_ids))
    assert all(FINDING_ID.match(item) for item in finding_ids)
    assert all(RISK_ID.match(item) for item in risk_ids)
    assert all(ACTION_ID.match(item) for item in action_ids)

    for risk in risks.values():
        for finding_id in risk["finding_ids"]:
            assert finding_id in findings, finding_id
    for action in actions.values():
        for risk_id in action["risk_ids"]:
            assert risk_id in risks, risk_id
        for finding_id in action["finding_ids"]:
            assert finding_id in findings, finding_id
    for finding in findings.values():
        for risk_id in finding["risk_ids"]:
            assert risk_id in risks, risk_id


def test_4_every_finding_is_linked_or_says_why_not(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    findings, _, _ = _parts(report)

    for finding in findings.values():
        if finding["risk_ids"]:
            continue
        assert finding.get("unlinked_reason"), finding["id"]

    # A finding below the risk threshold carries the reason it has no risk.
    from blackbox.register import evidence_ids

    below_threshold = [
        {
            "id": "F-0001",
            "title": "A medium compatibility finding",
            "file": "Modules/a.bas",
            "line": 3,
            "severity": "medium",
            "category": "compatibility",
            "source": "compatibility finding",
        }
    ]
    resolved = evidence_ids(below_threshold, [])
    assert resolved["findings"]["F-0001"]["risk_ids"] == []
    assert resolved["findings"]["F-0001"]["unlinked_reason"].startswith(
        "Not linked to a risk:"
    )


def test_5_every_action_points_at_the_risk_it_fixes(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    _, risks, actions = _parts(report)

    assert actions
    for action in actions.values():
        assert action["risk_ids"], action["action_id"]
        for risk_id in action["risk_ids"]:
            assert risk_id in risks

    # A work item that fixes no risk keeps its phase id and says so.
    for phase in report["roadmap"]["phases"]:
        for item in phase["items"]:
            if item["risk_ids"]:
                assert ACTION_ID.match(item["action_id"])
                continue
            assert item["action_id"] is None
            assert item["risk_not_applicable"]


def test_6_renaming_a_risk_leaves_every_link_resolving(tmp_path: Path):
    report = analyse_project(_project(tmp_path / "proj"))
    renamed = copy.deepcopy(report)

    for risk in renamed["risks"]:
        risk["title"] = f"Renamed {risk['id']}"
    for finding in renamed["findings"]:
        finding["title"] = f"Renamed {finding['id']}"
    for action in renamed["roadmap"]["actions"]:
        action["title"] = f"Renamed {action['action_id']}"
    for phase in renamed["roadmap"]["phases"]:
        for item in phase["items"]:
            item["title"] = f"Renamed {item['action_id']}"

    findings, risks, actions = _parts(renamed)
    walked = 0
    for finding_id, finding in findings.items():
        for risk_id in finding["risk_ids"]:
            assert risk_id in risks
            assert any(risk_id in action["risk_ids"] for action in actions.values())
            walked += 1
    assert walked


def test_7_the_report_file_alone_carries_the_whole_trace(tmp_path: Path):
    """A reader with only report.html can walk finding -> risk -> action."""

    from blackbox.reports import write_html

    report = analyse_project(_project(tmp_path / "proj"))
    out = tmp_path / "report.html"
    write_html(report, out)
    html = out.read_text(encoding="utf-8")

    # Nothing is loaded from outside the file.
    for marker in ("<script", "<link", 'src="http', "@import"):
        assert marker not in html, marker

    blocks = html.split('<article class="risk-block" id="risk-R-')[1:]
    assert blocks

    roadmap_at = html.index("<h2>Roadmap</h2>")
    roadmap_rows = [row for row in html[roadmap_at:].split("<tr>") if row.strip()]

    walked = 0
    for block in blocks:
        block = block.split("</article>")[0]
        risk_id = "R-" + block[:3]
        finding_ids = sorted(set(re.findall(r"F-\d{4}", block)))
        assert finding_ids, risk_id
        for finding_id in finding_ids:
            assert f'id="finding-{finding_id}"' in block

        fixing = re.search(r"Actions that fix this risk: (.*?)</p>", block, re.S)
        if not fixing:
            assert "No action in the roadmap fixes this risk." in block
            continue
        action_ids = re.findall(r"A-\d{3}", fixing.group(1))
        assert action_ids, risk_id
        for action_id in action_ids:
            assert f'id="action-{action_id}"' in html
            rows = [row for row in roadmap_rows if f'id="action-{action_id}"' in row]
            assert rows, (risk_id, action_id)
            assert any(f'href="#risk-{risk_id}"' in row for row in rows), (
                risk_id,
                action_id,
            )
            walked += 1

    assert walked
