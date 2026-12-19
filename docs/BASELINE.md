# BLACKBOX 0.8.5 baseline

Locked as the reference point for evaluating 0.8.5 and for comparing later
releases against it.

## The numbers

Measured at commit `86064f8` on master, 2026-12-19. Build caches
(`__pycache__`, `*.pyc`) are excluded from every count, and this file is
excluded from the `docs/` count so the number stays the one it records.

| Area | What is counted | Value |
| --- | --- | --- |
| `blackbox/` | files | 48 |
| `blackbox/` | active Python files | 48 |
| `blackbox/` | Python lines | 9,788 |
| `tests/` | files | 50 |
| `tests/` | passing tests | 206 |
| `tests/` | run time | about 10 seconds, warm cache |
| `docs/` | files | 8 |
| `docs/` | lines | 922 |
| `archive/` | files | 413 |
| `archive/` | archived Python lines | 12,656 |
| repository | commits | 91 |
| repository | tags | v0.2.0 through v0.8.5 |

How each number is produced, so a later test measures the same thing:

```
find blackbox -type f -not -path "*__pycache__*" | wc -l
find blackbox -name "*.py" -not -path "*__pycache__*" | wc -l
find blackbox -name "*.py" -not -path "*__pycache__*" -print0 | xargs -0 cat | wc -l
find tests -type f -not -path "*__pycache__*" | wc -l
python -m pytest
find docs -type f | wc -l
find docs -type f -print0 | xargs -0 cat | wc -l
find archive -type f | wc -l
find archive -name "*.py" -print0 | xargs -0 cat | wc -l
git rev-list --count HEAD
git tag
```

## How to read this state

The active code, `blackbox/` and `tests/`, is the basis for judging what the
product can do today. Nothing else is.

The 206 tests prove covered behaviour. They are not evidence of commercial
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

## Constraints

The scope of 0.8.5 does not change. It is legacy system intelligence:
discovery, migration risk assessment, a modernization roadmap, evidence for
every conclusion, and business impact. Automatic code conversion and system
rebuilds are out of scope.

206 passing tests are not evidence that the product is commercially complete.

## Provenance

- Repository: `Noursms1/Blackbox`, branch `master`, commit `86064f8`.
- Tags present: v0.2.0, v0.3.0, v0.4.0, v0.5.0, v0.5.1, v0.6.0, v0.7.0,
  v0.8.0, v0.8.1, v0.8.2, v0.8.3, v0.8.4, v0.8.5.
- The test suite runs as a non-root user; `conftest.py` aborts a root run
  because root masks the read-only and rollback guarantees.
