# The claims view

Status: draft for the owner's review, 25 December 2026.
Scope: how a publishable claim is represented. This is a view over the capability
register, not a second table, so a claim cannot drift from the row that supports it.

## 1. The rule it enforces

From gate 0: every sentence in a presentation is supported by a row, or it is
deleted. The view exists so that support is mechanical: a claim is a register row
plus the evidence that the row is real, and nothing else.

Two consequences, both deliberate:

- There is no way to add a claim that is not a capability row. If a sentence needs a
  claim and no row exists, the row is written first and the sentence waits.
- A claim's status is derived from evidence, not typed by hand. Where the evidence is
  missing, the status says so rather than the author's confidence.

## 2. The columns

The view carries every column of the capability register — claim type, denominator,
refusal reasons, provenance requirement, security surface, kill condition, test,
cost — plus four:

| Added column | What it holds | Where it comes from |
|---|---|---|
| `claim_id` | CL-nnn, stable, never reused | assigned when the row is first published |
| `status` | one of the six statuses below | derived, see section 3 |
| `evidence` | the artefact that shows the row is real: test name, measurement file, page section | the row's test field and the run record |
| `last_verified` | date and engine version the evidence was produced at | the run that produced it |

`last_verified` is not a review date. It is the date the evidence was produced, with
the engine version and the tree hash that produced it, so a stale claim is visible as
stale rather than as old-but-probably-fine.

## 3. Status, and what each one requires

| Status | Requires | Fails to hold it when |
|---|---|---|
| PROVEN | a numerator, a denominator, a named tree and commit, and a test that fails without it | any of the four is missing |
| PARTIAL | a named list of what is missing, per row | the gap is described as "in progress" rather than named |
| INTERNAL_ONLY | evidence that exists but is not publishable outside | the evidence is a private run with no record |
| PLANNED | a row with a denominator, refusals and a test, and no implementation | it is described as a capability rather than a plan |
| UNVERIFIED | a claim with no evidence yet | it is published as though it had any |
| WITHDRAWN | the claim was made and is now removed, with the reason | it is deleted rather than marked |

WITHDRAWN is a state, not a deletion: the claim was made in public, so its withdrawal
is part of the record. CL-011 (digital sovereignty) and CL-013 (the numeric ratings)
sit there now.

## 4. How the view is produced

1. Read the capability register rows. Each row is one claim.
2. Attach `claim_id`, and derive `status` from the row's own fields:
   - no implementation and a full row → PLANNED;
   - implementation and a passing test with a denominator → PROVEN, provided the
     denominator and the tree are recorded;
   - implementation with named gaps → PARTIAL, with the gaps listed;
   - a claim with no row at all → it cannot enter the view, and the sentence that
     needed it is deleted.
3. Attach `evidence` and `last_verified` from the run that produced the number.
4. Render. The view is regenerated, never hand-edited.

## 5. Worked examples, from rows that exist

- **Row 1, input contract.** Status PARTIAL. Evidence: 41 tests in
  `tests/test_input_contract_matrix.py`, green at engine 0.8.6, plus the manifest
  module. It proves the contract's own invariants on fixture trees. It leaves open
  classification by marker and by .gitattributes, which are named as gaps in the row,
  and it is not landed in the repository yet.
- **Row, evidence-case adjudication.** Status PARTIAL. Evidence: `docs/EVIDENCE-CASES.md`
  and `tests/test_v184_evidence_cases.py` (44) with `tests/test_v185_verdict_projection.py`
  (6), green at `b891b7d`. It proves the contract on eight fixtures and refuses every
  family it has no rule for. It leaves open the corpus: no reference adjudication has
  been run, so the row has no numerator and no denominator and no number may be
  published from it.
- **Row 25, Baseline and Delta.** Status PLANNED. Evidence: none; the row's test is
  written as a contract to satisfy, not as a passing test. It leaves open the finding
  identity contract and the manifest landing.
- **Appendix ب١, code modification.** Not a claim at all: a scope decision, recorded
  as out of scope with the reason. It does not get a claim id.

## 6. What the view does not do

It does not measure anything itself, it does not publish, and it does not decide
whether a claim is commercially safe to make. It holds the row, the status, the
evidence and the date; the sentence in a presentation either points at a claim id or
does not exist.

## 7. Two questions, as decided

- **Claim ids do not follow row numbers.** Rows get renumbered when the register is
  reorganised, and a claim id that moves breaks every document citing it. A claim id
  is assigned once and stays where it is, independent of the row's position.
- **INTERNAL_ONLY is absent from an external document rather than printed in it.**
  The status describes the internal state of a claim; printing it externally would
  announce a gap in the middle of a commercial document. The claim id is reserved and
  the claim is simply not cited outside.

Both are reversible on the owner's word: the first is one line in the generator, the
second is one filter in the renderer.
