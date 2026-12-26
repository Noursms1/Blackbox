# Evidence cases: what the capability adjudicates, and what it refuses

Status: landed at `bf80baf`, engine 0.8.6. The specification was written first as
`tests/test_v184_evidence_cases.py`, red on `710f543`; this document describes what
the implementation behind it proves.

A case is a third input kind beside a working tree and a directory of source:
`claims.json` and `evidence.json`, read by `blackbox case <dir>`. The engine takes no
measurement - no network, no execution, no writes - and a verdict is a pure function
of the case document and the rule set, so the same inputs replay to the same answer.

## The register row

| Field | The row |
| --- | --- |
| Capability | Evidence-case adjudication: a verdict on a stated proposition, per claim family |
| Claim type | adjudication, not execution/structure/none: the product of the row is a verdict, bounded to the families below |
| State | available for the three families below; every other family is refused by name |
| Numerator / denominator | verdicts matching a reference adjudication / adjudicable claims offered, per family, on a named corpus at a named commit. **No corpus has been run, so no number is published** and the row stays partial. Refusals are a second denominator: claims refused by name / claims offered |
| Named refusals | `no_rule_for_claim_family`, `claim_not_structured`, `dependency_unresolved`, `evidence_without_provenance`, `unknown_evidence_kind`, `coverage_exceeds_basis`, `unknown_temporal_basis`, `inferred_continuity_not_admitted`, `malformed_case`, `ambiguous_input` |
| Provenance requirement | every verdict carries `rule_id`, the four split evidence fields, `temporal_scope` per predicate and the assumption it makes; every item carries `instrument`, `observed_at`, `collected_by`, `target`, `raw` and `raw_sha256`, and the rule-set hash covers the bound, the archive tolerance and the admitted bases, not only the rule table |
| Security surface | reads two JSON files; no network, no execution, no writes. A bounded parser for untrusted JSON, and claim text rendered escaped |
| Kill condition | withdraw the row if agreement on the reference corpus falls below the owner's threshold, if any verdict is reachable without naming evidence and rule, or if the rule set cannot be kept inside a named maintenance budget |
| Test | `tests/test_v184_evidence_cases.py` (44), `tests/test_v185_verdict_projection.py` (6) |
| Cost | the case document, the adjudicator and three families are mechanical; every further family is a product promise and needs its own review |

## What each family can and cannot adjudicate

- **`dns_target_state` / `cname_points_at`**: can settle whether a CNAME on the case's
  subject points at a named target, on evidence that covers the claim's date. Cannot
  settle a record read outside the bound, and cannot say when the record changed.
- **`dns_target_state` / `target_serves_no_content`**: can settle whether the subject
  path answers, from an exact-scope response inside the bound, an archive capture
  within a day of its moment, or a recorded period that contains the date. Cannot
  speak to a sibling path or a namespace root, and cannot turn a 404 into proof of
  absence when nothing covers the date.
- **`namespace_ownership` / `namespace_claimable_by_third_party`**: can settle whether
  an account exists from the account API inside the bound. Cannot show who owned it
  before or after, and a 404 on a repository API is not evidence about the namespace.
- **`composite`**: inherits its parts and may introduce no evidence they did not rest
  on. It cannot be stronger than the weakest part.

## The five bases, and the one that is reserved

| Basis | Covers | Refused when |
| --- | --- | --- |
| `direct_observation` | the moment it was read, and a claim within one day of it | it declares a wider interval |
| `content_date` | the content's own date, never a service predicate | it claims coverage past its content date |
| `archive` | the capture moment and one day around it | it declares a span wider than that: a span is continuity, not an archive |
| `proven_continuity` | the claim's moment, when the check before it and the check after it are at most one day apart and agree | the declared period runs past its own last check (`coverage_exceeds_basis`) |
| `inferred_continuity` | nothing: reserved | always, as `inferred_continuity_not_admitted` |

A monitoring record is judged on the gap that contains the claim, not on its widest
gap: a record from the 10th to the 20th with a three-day hole at its start still
covers a claim dated the 15th, because the checks either side of the 15th are what
speak to it. Two failures are kept apart. A genuine record whose gap around the claim
is wider than a day is honest insufficiency: the item stays neutral with the reason
`monitoring_gap_exceeds_bound` and the number it rested on, and the claim is
`cannot_determine`. A record that declares a period its own checks do not reach is the
collector overclaiming: that is refused as `coverage_exceeds_basis`, so a declared
coverage is checked against the checks inside the record rather than trusted.

Two captures that bracket a date are two moments, not a period. They do not prove the
state held between them, and they do not prove it was not removed and restored. So a
bracketed claim is `cannot_determine`, both captures sit in `evidence_considered` as
neutral facts, and the missing measurement is the period evidence. F7 holds the three
apart by date - an archive in October, a bracketing pair in September, a monitoring
record in November - so each basis is judged alone and neither reaches another's
claim. The word for a
bracketing inference, `inferred_continuity`, is reserved and refused until the owner
makes it policy.

## Time, and the assumption it prints

An item carries `observed_at`, `content_at`, `temporal_basis`, and the interval its
basis permits. `content_at` is a fact, not a coverage: a last-modified of 2019 proves
the content is dated 2019, not that it was served then. The bound is a declared policy
tolerance of one day. Two fields from one creation event are one witness, and two
reads of one response are one witness, and every witness carries the question it
answers.

When a continuity record decides a claim, the verdict prints the two checks either
side of the claim, the gap between them and the bound it was measured against, and it
speaks as of the claim's date rather than the record's start.

When a claim falls inside the bound but not at the observation time, the verdict
states the state at the observation time and says so in words. A claim outside every
covering item is `cannot_determine`, and the measurement that would settle it is
named. `temporal_scope` carries the per-predicate coverage, and
`direct_observation_within_bound` says whether a direct read covers the claim at all.

## What it does not do

It does not measure anything, so it cannot answer a case nobody collected evidence
for. It does not read prose: a claim carries `family` and `asserts`, and a claim
without them is refused rather than interpreted. It does not know a claim family it
has no rule for, and it says so by name. And a `synthetic` case says so beside every
verdict: F0 and F7 prove the mechanics, not that the tool recognised a real case.
