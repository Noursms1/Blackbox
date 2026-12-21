# ADR-018 — BLACKBOX Virtual Runtime

**Status:** Architecture Direction Approved — Implementation Pending Spike
**Date:** 2026-12-21
**Owner:** Nour Samir Mohamed El-Sayed Omar
**Scope:** a second product beside BLACKBOX Core. Nothing in this ADR changes the
status of the risk layer: the probability model stays `PARTIAL — NOT ACCEPTED`,
calibration stays `BLOCKED`, owner facts stay `NOT PROVIDED`, and R-001 stays
`MEDIUM — CONDITIONAL` until their own conditions are met.

This is approval of a direction, not approval to build. Approval to build comes
only after the Spike in §7 passes and its results are accepted.

## 1. Context

BLACKBOX today is a static analyser. It reads a tree, records what it read, and
says plainly what it could not prove: a path in a graph is not a path taken, and
no trace means no execution evidence. That honesty is the product's value and its
limit — it can never say "this code ran".

The owner has approved an architecture that closes that loop for Android
applications: static analysis of an application, a policy decision about whether
and how to run it, a runtime that runs it without the host device, a monitor that
records what actually happened, and behavioural analysis that returns to the core
as evidence rather than as opinion.

The repository contains no proposal document for this direction: `docs/` has no
ADR series before this file, and the only ADRs in the tree are `0000-template.md`
and `0001-hybrid-tree-sitter-regex-ir.md` under
`archive/cipherlang-export-2026-11-15/blackbox-tree/docs/adr/`, both about the
parsing architecture. The alternatives in §4 are the ones named in the approved
decision; where a reason is not recorded, §4 says so rather than inventing one.

## 2. Problem

A static report cannot distinguish code that runs from code that exists. The
consequence is measured in this repository: on curated-arsenal all 58 findings
carry `claim: none`, because no entry point reaches them in the analysed graph,
and the probability model can only reach the probability of execution where
something shows the path is used. Runtime evidence is the only thing that moves a
finding from "unproven" to "observed", and a real device cannot be the place that
happens: running unknown code on a phone is not a controlled experiment.

## 3. Decision

The owner approved these architectural decisions. Each is a constraint on the
implementation, not a suggestion:

1. **The runtime is independent of BLACKBOX Core.** Two products, separated at the
   level of dependencies and execution, not one product with a mode.
2. **A separate Android product** carries the runtime.
3. **Hybrid on top of Bcore**: the runtime is built on Bcore rather than on a
   container written from scratch.
4. **The Bcore Adapter is the single integration point.** Nothing else in the
   system talks to Bcore.
5. **A Policy & Trust Layer replaces a Security Engine**: risk assessment,
   execution policy and evidence, not a scanner with a verdict.
6. **A Compatibility Layer** stands between the runtime and the application.
7. **Static → Runtime → Behavioral Analysis** is the order of evidence, and each
   stage may only claim what its own evidence supports.
8. **The product interface comes before engine proof.** The interface may be
   specified first; implementation waits for the Spike.

### The closed loop

```
BLACKBOX static analysis   APK, permissions, components, native libraries, indicators
        ↓
Policy & Trust             risk assessment, execution policy, evidence
        ↓
BLACKBOX Virtual Runtime   Bcore adapter, virtual users, compatibility layer
        ↓
Runtime Monitor            observed events, coverage, execution evidence
        ↓
Behavioral Analysis        conclusions bounded by what was observed
        ↓
BLACKBOX Core              evidence, not verdicts
```

Every runtime event keeps its **source**, its **recording time** and its
**coverage level**, and observed events may not become conclusions wider than
they prove. The four states this repository already uses for traces apply
unchanged: `OBSERVED_EXECUTION`, `OBSERVED_NOT_EXECUTED`, `NOT_OBSERVED`,
`INSUFFICIENT_COVERAGE`, and silence is never a negative observation.

## 4. Alternatives

The decision names the alternatives below. Verdicts are the owner's; a rationale
is quoted where the decision records one, and marked **not recorded** where it
does not. An ADR that manufactures its own history is worse than one with a gap.

| # | Alternative | Verdict | Reason |
| --- | --- | --- | --- |
| A | One product, runtime inside BLACKBOX Core | Rejected | Two products separated at the level of dependencies and execution (decision 1). The reasoning beyond that separation is **not recorded**. |
| B | Adopt a Bcore fork directly | Rejected for now | No fork before every dependency is reviewed (pinned constraint 5). |
| C | Plugins, Xposed or device spoofing to reach into the app | Rejected for the trial version | Pinned constraint 4. The reasoning is **not recorded** beyond the rejection. |
| D | Work Profile as the isolation mechanism | Kept as an alternative | Kept for isolation the engine cannot guarantee (pinned constraint 6). |
| E | Real Android users (secondary user) as the isolation mechanism | Kept as an alternative | Same as D. |
| F | A Security Engine as a first-class component | Replaced | A Policy & Trust Layer replaces it (decision 5). |
| G | Static analysis alone, no runtime | Rejected by the decision | The direction is Static → Runtime → Behavioral (decision 7). No separate rationale is recorded. |
| H | An emulator or a stock AVD as the runtime | **Not in the record** | The proposal that would have compared runtime substrates is not in the repository; whether this alternative was considered is unknown. |

## 5. The six constraints pinned in this ADR

1. **Two products, separated at the level of dependencies and execution.** The
   runtime's dependencies are not the core's, and the core never executes the
   application.
2. **Virtual Users are not a security boundary that Android enforces.** They are a
   mechanism for running and observing an application. No artefact may describe
   them as a sandbox the operating system guarantees.
3. **Data encryption is not protection against malicious code inside the host.**
   Encryption protects data at rest from readers who do not have the key; code
   running inside the same host with the key in memory is outside what it can
   promise.
4. **No Plugins, no Xposed, no device spoofing in the trial version.**
5. **No fork adopted before every dependency is reviewed** — licences, notices and
   provenance.
6. **Work Profile and real Android users stay on the table** as the isolation
   mechanism for anything the engine cannot guarantee.

## 6. Trust boundaries

Each boundary states what a component may claim, and what it may not.

| Boundary | May claim | May not claim |
| --- | --- | --- |
| BLACKBOX Core (static) | what it read, with file and line | that anything ran |
| Policy & Trust | a risk assessment, an execution policy, the evidence behind both | that Android enforces the isolation the policy assumes |
| Bcore Adapter | that a request crossed into Bcore and what came back | that Bcore's behaviour is BLACKBOX's behaviour; it is the only component that talks to Bcore |
| Virtual Runtime | that the application ran, under the compatibility layer, inside this runtime | that the runtime is a security boundary Android enforces (constraint 2) |
| Virtual Users | isolation between runs, as configured | that encryption protects against code inside the host (constraint 3) |
| Runtime Monitor | events it observed, with source, recording time and coverage level | that an unobserved line did not run; that a file it never watched is unaffected |
| Behavioral Analysis | conclusions bounded by the observed events and their coverage | anything wider than the events prove; a behaviour it did not observe |

The monitor's vocabulary is the one this repository already tests: four states,
and only the two observed states are evidence about execution.

## 7. The Spike — a gate, not a step

No implementation starts until every condition below passes. The Spike runs on
Android 14, 15 and 16 with real builds.

| # | Condition | Passes when |
| --- | --- | --- |
| S1 | Three reference applications, including WebView, camera and files | each runs under the runtime and each of the three capabilities is exercised |
| S2 | Two independent versions of the same application, plus data-leak tests | the two versions run in isolation from each other and no data crosses between them in the leak tests |
| S3 | Actual tests on Android 14, 15 and 16 | the results exist per version, not as a claim about a version |
| S4 | Isolation limits tested, and what is actually reachable documented | the documented limits match what the tests observed |
| S5 | A complete dependency inventory with licences and notices | every dependency is listed with its licence, and the notices are produced |
| S6 | A review of Bcore's source, the fork, and provenance integrity | the review is written, and the fork's provenance is traceable |

**Any failed condition means the decision is re-evaluated.** A failure is not
hidden, not softened, and not converted into a partial pass. The Spike's results
are the input to the owner's acceptance, and nothing in this ADR pre-empts it.

## 8. Dependencies

- **Bcore**, reached only through the Bcore Adapter. Version, licence, notices and
  provenance are Spike conditions (S5, S6), not assumptions.
- **Android 14, 15 and 16**, each tested separately (S3).
- **WebView, camera and file access**, exercised by the reference applications
  (S1).
- **A dependency inventory** for the runtime product, complete enough to ship
  notices (S5).
- **The evidence vocabulary already in the repository**: the four trace states,
  the claim vocabulary, and the rule that a missing observation is not a negative
  one.

## 9. Acceptance gates for the build

If the Spike passes and the owner accepts it, the build is accepted only when:

1. every runtime event carries its source, its recording time and its coverage
   level;
2. no artefact describes Virtual Users as a security boundary Android enforces;
3. no artefact presents encryption as protection against code inside the host;
4. no Plugins, Xposed or device spoofing ships in the trial version;
5. Work Profile and real Android users are documented as the fallback for
   isolation the engine cannot guarantee;
6. the dependency inventory and notices are complete for the shipped build;
7. the closed loop in §3 is demonstrated end to end on one application: static
   finding, policy decision, runtime event, monitored coverage, behavioural
   conclusion no wider than the events.

## 10. When this decision is rolled back

- Any Spike condition fails and the owner does not accept a re-scoped Spike.
- Bcore's licence, notices or provenance cannot be established: the runtime is not
  built on a dependency nobody can account for.
- The isolation limits cannot be documented from tests, only asserted.
- Any artefact describes Virtual Users as a boundary Android enforces, or
  encryption as protection against in-host code: the claim is withdrawn and the
  direction re-reviewed before any further build.
- Event provenance cannot be carried from the monitor into the core: the loop
  stops at static analysis, and the product ships as static analysis with no
  runtime claim.

## 11. Consequences

**Positive.** The core gains a second kind of evidence: what ran, with coverage,
instead of only what exists. A finding can move from `none` to `OBSERVED_EXECUTION`
with a recording behind it. The policy layer makes the decision to run an
application explicit and reviewable.

**Negative.** Two products to maintain, a dependency on Bcore that must be
reviewed and kept, and a monitoring surface whose coverage limits will be
disputed by anyone who wants a simpler answer. The trial version is deliberately
narrow: no plugins, no spoofing, which means some applications will not run.

**Neutral.** The risk layer is unchanged. This ADR adds a source of evidence; it
does not change how the core weighs what it has, and it does not move any status.

## 12. What this record does not contain

- The proposal that compared runtime substrates (Bcore, container, emulator,
  device farm). It is not in the repository, so the alternatives are the ones the
  decision names and their reasoning beyond that is missing.
- The reasoning behind rejecting plugins, Xposed and spoofing beyond the decision
  itself.
- Any measurement. No Android device, no Bcore build and no reference application
  has been run for this ADR. The Spike exists because none of this is proven yet.
