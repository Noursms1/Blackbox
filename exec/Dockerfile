# The attempt image: what imported code is allowed to run inside.
#
# The base is pinned by digest, not by tag. The digest is passed at build time
# so an unpinned build cannot happen by accident: with BASE_DIGEST unset the
# build fails rather than resolving a tag that moved.
#
# P1 carries the interpreter and the shell the fixtures need. P2 adds the JDK
# and the offline Maven repository as a separate layer with its own digest.

ARG BASE_DIGEST
FROM python:3.11-slim-bookworm@${BASE_DIGEST}

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# The grammars the engine parses with, at the engine's own versions, so the sandbox judges a
# file with the same grammar that judged it outside. UNBUILT AND UNVERIFIED: see
# exec/IMAGE-MANIFEST.md, which states what a build must produce and what it must record. No
# SBOM entry exists for these until an image has been built and read.
COPY requirements-parsers.txt /tmp/requirements-parsers.txt
RUN pip install --no-cache-dir -r /tmp/requirements-parsers.txt \
 && rm -f /tmp/requirements-parsers.txt

RUN groupadd --gid 10001 runner \
 && useradd --uid 10001 --gid 10001 --create-home --shell /usr/sbin/nologin runner \
 && mkdir -p /work /out \
 && chown 10001:10001 /work /out

USER 10001:10001
WORKDIR /work

# No ENTRYPOINT on purpose: the runner passes the command, and the record
# carries the argv it passed.
CMD ["python3", "--version"]
