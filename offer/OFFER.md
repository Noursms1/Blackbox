# Two engagements

Most decisions about a system are made on claims nobody checks. A penetration test
says a class of defect was not found. A vendor says the old system is understood and
can be replaced for a figure. A scanner says a service is exposed. Each of those is a
claim with evidence behind it, and the evidence is rarely read closely enough to say
whether it carries the claim.

This page describes two engagements. The first builds a picture of an old system before
you sign a contract that assumes the picture already exists. The second examines a claim
you already hold.

Both sell the same thing: what the evidence supports, what it does not, and the
decision that can be taken on that basis. Nothing else.

| Engagement | Who it is for | What you receive | Price |
| --- | --- | --- | --- |
| Legacy system assessment before modernisation | The owner of an old system, before signing a modernisation contract or accepting a vendor's offer | The system inventory and its coverage limits, dependencies and risks, the unknowns, the decision options, and the acceptance questions to put to the vendor | EUR 950 for the first two pilot clients, then EUR 2,500 for one system |
| Claim examination | Someone holding a security or technical claim who needs to know whether the evidence supports it | A verdict per claim, supported, unsupported or cannot be determined, with the evidence record and, where the record does not settle the claim, the measurement that is missing, named | EUR 499 for up to three claims |

## What is not sold

- A subscription, or an account on a service.
- A licence to the analysis engine.
- A rewrite of your system.
- A scanner report with a count of bugs.

If one of those is what you need, this is not the offer, and it is better said here
than three emails in.

## Legacy system assessment before modernisation: EUR 950 for the first two clients, then EUR 2,500 for one system

You are about to sign something that assumes your old system is understood: a
modernisation contract, a migration, a vendor's fixed-price offer. The estimate in
front of you is built on a picture of the system that someone else made, and the
exclusions are where the money goes.

The assessment gives you your own picture first, with its edges drawn.

You receive:

- The inventory. Every file the assessment saw, with one state each: analysed, walked
  but not analysed, or not walked. The three counts add to the total by construction,
  and a row that cannot be classified stops the report instead of disappearing into an
  "other" column.
- The coverage limits. What could be read and what could not, per language, with the
  unanalysed files named by extension and by kind rather than summarised.
- Dependencies. What the system imports and depends on, with the import graph kept
  separate from the call graph.
- Risks, with the evidence behind each and an index to it. Where a risk cannot be
  assessed, the row says unknown and gives the reason instead of a score.
- The unknowns. What was not measured, and what measuring it would take.
- The decision options. What can be decided on the picture you now have.
- The acceptance questions to put to the vendor. The questions to ask before signing,
  drawn from the gaps the assessment found.

What the last measurement produced. Five open-source legacy systems were measured on
26 December 2026, each at a recorded commit: boto (Python), ruby-sass (Ruby), fleet (Go),
struts1 (Java) and PHPExcel (PHP). None of them is a client system; they are public repositories, chosen
for the spread of languages.

| System | Language | Project call sites | Resolved | Share |
| --- | --- | --- | --- | --- |
| boto | Python | 11,411 | 1,110 | 9.7% |
| ruby-sass | Ruby | 8,271 | 1,161 | 14.0% |
| fleet | Go | 2,013 | 502 | 24.9% |
| struts1 | Java | 15,010 | 3,893 | 25.9% |
| PHPExcel | PHP | 17,139 | 2,791 | 16.3% |

The share is the part of the project's own call sites that the analysis could resolve
to a definition. The denominator counts the calls it resolved plus the calls it refused
for a reason inside the code; calls it refused as external, into a library or outside
the module, are reported separately and left out of the share. Across those five
systems the share runs from 9.7% to 25.9%. Every assessment names the tree it read and
the share its conclusions rest on. A call the analysis cannot resolve is not evidence
that no call exists, which is why every assessment states that share beside its
conclusions rather than under them.

Then 150 of the resolved links were checked by hand. 149 were right. The one that was
wrong was a Java method call to a name defined twice in its file: the analysis keys a
method by its name, so the arguments never entered the decision and the link landed on
the other definition. The error is in the tool, it is known, and it is written here
rather than rounded away. The sample was checked by the analyst who ran the
measurement, not by an outside party, and 150 rows is a small sample. Most of those rows,
112 of 150, were calls resolved inside a single file, which are the easiest edges to get
right; only 38 crossed into another file, which is where a wrong target is most likely,
so read the rate as a rate about mostly same-file calls. Treat 149 of 150 as what it is:
the rate on that sample, not a promise about your system.

How long it takes. Ten business days from a pinned source tree and an agreed scope,
covering one system and one primary stack. Anything larger is scoped and priced before
it starts rather than after. The clock does not start until the inputs are complete: the
pinned tree, the scope, and the name of the primary stack.

## Claim examination: EUR 499 for up to three claims

You hold a claim. It may be in a report you commissioned, in a vendor's proposal, in a
disclosure, in a filing, or in something a partner asserted in a meeting. You have to
decide whether to act on it, repeat it, or challenge it.

The examination returns one verdict per claim, from three values:

- **Supported.** The evidence covers the claim's date and supports it.
- **Unsupported.** The evidence covers the claim's date and contradicts it.
- **Cannot be determined.** No evidence covers the claim's date, or the evidence that
  exists cannot carry it. The verdict names the measurement that would settle it.

Every verdict carries the record it rested on: the rule that decided it, the evidence
items considered, the period each item actually covers, and the assumption the timing
rests on. A verdict you cannot inspect is not worth the money.

What it examines today: three families of claim. Whether a DNS name points at a named
target, and whether a path answers. Whether an account or a namespace exists. And
composite claims built from those. A claim outside those families is refused by name
rather than answered by approximation, and that refusal is stated before you pay.

What the fee covers. You bring the claim. The examination is evidence work, not
testing: we read the evidence you already hold, and we draw on public sources, which the
report names. Up to 12 evidence items across the three claims. The fee does not include
access to your private systems, active testing, or any measurement that needs a
credential at your end. Where settling a claim needs a measurement of that kind, the
verdict is cannot be determined and the measurement is named, with its own price,
separately.

What we cannot tell you: there is no accuracy figure for the examination, and we will
not quote one. It has not been run against a reference corpus, so an agreement rate
would be invented. What is true and worth knowing is how it behaves when the evidence
runs out. It answers cannot be determined and names the missing measurement instead of
choosing the likelier answer. That refusal is the product. A wrong verdict is worse
than an open question, because you would act on it.

How long it takes. Five business days from a complete claim and its evidence, or from
access to the public sources the examination names. The clock does not start until those
are complete.

## The pilot terms

The first two legacy assessments are EUR 950 instead of EUR 2,500. The lower price is in
exchange for permission to use the work as a case study. You can require that your code
is not shown and your name is not used, and nothing is published as a case study until
you have read the redacted text and approved that text itself. That approval is given
for each case study, not once at contracting.

## Payment

Half in advance and half on delivery. The legacy assessment is EUR 950 under the pilot
terms and EUR 2,500 after them. The claim examination is EUR 499 for up to three claims.
Prices are in euro.

## Terms

What is promised: the deliverables listed for each engagement, in writing, with the
evidence and the limits the analysis actually has.

What is not promised: that your system is secure, that a modernisation will succeed or
cost what an estimate says, that a claim is true beyond the evidence, or that a verdict
will be the one you hoped for. The analysis is provided as it is, without warranty of any
kind, express or implied, to the maximum extent permitted by law.

Liability: indirect, incidental, special, exemplary and consequential loss, and loss of
data, profit, revenue, business or goodwill, are excluded to the maximum extent
permitted by law. Direct liability under an engagement is limited to the fee paid for
that engagement.

Governing law: the laws of the Arab Republic of Egypt, and the courts of Cairo have
exclusive jurisdiction.

Ownership: the report on your code belongs to you. The software, the rules and the
method stay with the owner. Each engagement is delivered under a written agreement, and
that agreement governs it. This page is the offer, not the agreement.

## Who you are dealing with

Nour Samir Mohamed El-Sayed Omar, Egypt. Contact: [address to be confirmed].

## What you are buying

Not a product, and not a promise that your system is safe or that a modernisation will
work. You are buying the state of the evidence: what it supports, what it does not,
what is missing, and what can be decided without the missing part. If the answer is
that the evidence does not settle your question, that is the answer you get, in
writing, with the measurement that would settle it named.

To start: reply to the message that carried this page.
