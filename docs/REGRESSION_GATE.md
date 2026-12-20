# The regression gate every engine change passes

The OldSupply fixture (`tests/fixtures/oldsupply`) is not a demo. It is the
project every engine change is measured against, because it already caught four
defects in the engine itself: files that were never read, a file format turned
into a security risk, a credential reported where there was only a placeholder,
and three missing analysis families.

A change to the engine is not accepted until all of this holds. The first two
are tests; the rest are the judgement a change has to pass, written here so the
rule does not depend on anyone remembering it.

## What is enforced by tests

1. **The fixture runs in full, and the result is compared with the approved
   goldens.** `tests/test_v116_report_equivalence.py` compares every section of
   the report on the fixture and on the small legacy sample, field by field, and
   the whole document as one string. `tests/test_v112_occurrence_equivalence.py`
   compares the probability view with its own stored copy.
2. **No secret reaches any section of the report.**
   `tests/test_v120_regression_gate.py` writes the whole bundle for the fixture
   and scans every artefact for the synthetic values, not only the finding's
   excerpt.

## What a person has to check

3. **Every added or removed finding or risk is reviewed and explained, not
   counted.** A changed count is not a result. The entry says which finding
   appeared or disappeared, on which file and line, and why the new evidence
   supports or refuses it.
4. **Nothing unproven is turned into a claim.** A finding may say what its path
   shows and must say what it does not show: a query call outside the file, a
   guard it did not see, a size it cannot compute. A target that cannot be
   proven stays unfound, and the report says so rather than inventing a finding
   to fill the table.
5. **An intentional difference is documented before the change is accepted**,
   in `CHANGELOG.md` with the commit, and in the pull request or note that
   accompanies it. "The golden changed" is never the explanation; the reason the
   old value was wrong, or the reason the new one is right, is the explanation.

## When the goldens may be re-taken

Only in the same change that alters the result on purpose, and only with the
diff explained item by item. Re-taking a golden to make a failing test pass,
without saying what moved, is the one thing this gate exists to stop.
