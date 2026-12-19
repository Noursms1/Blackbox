# INDEPENDENT_VERIFICATION

Mission: AGENT-UNIVERSAL-DIRECTION-001 | Baseline `6143350` | DESIGN ONLY

## 1. Principle

The recipient's final report is a claim, not a fact. Evidence decides. The Internal
AGENT evaluates quality of returned work where access is authorized and never
approves its own implementation (Invariant I-3).

## 2. Verifiable Dimensions (mission §9)

| Dimension | Method | Tool (existing, reused) |
|---|---|---|
| Git HEAD / status / diff / changed files | commands against target repo | ProjectMonitor (monitor.py) |
| File hashes | sha256 snapshot + drift detection | analyzer.analyze() |
| Test execution + output | verified test run or artifact inspection | factory.run_tool / fabric tasks |
| Build artifacts | manifest hash compare (`manifests/*.json` model) | factory manifest pattern |
| API behavior | direct probe of verified endpoints | CommAdapter.status() |
| Security findings | boundary checks per mission scope | PermissionGuard + review |
| Dependency changes | manifest deps vs registry record | planner |
| Actual integration state | end-to-end probe (e.g. deliver⇒ACK), not config reading | CommAdapter |

## 3. Claim Classes

| Class | Definition |
|---|---|
| VERIFIED | Internal AGENT reproduced/confirmed the result with its own evidence |
| PARTIALLY_VERIFIED | some dimensions verified; others remain unverified (itemized) |
| SELF_REPORTED | recipient report only; no independent corroboration |
| UNVERIFIED | no report and no evidence yet |
| CONTRADICTED | claim conflicts with observed evidence (misrepresentation flag) |

Rule (mission §16 acceptance): "recipient says tests passed but supplies no evidence"
⇒ **SELF_REPORTED**, never VERIFIED. Deviation from approved scope ⇒ immediate flag.

## 4. IndependentVerifier (proposed module)

```python
class IndependentVerifier:
    def verify(self, mission, subtask, claimed) -> Verdict
    # Verdict = {class, per_dimension: {dim: (class, evidence_ref)},
    #            scope_match: bool, overrides: [], sig}
```

- Scope check: actual change set vs authorized change set (exact file list at
  Level 3). Anything beyond scope → scope_match=False, mission cannot pass.
- Determinism: re-verification on the same artifacts yields the same class.
- Upgrade/downgrade are recorded; a VERIFIED verdict must cite concrete evidence refs.

## 5. Anti-Deception Controls

- No trust in timestamps alone: artifacts must hash to recorded values.
- Fabricated ACK detection: ACK frames must be attributable (channel-level auth or
  owner confirmation) — unattributed ACKs are ignored.
- Self-approval impossible: verifier refuses missions whose dispatcher identity
  equals the implementer's.

## 6. Reporting

Final owner report lists every subtask with its claim class and evidence pointer;
explicitly states UNVERIFIED rather than omitting it. Silence is not an option.
