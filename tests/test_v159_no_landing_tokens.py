# -*- coding: utf-8 -*-
"""No landing marker survives a push.

A progress line names the commit that carries the step, and a commit cannot
contain its own sha. The workaround every landing uses is a token that the person
landing the work replaces with the real sha - a marker in angle brackets that
spells out which commit it is waiting for.

That workaround has one failure mode, and it shipped: the substitution is a step
someone has to perform, and when it is skipped the token is published. A
placeholder in a progress log is worse than a missing line, because it looks like
evidence and cites nothing.

This test is the guard. It fails when the token appears anywhere in the tracked
tree, so a landing that forgets the substitution cannot be pushed green, and the
nine that were already published are repaired rather than remembered.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

#: The marker, and the other spellings a landing tool might emit.
# Built from parts so this file does not itself contain the literal it forbids:
# a guard that trips on its own source is a guard nobody keeps.
_TOKENS = ("sha-of-this-", "sha_of_this_")
_SUFFIX = "commit"
TOKENS = tuple(prefix + _SUFFIX for prefix in _TOKENS) + (("SHA-OF-THIS-" + _SUFFIX.upper()),)


def _tracked_files() -> list[str]:
    completed = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True)
    if completed.returncode != 0:
        pytest.fail(
            "git ls-files failed, so this check cannot run and cannot pass: "
            + (completed.stderr or "").strip()
        )
    return [line for line in completed.stdout.splitlines() if line.strip()]


def test_no_landing_token_is_tracked():
    hits = []
    for name in _tracked_files():
        path = ROOT / name
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for token in TOKENS:
            if token in text:
                for number, line in enumerate(text.splitlines(), start=1):
                    if token in line:
                        hits.append("%s:%d %s" % (name, number, token))
    assert not hits, (
        "a landing marker was published instead of a sha: " + "; ".join(hits)
    )
