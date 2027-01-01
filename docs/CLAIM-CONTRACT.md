# The claim and the verdict

Status: draft for the owner's review, 1 January 2027, written against master
`8b9d759` (engine 0.8.6). Revision 2 of the same day: the seven decisions this
page had left open are ruled, and section 10 records them as settled rather than
as questions.

No part of this page is implemented in this tree. It is the contract the
implementation has to satisfy, and the places where the tree is silent are named
as gaps rather than filled in with a plausible sentence.

Scope: the seam where Blackbox judges a claim that Arsenal produced. The page
answers five questions: what a claim record carries, what each verdict means,
the rule that closes a claim, what crosses the seam and what comes back, and
what is ruled and what is not.

Every statement about the two repositories is tied to a path and a line. The
rulings this page rests on are the owner's, and they are listed with their dates
in section 0.

## 0. The rulings this page rests on

| Date (2026) | What it settled |
| --- | --- |
| 27 Dec, 02:31 | The split: Arsenal brings the claim and the evidence, Blackbox decides whether the claim deserves belief. Blackbox does not decide scope, does not do recon, does not run an exploit, and does not prove absence. |
| 27 Dec, 02:34 | The meaning of each verdict is written in the verdict itself, under named assumptions. Supported means the bundle as submitted is sufficient, not that Blackbox saw the truth. The assumptions are at least: the evidence is authentic and is what it says it is, the clock is sound, identity is bound to the actor, withholding did not remove a decisive field, and nothing was re-executed. Scope is checked against a verdict recorded at observation time. The verdict records the hash of its inputs, the claim schema version, the judge version and the assumptions version. |
| 27 Dec, 03:11 | Evidence counts only when it is tied to the target, the time, the claim, is blockable, and carries a hash. A recording that is none of those is not evidence. |
| 27 Dec, 03:12 | Every exchange in the bundle carries the actor who made it, not the claim as a whole. A temporal claim forces `clock_source` (whose clock, and how it is synchronised) and a mailbox or callback under our control. |
| 27 Dec, 03:21 | The minimum binding (target, time, claim, hash, blockability) enters the claim schema now, not at the packaging stage. A first real claim passes with `cannot_determine` and a named missing. The closure criterion, in four lines, is section 5. |
| 30 Dec, 11:48 to 12:05 | A verdict is two parts: the result, and the place of failure. The result words stay bound to the object judged: Blackbox judges a claim, Arsenal judges a finding. The place values are `event`, `arrival`, `understanding`, `none`. |
| 30 Dec, 12:26 to 12:29 | The two class fields, `engine_class` and `asserted_class`, are separate, and a finding's class stays open with an inventory of its producers as the first deliverable. |
| 1 Jan, 15:40 | The seven decisions this page left open, ruled. Section 10 records each one as settled. |

## 1. What exists today

The seam is not built. There is no claim record, no verdict record and no judge
in this tree. What exists is seven separate vocabularies across the two
repositories, and none of them is the claim verdict:

| # | Vocabulary | Values | Where |
| --- | --- | --- | --- |
| 1 | Blackbox claim class | `execution`, `structure`, `none`, with reachability kept beside the claim as its own fact | `blackbox/claims.py:18-29` |
| 2 | Blackbox report refusal | `cannot_determine` on a report whose run was refused | `blackbox/scanner.py:1345` |
| 3 | Blackbox capability status | `PROVEN`, `PARTIAL`, `INTERNAL_ONLY`, `PLANNED`, `UNVERIFIED`, `WITHDRAWN` | `docs/CLAIMS-VIEW.md:41-46` |
| 4 | Arsenal run verdict | `found`, `no_finding_in_checked_scope`, `not-checked` | `docs/VERDICTS.md:12-16` |
| 5 | Arsenal observation verdict | `supported`, `unsupported`, `cannot_determine` | `engine/observation/claims.py:39-42` |
| 6 | Arsenal proof-pack verdict | `supported`, `unsupported`, `cannot_determine` | `engine/proof_pack.py:84` |
| 7 | Arsenal admissibility | `eligible`, `ineligible`, `refused`, `not_assessed` | `engine/observation/admissibility.py:35` |

Two of them already say `supported` and `unsupported` about different objects,
and one of them says `cannot_determine` about a refused run rather than about a
claim. The contract does not unify the seven. It says which one crosses the
seam, and it makes the record type, not the word inside, say which judgment a
record carries.

What the seam is for is the owner's sentence of 27 December: the person who ran
the hunt is not the one who certifies its result. Arsenal's own pack verdict is
the producer's reading of its own chain (`docs/PROOF-PACK.md:61-74`), and it
stays inside Arsenal. The independent judge is the half that does not exist.

Blackbox's own boundary is already written down: it analyses the impact of what
reaches it and does not grant legitimacy to a result that preceded its analysis
(`docs/METHOD.md:62-77`). The claim contract is the first place where that
boundary has an object to act on.

## 2. The claim record

One record per claim. Blackbox is the canonical owner of that record, and the
store is append-only per engagement. Arsenal writes the claim and the references
to its evidence, reads the verdict back by id and hash, and keeps no second copy
of the record.

A claim is a sentence plus the evidence that the sentence is real; nothing else
enters the record.

### 2.1 Identity

| Field | Required | Holds | Refused when |
| --- | --- | --- | --- |
| `schema` | yes | the claim schema name and version, `blackbox-claim/1` | the name or the version is absent |
| `claim_id` | yes | a stable id, assigned once and never reused across revisions | it moves between revisions of the same claim |
| `engagement` | yes | the engagement the claim belongs to; the store is append-only within it | it is absent, or it changes across revisions of one claim |
| `record_type` | yes | `claim` | it names any other type, or a finding's verdict appears in it |
| `revision` | yes | the revision number, with `previous` linking the one before it | the link is absent, or does not name the revision before it |

`claim_id` is assigned once because rows get renumbered and a document that
cites an id has to keep resolving; the same rule already governs claim ids in
`docs/CLAIMS-VIEW.md:87-89`. Revisions are append-only for the reason Arsenal's
observation verdict gives at `engine/observation/claims.py:27-28`.

### 2.2 The sentence

| Field | Required | Holds |
| --- | --- | --- |
| `sentence` | yes | the sentence as it would be published, verbatim |
| `subject` | yes | what the sentence is about: `file:line` for a code claim, the endpoint and method for a web claim, the asset for anything else |
| `asserted_class` | yes | the class of the sentence: `execution`, `structure` or `reachability` |
| `engine_class` | yes | what the engine's evidence reached: `execution`, `structure` or `none` |

The two classes are separate, and section 8 says why. `asserted_class` is what
the sentence claims; `engine_class` is what the evidence reached. A sentence
that asserts reachability while the engine found no path is a coherent record:
`asserted_class: reachability`, `engine_class: none`.

### 2.3 Source

| Field | Required | Holds |
| --- | --- | --- |
| `target` | yes | the asset the sentence is about, as it appears in the scope list |
| `program` | yes | the program handle, with the profile version it was read from |
| `scope_snapshot` | yes | the hash of the scope list the target was matched against |
| `scope_verdict` | yes | `allowed` or not, the time it was recorded, and the asset and action it was recorded for |
| `policy_quote` | yes | the sentence in the program's policy that allowed the step, or a recorded silence |

A silence is recorded as a silence and never as a permission; that rule is
already written for the pack at `docs/PROOF-PACK.md:210-212` and applies here
unchanged.

### 2.4 Time

| Field | Required | Holds |
| --- | --- | --- |
| `observed_at` | yes | when the effect was observed, with its offset |
| `claimed_as_of` | yes | the moment the sentence speaks about, which is not always the moment of observation |
| `clock_source` | yes | whose clock produced both, and how it was synchronised |

`observed_at` and `claimed_as_of` are two fields because they answer two
questions: when we saw it, and what moment the sentence is a sentence about. A
verdict that cannot tell them apart will certify a sentence about last week on
the strength of a reading taken today, and the verdict pins `claimed_as_of` for
that reason.

A temporal claim is the class where a screenshot cannot settle anything: a race,
a webhook, a reset link, an expiry. Those claims are not decidable without a
sound clock and a mailbox or callback under our control, which is why
`clock_source` is required on every claim and not only on the temporal ones: the
record should not have to grow a field the first time someone asks.

### 2.5 Actor and owner

| Field | Required | Holds |
| --- | --- | --- |
| `exchanges[]` | yes, at least one | each request, its response, and the control request when the class needs one |
| `exchanges[].actor` | yes, per exchange | who made that exchange, bound to a verified identity |
| `resource_owner` | yes | whose resource or data the sentence is about |
| `callback_owner` | when the evidence is asynchronous | who owns the mailbox or callback that received the evidence |

The actor is per exchange and not per claim because "who did what" is the
question the judge has to answer, and an actor recorded once at the top of a
bundle cannot answer it for three exchanges made by three sessions.

### 2.6 Evidence and identity of the record

| Field | Required | Holds |
| --- | --- | --- |
| `evidence_set` | yes | the ids of the stored bytes, and the hash of the set |
| `evidence_set[].id` | yes | `sha256:` of the plaintext, so the id names exactly those bytes |
| `bundle_hash` | yes | the canonical hash of this record, computed over every field except `bundle_hash` itself |
| `pins` | yes | the policy, scope, class library and engine versions the claim stood on |

The evidence id is the hash of the bytes because a verdict that pins a set hash
is worth nothing if the bytes behind it are gone or were never kept; that is
already the rule of the evidence store at `engine/observation/evidence.py:2-25`.
The pin set follows `engine/observation/pins.py:9-21`, where a pin is a hash of
the thing and a pin set with a hole is refused rather than written.

### 2.7 Blockability

| Field | Required | Holds |
| --- | --- | --- |
| `withheld[]` | yes, possibly empty | what was withheld from the pack, why, and which fields of this record it removes |
| `decisive_fields_intact` | yes | whether withholding removed a field the verdict depends on |

Blockability is the property the owner asked for on 27 December: a claim can be
shown to a third party with its sensitive part withheld and still be judged. It
is a check, not a word.

A withheld entry that removes a decisive field does not make the record
malformed and is not a silent refusal. The claim is judged, and the verdict is
`cannot_determine` with a reason that names the withheld field, because the
judging conditions are incomplete and that is exactly what `cannot_determine`
exists to say.

### 2.8 What refuses a claim, and what is judged instead

Refusal before judgment is for a record that cannot define a claim at all, or
that is malformed. Everything else is judged and lands on a verdict with a named
reason. The first rule is the one the execution record already follows: a
missing field is a refusal to write, not a hole (`docs/EXECUTION-RECORD.md:28`).

Refused as a record:

1. A field that defines the claim is absent: `claim_id`, `engagement`,
   `record_type`, `revision`, `sentence`, `subject`, `asserted_class`,
   `engine_class`, `target`, `program`, `observed_at`, `claimed_as_of`,
   `clock_source`, `evidence_set`, `bundle_hash`, `pins`.
2. A verdict is already inside the record. A verdict is computed from the
   evidence, never declared by the producer; the pack already refuses a claim
   that arrives with a verdict (`docs/PROOF-PACK.md:70-72`,
   `engine/proof_pack.py:335`).
3. `bundle_hash` does not cover the record's contents.
4. `scope_verdict` was recorded after the observation, or is not bound to the
   asset and the action the sentence is about.
5. `evidence_set` names bytes the store does not hold.
6. `asserted_class` or `engine_class` is outside its set for this record type.

Judged, not refused:

7. `decisive_fields_intact` is false: the verdict is `cannot_determine` with a
   named reason, never a silent refusal and never `supported` or `not_supported`.
8. `scope_verdict` is recorded at the observation and says the program would not
   accept it: the claim stops in Arsenal with its admissibility record beside it,
   which is a recorded stop under the closure rule and not a verdict about the
   target (`engine/observation/admissibility.py:2-21`).

## 3. The verdict record

One record per claim, per revision of the claim, written by Blackbox.

| Field | Required | Holds |
| --- | --- | --- |
| `schema` | yes | `blackbox-verdict/1` |
| `record_type` | yes | `verdict` |
| `claim_id` and `claim_hash` | yes | which claim, and which revision of it, was judged |
| `claim_verdict` | yes | `supported`, `not_supported`, `cannot_determine` |
| `failure_place_primary` | yes | `event`, `arrival`, `understanding`, `none` |
| `failure_places_rest[]` | no | the other places of failure, without repeating the primary |
| `missing[]` | when `cannot_determine` | the named missing facts, from a closed table |
| `assumptions[]` | yes | the named assumptions the verdict rests on |
| `pins` | yes | the claim's pin set, plus `claimed_as_of`, the judge version and the assumptions version |
| `judge_version` | yes | the version of the rules that produced this verdict |
| `decided_at` | yes | when the verdict was written |
| `status` | yes | `current`, `superseded` or `withdrawn` |
| `hash` | yes | the canonical hash of this record, covering its contents |
| `previous` | from revision 2 | the revision and hash of the verdict before it |

`claim_verdict` is a claim's word. A finding's word is `confirmed`,
`not_confirmed` or `cannot_determine`, and it lives in `finding_verdict` on a
record whose type is `finding`. The two never share a field, because a reader
who sees one word cannot tell which object it is about; that is the confusion
the owner closed on 30 December at 11:55 and 12:01.

`not_supported` is the canonical spelling for a claim verdict. Arsenal's
`unsupported` stays the spelling of its own record vocabulary until that record
is migrated by a decision of its own, and no silent alias is created between the
two: a reader who finds `unsupported` on a claim verdict is reading a record
that predates this contract or a defect, not a synonym.

### 3.1 The place of failure

| Place | Says |
| --- | --- |
| `event` | the event itself is not established |
| `arrival` | the evidence is missing, late, or has a gap in time |
| `understanding` | the evidence arrived, and its reading is ambiguous or wrong |
| `none` | the evidence arrived, was read, and settled the claim |

The place is the second half of the verdict, not a comment on it. Two rules ride
with it, both the owner's:

- `supported` carries `none` and only `none`. `not_supported` and
  `cannot_determine` carry a real place, and `none` is refused for them. The
  place says why the claim did not hold, not that the judging succeeded.
- `none` and `no_failure` are not two names for the same thing in two systems.
  The value is `none` everywhere, and `event_not_established` is an explanation
  of a place, not a place.

An unknown place is not a fifth value. It is an old record with the field absent
plus a named reason, or a new record that is refused. Counting states it as
`unknown` and keeps it in the denominator rather than dropping it quietly.

### 3.2 The missing

`missing[]` names facts, not judgments, so a reader can go and record them. The
pattern is already in this tree: the provenance reasons name a fact that is
missing rather than an opinion about a number (`blackbox/provenance.py:82-112`),
and Arsenal's refusal reasons do the same (`engine/observation/reasons.py:19-50`).
The table is closed: a reason the table does not name is a defect, not a new
kind of missing.

### 3.3 A verdict is history, and is not rewritten

A verdict is bound to the policy version, the policy hash and `claimed_as_of`,
and it stays what it was. When the policy moves, the old verdict is not edited
and not recomputed in place: a re-evaluation under the new policy is a new
verdict that replaces the old one through an explicit record. If the new policy
retires the method the claim rested on, the old verdict is marked `superseded`
or `withdrawn` by a new record, never by a modification of the old one.

That is the same rule the tree already applies to measurements, where a change
in the tree, the engine or the config invalidates a number instead of quietly
replacing it (`blackbox/provenance.py:1-24`).

## 4. The three verdicts, and what each one assumes

| Verdict | Says | Does not say |
| --- | --- | --- |
| `supported` | the bundle as submitted is sufficient to establish the sentence, under the assumptions named in the record | that Blackbox saw the truth itself, or that the program will accept the finding |
| `not_supported` | the bundle contradicts the sentence, or proves less than the sentence | that the target is clean |
| `cannot_determine` | the bundle does not decide it, and `missing[]` names what would | that the claim is false, or that the judging failed |

The assumptions are the five the owner listed, and each one is carried by a
field rather than left to the reader:

| Assumption | Carried by | Checked by |
| --- | --- | --- |
| the evidence is authentic and is what it says it is | `evidence_set`, `pins` | the bytes are the ones the id names; the pins resolve |
| the clock is sound | `observed_at`, `claimed_as_of`, `clock_source` | a source is recorded, and both moments are stated |
| identity is bound to the actor | `exchanges[].actor` | each exchange names an actor |
| withholding did not remove a decisive field | `withheld[]`, `decisive_fields_intact` | the withheld list is checked against the fields the verdict depends on |
| nothing was re-executed | `exchanges[]`, `control` | the exchanges are the ones the run recorded, and the control is a recorded run, not a repeat |

A verdict that cannot name one of the five is not written. An assumption that
does not hold is not a verdict of `not_supported`: it is `cannot_determine` with
the assumption named in `missing[]`, because a broken assumption is a gap in the
judging conditions, not evidence about the target.

## 5. The rule that closes a claim

Four lines, in the owner's words of 27 December, amended the same night:

1. No claim leaves Arsenal without a verdict.
2. Only `supported` leaves as a claim.
3. `not_supported` stops and is recorded.
4. `cannot_determine` returns with a named missing.

The rule is a closure rule and not a quality bar. `cannot_determine` with a named
missing is a completed turn of the loop, which is why the first real claim's done
test accepts it. Requiring `supported` would reward picking an easy claim or
narrowing the sentence until it passes.

Two corollaries, both already the house rule in this tree:

- An empty verdict is not a pass. A run that could not prove it looked is
  `not-checked` and is never presented as a result (`docs/VERDICTS.md:18-20`).
- A refusal is a recorded outcome, not an absence (`engine/observation/reasons.py:2-8`).

## 6. The seam

**In.** The claim record of section 2, the evidence bytes it names, its pin set,
and Arsenal's admissibility record beside it. Admissibility is not part of the
verdict: a target outside the program's scope or a class the policy excludes does
not make a claim false, and calling it `not_supported` would tell a researcher a
real finding was disproved when the program simply would not accept it
(`engine/observation/admissibility.py:2-21`).

**Out.** The verdict record of section 3, and nothing else. The judge writes a
verdict; it does not edit the claim, the evidence, or the scope record. Arsenal
reads the verdict by id and hash.

**One verdict reaches the client.** A client sees one claim verdict, and it is
Blackbox's. Arsenal's pack verdict is an internal readiness reading: it is shown
as an evidence inventory and a state of completeness, without the word verdict
attached, so a reader never sees two `supported` verdicts about two different
things in one document.

**The judge is deterministic.** The same bundle judged by the same declared judge
gives the same verdict and the same hash. That is why the verdict pins the claim
schema version, the judge version and the assumptions version: the same bundle
with a different judge may give a different verdict, so reproducibility means
the same inputs and the same declared judge, not the same inputs alone.

**No signature yet.** The verdict is deterministic, versioned and recomputable
from its inputs, so the hash and the chain of input hashes are enough while the
verdict stays inside the two systems. A signature enters only if a verdict
crosses to a client or an outside party, and then with a named signer and a
published key management, because a signature without those is a picture of a
lock.

**The AI does not issue a verdict.** The model may read, search, summarise and
draft; it does not produce the word. The verdict is computed from the recorded
links, never declared (`docs/PROOF-PACK.md:70-72`), and the AI disclosure in the
pack says what the model did and what validated the result
(`docs/PROOF-PACK.md:218-223`). Blackbox has no model in its path today: the
engine is deterministic code, and its MCP surface is read-only over an exported
report (`blackbox/mcp.py:1-8`). The owner's rule of 25 December is the reason
this is a rule and not an accident: the AI is a query layer over the evidence,
not a source of truth.

## 7. The scope-check boundary

Blackbox does not read the policy and does not derive scope from it. It checks
four things about the scope verdict that Arsenal recorded:

1. it was recorded at the time of the observation, not reconstructed afterwards;
2. it is bound to the asset, the action and the time of the sentence;
3. it says `allowed`;
4. the asset is mechanically consistent with the recorded scope snapshot.

That catches a missing verdict, a verdict attached after the fact, and a scope
applied to the wrong asset. It does not catch Arsenal misreading the policy when
the snapshot itself is wrong. That stays Arsenal's responsibility and is named in
the assumptions, so a reader knows which failure the judge cannot see.

## 8. The two class fields

The word `claim` already carries two meanings in this tree, and the contract
separates them rather than renaming one:

- `engine_class` is the engine's classification of what the evidence reached:
  `execution`, `structure`, `none` (`blackbox/claims.py:18-23`). It moves when
  the evidence improves.
- `asserted_class` is the class of the sentence: `execution`, `structure`,
  `reachability`. It does not move when the evidence improves, because the
  sentence did not change.

Keeping one field for both would make a record whose class changes while its
sentence stays the same, which breaks reproducibility and the record's identity.
The model already keeps reachability beside the claim as its own fact
(`blackbox/claims.py:25-29`, `blackbox/probability.py:816-819`), so the split
follows what exists rather than inventing a third field.

On a claim record both fields are closed. On a finding record `engine_class` is
open, because a finding's category is a free string with a default
(`blackbox/models.py:78`) whose values come from scattered producers and from
rule packs. The class is a record fixed by version: a value is added by adding a
producer and its fixtures, and an unknown class is never mapped to a near class
by resemblance. Closing a list from the values seen so far would miss one
generated elsewhere, so the first deliverable before any closing is an inventory
of the producers: who writes the category, from what, and which values are
rule-generated. `FileRecord.category` is a different thing with the same name
(`blackbox/models.py:16-18`) and is not part of that inventory.

## 9. What this page does not decide

Out of scope for the page, and named so it is not assumed settled:

- the price of a judged claim, and the shape of the delivery;
- how a program's acceptance is modelled, which is `engine/acceptance.py`'s;
- the retention of evidence against the life of the verdict, beyond the rule
  that a tombstone keeps the id and the reason
  (`engine/observation/evidence.py:18-22`);
- the migration of Arsenal's own record vocabulary, which is its own decision
  and not a consequence of this page.

## 10. The seven decisions, as ruled

Ruled by the owner on 1 January 2027. Each one is settled here and is not a
question in this page.

1. **The spelling of the second value.** `not_supported` is canonical for a claim
   verdict, as recorded on 30 December. Arsenal's `unsupported` stays the
   spelling of its own record vocabulary until that record is migrated by a
   decision of its own, and no silent alias exists between the two.
2. **Where the claim record lives.** Blackbox is the canonical owner: one
   append-only record per engagement. Arsenal sends the claim and the evidence
   references and reads the verdict by id and hash, and keeps no second copy.
3. **The signature over the hash.** Not now. The verdict is deterministic,
   versioned and recomputable from its inputs, so the hash and the chain of
   input hashes are enough internally. A signature enters only if a verdict
   crosses to a client or an outside party, and then with a named signer and a
   published key management.
4. **Arsenal's pack verdict beside the Blackbox verdict.** No. The client sees
   one claim verdict, from Blackbox. The pack verdict is internal readiness,
   shown as an evidence inventory and a state of completeness without the word
   verdict, so two `supported` verdicts about two different things never appear
   in one document.
5. **Closing the finding's class.** Not before the inventory of producers. The
   class is a record fixed by version, a value enters with a producer and its
   fixtures, and an unknown class is not mapped to a near class by resemblance.
6. **`decisive_fields_intact` false.** The claim is judged, and the verdict is
   `cannot_determine` with a named reason: not a silent refusal, and not
   `supported` or `not_supported`. Refusal before judgment is kept for fields
   whose absence prevents defining the claim at all, identity and time.
7. **The policy moves.** The old verdict is not rewritten. It is bound to the
   policy version, the policy hash and `claimed_as_of`, and it stays historical
   as issued. A re-evaluation under a new policy is a new verdict that replaces
   it through an explicit record, and a policy that retires the method marks the
   old verdict `superseded` or `withdrawn` by a new record, never by an edit.

## 11. Evidence index

| Statement | Evidence |
| --- | --- |
| Blackbox's claim vocabulary is three values with reachability beside it | `blackbox/claims.py:18-29` |
| The claim field on a row carries the class, and reachability is its own fact | `blackbox/probability.py:816-819` |
| A refused run's report says `cannot_determine` | `blackbox/scanner.py:1345` |
| The four provenance states, and reasons that name a missing fact | `blackbox/provenance.py:56`, `:82-112` |
| A number that moved is invalidated and named, not silently replaced | `blackbox/provenance.py:1-24` |
| A missing field is a refusal to write, not a hole | `docs/EXECUTION-RECORD.md:28` |
| One claim vocabulary, shared and tested for drift | `docs/DECISIONS.md:21` |
| Capability statuses are derived, and claim ids never move | `docs/CLAIMS-VIEW.md:37-46`, `:87-89` |
| A run that could not prove it looked is `not-checked`, never a result | `docs/VERDICTS.md:12-20` |
| The report's MCP surface is read-only | `blackbox/mcp.py:1-8` |
| A finding's category is a free string with a default | `blackbox/models.py:78` |
| Arsenal's observation verdict pins its evidence set and its reasons | `engine/observation/claims.py:37-42`, `:206-237` |
| Arsenal's refusal reasons name facts, from a closed table | `engine/observation/reasons.py:19-50` |
| Arsenal's pins are hashes of the things, not of dates | `engine/observation/pins.py:9-21` |
| Admissibility is not a verdict | `engine/observation/admissibility.py:2-21`, `:35-37` |
| Evidence is kept by hash, encrypted, with an end | `engine/observation/evidence.py:2-25` |
| The pack's verdict is computed from tags, never declared | `docs/PROOF-PACK.md:61-74`, `engine/proof_pack.py:84`, `:116`, `:335`, `:504` |
| A tool verdict and a pack verdict answer different questions | `docs/PROOF-PACK.md:76-96` |
| Every verdict, hash and redaction entry is computed by code | `docs/PROOF-PACK.md:218-223` |
| Blackbox does not grant legitimacy to a result that preceded its analysis | `docs/METHOD.md:62-77` |
