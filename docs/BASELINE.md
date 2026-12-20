# BLACKBOX 0.8.5 baseline

Locked as the reference point for evaluating 0.8.5 and for comparing later
releases against it.

## The numbers

Measured at commit `ad7cc2b` on master, 2026-12-20. Build caches
(`__pycache__`, `*.pyc`) are excluded from every count, and this file is
excluded from the `docs/` count so the number stays the one it records.

| Area | What is counted | Value |
| --- | --- | --- |
| `blackbox/` | files | 59 |
| `blackbox/` | active Python files | 59 |
| `blackbox/` | Python lines | 14,677 |
| `tests/` | files | 70 |
| `tests/` | passing tests | 362 |
| `tests/` | run time | about 13 seconds, warm cache |
| `docs/` | files | 13 (12 excluding this file) |
| `docs/` | lines | 1,393 (excluding this file) |
| `demo/` | files | 9 |
| `archive/` | files | 413 |
| `archive/` | archived Python lines | 12,656 |
| repository | commits | 149 |
| repository | tags | v0.2.0 through v0.8.5 |

How each number is produced, so a later test measures the same thing:

```
find blackbox -type f -not -path "*__pycache__*" | wc -l
find blackbox -name "*.py" -not -path "*__pycache__*" | wc -l
find blackbox -name "*.py" -not -path "*__pycache__*" -print0 | xargs -0 cat | wc -l
find tests -type f -not -path "*__pycache__*" | wc -l
python -m pytest
find docs -type f | wc -l
find docs -type f ! -name BASELINE.md -print0 | xargs -0 cat | wc -l
find archive -type f | wc -l
find archive -name "*.py" -print0 | xargs -0 cat | wc -l
git rev-list --count HEAD
git tag
```

## What a report says about itself

Every report opens with a criterion-status block: the six criteria, each marked
met, partial or not met, with the measured reason. The likelihood criterion is
partial at this version, because a path in the structure is not evidence that the
path is taken and the analysis collects no trace and no log. The block also
carries the six-question check, one row per finding, so a reader can see which
questions each finding answers and which are UNKNOWN.

## How to read this state

The active code, `blackbox/` and `tests/`, is the basis for judging what the
product can do today. Nothing else is.

The 362 tests prove covered behaviour. They are not evidence of commercial
value: they say which behaviours are checked, not whether the product is worth
buying, complete, or correct about a system it has never seen.

The archive is the CipherLang export. Its files must not be counted as
BLACKBOX capability, and its line count is recorded only so the archive is not
mistaken for the product.

## The four criteria for judging a release

1. Accuracy of understanding legacy systems.
2. Accuracy of migration risk assessment.
3. Quality of repair prioritisation.
4. Safety of the patch, verification and approval cycle.

A release is judged against all four. Strength in one does not offset a
failure in another, and a release that cannot be judged on one of them is not
ready to be judged at all.

### Criterion 2 in detail

Migration risk assessment has three measurable axes:

- **Technical risk**: finding the technical problems, the dependencies and the
  blockers.
- **Business impact**: the effect of each problem on operation, business
  continuity, cost and time.
- **Risk prioritisation**: separating critical, high, medium and low, and
  ordering treatment by actual severity.

Criterion 2 now covers business impact and priority classification as well as
technical risk. The four criteria stay four; this is what the second one
means.

### The six questions every risk must answer

1. What is the problem?
2. What is the evidence?
3. What is the likelihood?
4. What is the business impact?
5. What is the priority of fixing it?
6. Why did it get that priority?

The purpose of the measurement is whether BLACKBOX can help an institution
make a migration decision, not whether it can produce a list of code errors.
A report that answers questions 1 and 2 and stops has described code, not
risk.

## Constraints

The scope of 0.8.5 does not change. It is legacy system intelligence:
discovery, migration risk assessment, a modernization roadmap, evidence for
every conclusion, and business impact. Automatic code conversion and system
rebuilds are out of scope.

362 passing tests are not evidence that the product is commercially complete.

## Provenance

- Repository: `Noursms1/Blackbox`, branch `master`, commit `ad7cc2b`.
- Tags present: v0.2.0, v0.3.0, v0.4.0, v0.5.0, v0.5.1, v0.6.0, v0.7.0,
  v0.8.0, v0.8.1, v0.8.2, v0.8.3, v0.8.4, v0.8.5.
- The test suite runs as a non-root user; `conftest.py` aborts a root run
  because root masks the read-only and rollback guarantees.

## Which commit these numbers describe

The counts above were measured at commit `ad7cc2b`, and that is the commit the
report in this baseline was built from: the report was produced from that
tree, and `git diff ad7cc2b HEAD --stat` shows no change to `blackbox/` or
`tests/`. A later commit that touches only documentation leaves the numbers
true; a later commit that touches code does not, and the numbers must be
re-measured and this line changed with them.

## توضيح اختلاف عدد الملفات بين خطّي الأساس

كان الجرد السابق يسجل 96 ملفاً لأنه كان يحتسب ملفات Python المترجمة (".pyc") ضمن إجمالي الملفات.

أما الجرد الحالي فيسجل 50 ملفاً وفق نطاق احتساب مختلف يستبعد ملفات ".pyc".

هذا الاختلاف ناتج عن تغيير طريقة الجرد، وليس حذفاً أو اختفاءً لملفات المصدر.

لا يجوز تفسير الفرق بين الرقمين باعتباره انخفاضاً في حجم المشروع أو فقداناً للملفات.

One note on that number: the table above now reads 51 because two modules,
`blackbox/probability.py` and `blackbox/statements.py`, were added after this
note was written. The note
explains the difference between the earlier 96 and the 50 it was written
against; it is not a second change of counting scope.

## Correction to the docs line count

The earlier entry of 1,473 lines was measured over the whole of `docs/`,
including this file, which contradicts the rule stated above that this file is
excluded. Re-measured at `b41e4e2` under the stated rule it is 1,328 lines over
the other 11 files. The earlier figure was not a change in the documentation; it
was the wrong counting scope.
