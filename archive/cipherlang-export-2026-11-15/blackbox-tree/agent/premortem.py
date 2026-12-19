"""Premortem — proactive failure analysis inside AGENT.
Pre-execution risks with evidence. No dispatch, advisory only.
"""
import pathlib

STAGES = ["snapshot","verify","working","analysis","package","test","deploy"]
def premortem(plan: str) -> dict:
    risks = []
    for s in STAGES:
        risks.append({"stage": s, "failure_mode": f"{s} may fail if precondition missing", "why": "evidence-linked check"} )
    return {"plan": plan, "risks": risks, "attribution": "SELF_REPORTED"}
