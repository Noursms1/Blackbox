"""Blackbox provisioning consumer (pure requestor).

Contract: request -> receive -> apply -> persist. Never invents.
"""
import json, os, time, hashlib, hmac
from pathlib import Path
import urllib.request
FABRIC="http://127.0.0.1:4747"
# R9 (owner-authorized): POST /provision requires an HMAC-SHA256 signature over
# the canonical JSON of {from, request_type, payload}. The key comes from the
# environment, is never defaulted, and is never logged. Precedence mirrors the
# fabric (AIMOVE_AGENT_KEY first, then AIMOVE_PROVISION_KEY) so both sides
# resolve the same value.
HMAC_ENV_KEYS=("AIMOVE_AGENT_KEY","AIMOVE_PROVISION_KEY")
def _hmac_key():
    for name in HMAC_ENV_KEYS:
        value=os.environ.get(name)
        if value:
            return value
    return None
def _canonical(from_name: str, request_type: str, payload: dict) -> str:
    """Byte-for-byte match of JS `JSON.stringify({from, request_type, payload})`."""
    return json.dumps(
        {"from":from_name,"request_type":request_type,"payload":payload},
        separators=(",",":"), ensure_ascii=False)
def _sign(canonical: str, key: str) -> str:
    return hmac.new(key.encode("utf-8"), canonical.encode("utf-8"), hashlib.sha256).hexdigest()
KB=Path(__file__).resolve().parent/"knowledge_base"/"solved_cases.json"
def _kb():
    KB.parent.mkdir(parents=True, exist_ok=True)
    try:
        return json.loads(KB.read_text())
    except Exception:
        return {"version":1,"note":"Blackbox local knowledge base","cases":[]}
def _save(cases):
    KB.write_text(json.dumps(cases, indent=1))
def _provision(request_type: str, payload: dict, timeout=25):
    key=_hmac_key()
    if not key:
        # Fail closed: never send an unsigned request.
        return {"status":"error","error":"provision key not configured (set AIMOVE_PROVISION_KEY)"}
    canonical=_canonical("blackbox", request_type, payload)
    body={"from":"blackbox","request_type":request_type,"payload":payload,"hmac":_sign(canonical, key)}
    data=json.dumps(body, separators=(",",":"), ensure_ascii=False).encode("utf-8")
    req=urllib.request.Request(f"{FABRIC}/provision", data=data, headers={"content-type":"application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except Exception as e:
        return {"status":"error","error":str(e)}
def request_repo(language: str):
    return _provision("repo_provision", {"language":language,"requirements":{"era":"pre-2018","type":"library_or_tool"}})
def request_research(language: str, pattern: str, context: str=""):
    return _provision("research_provision", {"language":language,"pattern":pattern,"context":context})
def request_knowledge(key: str):
    return _provision("knowledge_lookup", {"key":key})
def persist(resource, source: str, kind: str):
    kb=_kb()
    cases=kb.get("cases",[])
    # dedupe by source+hash
    raw=json.dumps(resource, sort_keys=True).encode()
    h=hashlib.sha256(raw).hexdigest()[:12]
    found=None
    for c in cases:
        if c.get("hash")==h:
            c["usage_count"]=c.get("usage_count",1)+1
            c["last_used"]=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            found=c; break
    if not found:
        nc={"hash":h,"kind":kind,"resource":resource,"source":source,"usage_count":1,"created":time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),"last_used":time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        cases.append(nc); found=nc
    kb["cases"]=cases
    _save(kb)
    return found
