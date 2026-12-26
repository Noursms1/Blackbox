# Blackbox: two engagements

Blackbox examines claims and old systems. It sells what the evidence supports, what it
does not, and the decision that can be taken on that basis.

| Engagement | Who it is for | What you receive | Price |
| --- | --- | --- | --- |
| Claim examination | Someone holding a security or technical claim who needs to know whether the evidence supports it | A verdict per claim, supported, unsupported or cannot be determined, with the evidence record and the missing measurement named | EUR 499 for up to three claims |
| Legacy system assessment before modernisation | The owner of an old system, before signing a modernisation contract or accepting a vendor's offer | The inventory and its coverage limits, dependencies and risks, the unknowns, the decision options, and the acceptance questions to put to the vendor | USD 950 for the first two pilot clients, then USD 2,500 for one system |

**Claim examination.** You hold a claim, from a report, a vendor, a disclosure or a
filing, and you have to decide whether to act on it. You receive one verdict per claim,
from three values: supported, unsupported, or cannot be determined. Each carries the
evidence it rested on and the period that evidence covers. Where the evidence does not
settle the claim, the verdict says so and names the measurement that would settle it.

Today it examines three families of claim: whether a DNS name points at a named target
and whether a path answers, whether an account or namespace exists, and composites of
those. A claim outside them is refused by name rather than approximated. There is no
accuracy figure for this examination and we do not quote one: it has not been run
against a reference corpus. What it does at the edge is the offer. It refuses rather
than guesses.

**Legacy system assessment.** You are about to sign a contract or accept an offer built
on someone else's picture of your old system. You receive the inventory with one state
per file and the counts adding to the total, the coverage limits per language with the
unanalysed files named by extension and kind, dependencies, risks with their evidence,
the unknowns, the decision options, and the acceptance questions to put to the vendor
before you sign.

Five open-source legacy systems were measured on 25 December 2026: boto, ruby-sass,
fleet, struts1 and PHPExcel. Across those five the analysis resolved between 10.4% and
25.2% of each project's own call sites, and an assessment names the tree it read and
the share its conclusions rest on. Of 150 resolved links checked by hand, 149 were
right; the one error was a Java method keyed by name that ignored its arguments. Most of
those links, 112 of 150, were calls inside a single file, the easiest edges to get right,
and only 38 crossed into another file, where a wrong target is most likely.

**Pilot terms.** The first two assessments are USD 950 instead of USD 2,500, in exchange
for permission to use the work as a case study. You can require that your code is not
shown and your name is not used.

**Payment.** Half in advance, half on delivery. Claim examination EUR 499 for up to
three claims.

**Not sold.** A subscription, an engine licence, a rewrite, or a scanner report with a
count of bugs.

The report on your code belongs to you. The software and method stay with us.

To start, reply to the message that carried this page.
