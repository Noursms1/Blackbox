# SECURITY_THREAT_MODEL
Risks: cross-project leakage, owner escalation, subscriber→private, container escape, impersonation, injection, secret leak, revocation mid-run, resource exhaustion, dependency compromise, audit tamper, unsafe export.
Existing: AUTH fail-secure, ACTIVE membership, tenant isolation, traversal block, snapshot immutable, hash-chained audit.
Residual: R-REVOCATION-DURING-RUN (checkpoint at start only), R-PAGINATION-MEMORY, R-BRIDGE-IMPLICIT.
