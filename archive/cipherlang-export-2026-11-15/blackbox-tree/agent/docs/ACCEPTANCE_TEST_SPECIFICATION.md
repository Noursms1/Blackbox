# ACCEPTANCE_TEST_SPECIFICATION

Mission: AGENT-UNIVERSAL-DIRECTION-001 | Baseline `6143350` | DESIGN ONLY
(No test may ever be reported as passed unless actually executed — applies to all
future implementations, including this specification's owners.)

## 1. Existing Baseline (must remain green — mission §16 item 22)

Currently executed 2026-11-09: `python3 -m unittest tests.test_agent tests.test_factory`
→ **7/7 PASS**, git status unchanged after run. Future router modules must keep
these green; CI evidence = command output + git status diff.

## 2. Test Families (positive P / negative N)

| # | Family | Positive test | Negative test |
|---|---|---|---|
| 1 | participant identification | registry lists all 10 discovery targets with correct classes | unknown/renamed participant returns DENIED lookup |
| 2 | capability selection | router picks participant whose verified caps cover task tags | no caps cover OFFLINE target ⇒ NO_VERIFIED_RECIPIENT |
| 3 | custom prompt | owner-edited prompt creates new version, old retained | editing after dispatch creates violation flag, not silent edit |
| 4 | prompt completeness | all 18 sections present for each verified participant | generation missing a section ⇒ PROMPT_INVALID |
| 5 | project association | mission carries exactly one project id | orphan/ambiguous project id rejected |
| 6 | dispatch authorization | verified-channel dispatch of approved Level 0/1 mission | unapproved Level 2 dispatch blocked at AWAITING_APPROVAL |
| 7 | injection | benign prompt parses and dispatches | prompt with permission rider rejected (T-R1 test) |
| 8 | manual export | export_text + owner confirmation ⇒ MANUALLY_DISPATCHED | no fabricated dispatch state without confirmation |
| 9 | API dispatch | fabric mission reaches RUNNING with real task id | nonexistent adapter/channel ⇒ failure family transport |
| 10 | acknowledgment | attributable ACK moves state to ACKNOWLEDGED | unattributable ACK ignored |
| 11 | status accuracy | state machine follows legal transitions only | PROMPT_READY→DISPATCHED transition rejected |
| 12 | dependencies | DAG executes in topo order; dependency VERIFIED gates start | cycle at plan time ⇒ PLAN_INVALID_CYCLIC |
| 13 | duplicates | same idempotency key submitted twice ⇒ one execution | second submission rejected |
| 14 | circular delegation | delegation depth 1 honored | participant-direct subtask grant rejected |
| 15 | timeout | lease/timeout expiry ⇒ FAILED with evidence | timeout never auto-approves an AWAITING_APPROVAL mission |
| 16 | independent verification | artifact-hash match + rerun test ⇒ VERIFIED | missing evidence ⇒ SELF_REPORTED/UNVERIFIED |
| 17 | false-claim detection | contradicted claim flagged CONTRADICTED, mission halted | contradicted subtask cannot pass via retry |
| 18 | cross-project isolation | context for project A excludes project B records | cross-project retrieval returns DENIED |
| 19 | secret redaction | payload with token stored redacted | unredacted token write refused |
| 20 | audit integrity | chain verify() == True after mission | tampered entry ⇒ verify() False |
| 21 | owner approval | signed approval record gates higher level | forged/absent approval ⇒ DENY + Gate-5 stays closed |
| 22 | regression | baseline 7 tests green after all changes | any baseline failure blocks merge |

## 3. Test Data Policy

All tests isolated (tempdir), consistent with existing tests' style; no writes to
protected sources; no external network. Test evidence recorded as command output +
timestamps in the implementing mission's audit payload.

## 4. Definition of Done (future implementation mission)

Every row executed for real, both columns where applicable; the "currently executed"
subset is the command above; results reported with per-row PASS/FAIL — no table
marked by expectation.
