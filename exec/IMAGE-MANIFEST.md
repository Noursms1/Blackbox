# The attempt image: what a build must produce

**Status: unbuilt and unverified.** This file is a declaration of intent, not an inventory.
Nothing here says the image contains anything. The SBOM entry for these grammars is written
when an image has been built and something has read it, because an SBOM is a record of what was
observed inside an image and a declaration in that file would be a claim in the one place whose
whole purpose is to be fact.

## What a build must produce

The attempt image is `exec/Dockerfile`: a digest-pinned base, a runner account (uid 10001), and
the interpreter and shell the fixtures need. On top of that it must carry the four grammars the
engine parses with, at the engine's own versions, so the sandbox judges a file with the same
grammar that judged it outside:

| Distribution | Version | Wheel observed here (sha256) |
| --- | --- | --- |
| `tree-sitter` | 0.26.1 | `6dc56eb5260d5f4da19ba16c8aeac3d6829237ef0aaf7dda134d778d42969769` |
| `tree-sitter-javascript` | 0.25.0 | `9dc04ba91fc8583344e57c1f1ed5b2c97ecaaf47480011b92fbeab8dda96db75` |
| `tree-sitter-java` | 0.23.5 | `370b204b9500b847f6d0c5ad584045831cee69e9a3e4d878535d39e4a7e4c4f1` |
| `tree-sitter-go` | 0.25.0 | `04b3b3cb4aff18e74e28d49b716c6f24cb71ddfdd66768987e26e4d0fa812f74` |
| `tree-sitter-php` | 0.24.1 | `7a1404a30f2972498ace040b0029738b8dac45d0a12932ccb8b605eb94bafbe4` |

The versions are the ones `pyproject.toml` pins. The hashes are the artifacts **this
environment** resolved: CPython 3.10, x86_64, manylinux. The image's interpreter is 3.11, so a
builder must resolve the artifacts for that interpreter and record the hashes it fetched here
before the build counts - a hash that differs from this table is a stop and a decision, not a
warning to be scrolled past, because it is the difference between the artifact that was reviewed
and the artifact that is in the image.

## What is not claimed

- **That the image contains these grammars.** Nothing has built it. This file says what a build
  must produce.
- **That the containment property holds for them.** A grammar is a parser with a C core; adding
  it widens the attack surface of the image that runs untrusted input. The ruling accepted that
  cost for four languages at already-pinned versions, with YAML held back for its own reasons
  (`docs/REMEDIATION-RENDERING.md` carries the cell matrix).
- **That the cells are proved inside it.** The four quoted cells are measured outside the image,
  at these pins, in `tests/test_v180_the_pinned_parsers_read_the_rendered_value.py`. That is a
  measurement of the grammars, not of the image.

## What a builder records when it runs

1. The artifacts it fetched, with their hashes, replacing the table above or beside it.
2. The image digest the build produced.
3. The output of reading the image for those distributions, which is the SBOM entry's evidence.
