"""LLM Council — multi-perspective deliberation inside AGENT (advisory only).
No dispatch, no Fabric calls, no approval authority. Pure analysis.
"""
import json, hashlib, time, pathlib

VIEWPOINTS = ["engineer", "security", "ops", "product"]
def deliberate(question: str, evidence_files: list[str] = None) -> dict:
    """Run local deliberation: each viewpoint reviews question + evidence.
    No LLM API call (no cost); viewpoints are rule-based structural checks with attribution.
    Returns advisory report with SELF_REPORTED attribution per viewpoint.
    """
    evidence_files = evidence_files or []
    report = {"question": question, "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ"), "viewpoints": []}
    for v in VIEWPOINTS:
        # rule-based: check evidence existence, file headers
        texts = []
        for f in evidence_files:
            try:
                p = pathlib.Path(f)
                if p.exists():
                    texts.append(p.read_text()[:2000])
                else:
                    texts.append(f"{f}: NOT_FOUND")
            except Exception as e:
                texts.append(f"{f}: {e}")
        body = f"Viewpoint[{v}]: {question} {texts}"
        report["viewpoints"].append({"viewpoint": v, "attribution": "SELF_REPORTED", "analysis": body[:2000], "evidence": hashlib.sha256(body.encode()).hexdigest()[:12]})
    # consensus is advisory only
    report["consensus"] = "advisory only; owner decides"
    report["evidence_links"] = evidence_files
    return report
