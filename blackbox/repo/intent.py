"""Intent-only materialisation: the patch is built from the live file, never stored.

A proposal for a ``SEC-SECRET`` item stores the replacement **kind** and its **reference**,
never the replacement text and never a patch. A patch for a secret carries the secret's
bytes, and a file on disk is an artefact that gets copied, backed up, indexed and read. So
the patch is materialised at validate and apply time, from the file as it is now:

- the source identity the proposal recorded - a keyed digest of the file's bytes - must
  match, or the materialisation refuses ``stale_source``. There is no search for a nearby
  line: a line number that moved is a file that changed, and guessing which line was meant
  is how a tool edits the wrong one;
- the detector runs again over the span and refuses ``secret_not_found`` when the line
  holds no secret and ``multiple_secrets_in_span`` when it holds more than one. A proposal
  is a claim about a line; the claim is checked against the line, not remembered from when
  it was made;
- the rendering must be a proved cell (``repo/render.py``) and the edited file must parse,
  because a repair that breaks the file is a second kind of damage;
- the digest of the materialised patch is keyed (``linkdigest``) and is what an approval
  names, so the approval covers exactly the bytes that will be applied.

Nothing here hands the secret to a caller that stores it. The materialised patch is held in
memory, fed to ``git apply`` on stdin and never written to a file. ``masked_patch`` is the
same change with the value replaced, and that is the one a report, a CLI or a log may show.

One function materialises, and propose, verify and apply all call it: a second
implementation of "what this intent becomes" would be a second answer to the same question.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from blackbox import linkdigest
from blackbox.redact import find_secret_spans, redact_spans
from blackbox.repo import render as render_mod

INTENT_SCHEMA = "blackbox.proposal.intent.v1"

#: Every refusal this module makes, by name. A caller prints the name; a test asserts it.
STALE_SOURCE = "stale_source"
SECRET_NOT_FOUND = "secret_not_found"
MULTIPLE_SECRETS = "multiple_secrets_in_span"
LINE_OUT_OF_RANGE = "source_line_out_of_range"
SOURCE_UNREADABLE = "source_unreadable"
OUTPUT_DOES_NOT_PARSE = "output_does_not_parse"
PATCH_DIGEST_MISMATCH = "proposal_patch_mismatch"
KIND_MISSING = "proposal_kind_missing"
UNSAFE_PATH = "unsafe_source_path"
#: The key that made the proposal's digests is no longer the current one. The name is the
#: one `linkdigest` puts at the front of its own message, and the one verify and apply use.
DIGEST_KEY_ROTATED = "digest_key_rotated"

#: The detector re-run is recorded with the result it produced, so an approver can see that
#: it ran rather than take it on trust.
DETECTOR = "blackbox.redact.find_secret_spans"


class IntentError(RuntimeError):
    """A materialisation that cannot be made, with the name of the reason."""

    def __init__(self, message: str, *, reason: str, exit_code: int = 2):
        super().__init__(message)
        self.reason = reason
        self.exit_code = exit_code


@dataclass(frozen=True)
class Intent:
    """What one intent becomes against one file, right now."""

    patch_text: str
    masked_patch: str
    digest: str
    path: str
    line: int
    language: str
    context: str
    kind: str
    ref: str
    source_sha256: str

    def evidence(self) -> dict[str, Any]:
        """What the proposal records about this intent. Digests and names, never values."""

        return {
            "schema": INTENT_SCHEMA,
            "patch_stored": False,
            "source": {
                "path": self.path,
                "line": self.line,
                "sha256": self.source_sha256,
            },
            "detector": DETECTOR,
            "replacement": {
                "kind": self.kind,
                "ref": self.ref,
                "renderer_version": render_mod.RENDERER_VERSION,
                "cell": f"{self.language}/{self.context}",
            },
            "note": (
                "the patch is materialised from the file at verify and apply time and is "
                "not stored: a patch for a secret carries the secret, and a stored patch "
                "is an artefact that gets copied. The digest names the materialised patch, "
                "so an approval covers exactly the bytes that will be applied"
            ),
            "refuses": {
                STALE_SOURCE: "the file's bytes no longer match the digest recorded here",
                SECRET_NOT_FOUND: "the recorded line holds no secret any more",
                MULTIPLE_SECRETS: "the recorded line holds more than one secret",
                OUTPUT_DOES_NOT_PARSE: "the edited file does not parse in its own language",
                PATCH_DIGEST_MISMATCH: "the materialised patch is not the patch that was proposed",
                DIGEST_KEY_ROTATED: "the key that made this proposal's digests has been retired",
            },
        }


def build_patch(rel_path: str, original: str, updated: str) -> str:
    """A single-hunk unified diff for a whole-file edit. The only place a patch is built."""

    old_lines = original.splitlines(keepends=True)
    new_lines = updated.splitlines(keepends=True)

    def norm(lines: list[str]) -> list[str]:
        if not lines:
            return []
        if not lines[-1].endswith("\n"):
            lines = lines[:-1] + [lines[-1] + "\n"]
        return lines

    old_lines = norm(old_lines)
    new_lines = norm(new_lines)
    out = [f"--- a/{rel_path}\n", f"+++ b/{rel_path}\n",
           f"@@ -1,{len(old_lines)} +1,{len(new_lines)} @@\n"]
    out.extend(f"-{line}" for line in old_lines)
    out.extend(f"+{line}" for line in new_lines)
    return "".join(out)


def _read_source(source_root: Path, rel_path: str) -> tuple[Path, bytes]:
    path = Path(rel_path)
    if not rel_path or path.is_absolute() or ".." in path.parts or rel_path.startswith(".git/"):
        raise IntentError(
            f"{UNSAFE_PATH}: {rel_path!r} is not a path inside the source tree",
            reason=UNSAFE_PATH,
        )
    target = (source_root / rel_path).resolve()
    try:
        target.relative_to(source_root.resolve())
    except Exception as exc:  # noqa: BLE001 - any escape is the same refusal
        raise IntentError(
            f"{UNSAFE_PATH}: {rel_path!r} escapes the source tree",
            reason=UNSAFE_PATH,
        ) from exc
    if not target.is_file():
        raise IntentError(
            f"{SOURCE_UNREADABLE}: {rel_path!r} is not a file in the source tree",
            reason=SOURCE_UNREADABLE,
        )
    try:
        return target, target.read_bytes()
    except OSError as exc:
        raise IntentError(
            f"{SOURCE_UNREADABLE}: {rel_path!r} could not be read ({exc})",
            reason=SOURCE_UNREADABLE,
        ) from exc


def from_proposal(conn: Any, *, proposal: Any, source_root: Path) -> Intent:
    """Build a stored proposal's patch from the live file, or refuse by name."""

    item = conn.execute(
        "SELECT * FROM update_items WHERE id = ?", (int(proposal["item_id"]),)
    ).fetchone()
    if item is None:
        raise IntentError(
            f"ledger item {proposal['item_id']} not found", reason="ledger_item_missing"
        )
    file_row = conn.execute(
        "SELECT path, language FROM files WHERE id = ?", (int(item["file_id"]),)
    ).fetchone()
    if file_row is None:
        raise IntentError("the ledger item's file not found", reason="ledger_file_missing")
    kind = str(proposal["replacement_kind"] or "") if "replacement_kind" in proposal.keys() else ""
    if not kind:
        raise IntentError(
            f"{KIND_MISSING}: proposal {int(proposal['id'])} records no replacement kind,"
            " so it is not an intent this build can read. Propose the item again",
            reason=KIND_MISSING,
        )
    line = proposal["source_line"] if "source_line" in proposal.keys() else None
    return materialise(
        source_root=source_root,
        rel_path=str(file_row["path"]),
        line=int(line) if line is not None else item["last_line"],
        language=str(file_row["language"] or "") or "Environment File",
        kind=kind,
        ref=str(proposal["replacement_ref"] or ""),
        alg=str(proposal["digest_alg"] or linkdigest.LEGACY_ALG)
        if "digest_alg" in proposal.keys()
        else linkdigest.LEGACY_ALG,
        expected_source_sha256=(
            str(proposal["source_sha256"] or "") if "source_sha256" in proposal.keys() else ""
        ),
        expected_digest=str(proposal["patch_sha256"] or ""),
    )


def materialise(
    *,
    source_root: Path,
    rel_path: str,
    line: int | None,
    language: str,
    kind: str,
    ref: str = render_mod.PLACEHOLDER,
    alg: str = linkdigest.ALG,
    expected_source_sha256: str = "",
    expected_digest: str = "",
) -> Intent:
    """Build this intent's patch from the live file, or refuse with the reason by name.

    ``expected_source_sha256`` and ``expected_digest`` are empty when the intent is being
    written (propose) and set when it is being read back (verify, apply). The same function
    does both, so what is written and what is checked cannot drift apart.

    ``alg`` names the key generation. At propose it is ``linkdigest.current_alg()``; at
    verify and apply it is the algorithm the proposal recorded. One algorithm covers both
    digests - the file's identity and the patch - because both are made in one act under
    one key. **The identity does not survive a rotation, on purpose**: an approval binds a
    patch digest made under the old key, so a rotation voids the approval too, and an
    intent that outlived its approval would be checkable against a file and not applicable.
    A bare family (a row written before the generation was recorded) skips the generation
    check and computes under the current key, which after a rotation would make an
    unchanged file simply differ - and be accused of ``stale_source``. Recording the
    generation is what makes that refusal say ``digest_key_rotated`` instead.
    """

    if kind not in render_mod.KINDS:
        raise IntentError(
            f"{KIND_MISSING}: {kind!r} is not one of {', '.join(render_mod.KINDS)}",
            reason=KIND_MISSING,
        )

    target, blob = _read_source(Path(source_root), rel_path)
    try:
        source_sha256 = linkdigest.digest(blob, alg=alg)
    except linkdigest.LinkKeyRotated as rotated:
        raise IntentError(str(rotated), reason=DIGEST_KEY_ROTATED, exit_code=2) from rotated
    if expected_source_sha256 and source_sha256 != expected_source_sha256:
        raise IntentError(
            f"{STALE_SOURCE}: {rel_path} changed after this proposal was written. The file "
            "this intent was made against is not the file on disk, and a patch built "
            "against a different file is a patch to different code. Propose the item "
            "again; this build does not search for a nearby line",
            reason=STALE_SOURCE,
        )

    original = blob.decode("utf-8", errors="replace")
    lines = original.splitlines()
    if line is None or not (1 <= int(line) <= len(lines)):
        raise IntentError(
            f"{LINE_OUT_OF_RANGE}: line {line} is not a line of {rel_path} "
            f"({len(lines)} lines). A line that moved is a file that changed",
            reason=LINE_OUT_OF_RANGE,
        )
    line_no = int(line)
    target_line = lines[line_no - 1]

    spans = find_secret_spans(target_line)
    if not spans:
        raise IntentError(
            f"{SECRET_NOT_FOUND}: line {line_no} of {rel_path} holds no secret. The "
            "detector was run again on the span rather than trusting the proposal's word "
            "for it, and the line it named does not carry a value to replace",
            reason=SECRET_NOT_FOUND,
        )
    if len(spans) > 1:
        raise IntentError(
            f"{MULTIPLE_SECRETS}: line {line_no} of {rel_path} holds {len(spans)} secrets. "
            "One intent replaces one value; a line with several would have some of them "
            "left behind and the proposal would look applied",
            reason=MULTIPLE_SECRETS,
        )

    context = render_mod.context_of(target_line)
    try:
        rendered = render_mod.render(language, context, kind)
    except render_mod.ReplacementNotExpressible as refused:
        raise IntentError(str(refused), reason="replacement_not_expressible") from refused

    updated_lines = list(lines)
    for separator in ("=", ":"):
        if separator in target_line:
            head, tail = target_line.split(separator, 1)
            spacing = " " if tail.startswith(" ") else ""
            updated_lines[line_no - 1] = head + separator + spacing + rendered
            break
    else:  # no separator: the value is the whole line
        updated_lines[line_no - 1] = rendered

    updated = "\n".join(updated_lines) + ("\n" if original.endswith("\n") or not original else "")
    try:
        render_mod.parse_edited(language, updated)
    except render_mod.OutputDoesNotParse as broke:
        raise IntentError(
            f"{OUTPUT_DOES_NOT_PARSE}: {rel_path} would not parse after this edit "
            f"({broke}). A repair that breaks the file is a second kind of damage",
            reason=OUTPUT_DOES_NOT_PARSE,
        ) from broke
    except render_mod.ReplacementNotExpressible as refused:
        raise IntentError(str(refused), reason="replacement_not_expressible") from refused

    patch_text = build_patch(rel_path, original, updated)
    masked_line = redact_spans(target_line, spans)
    masked_lines = list(lines)
    masked_lines[line_no - 1] = masked_line
    masked_original = "\n".join(masked_lines) + (
        "\n" if original.endswith("\n") or not original else ""
    )
    masked_patch = build_patch(rel_path, masked_original, updated)

    try:
        digest = linkdigest.digest(patch_text.encode("utf-8"), alg=alg)
    except linkdigest.LinkKeyRotated as rotated:
        raise IntentError(str(rotated), reason=DIGEST_KEY_ROTATED, exit_code=2) from rotated
    if expected_digest and digest != expected_digest:
        raise IntentError(
            f"{PATCH_DIGEST_MISMATCH}: the patch this intent materialises to is not the "
            f"patch that was proposed ({digest[:12]} against {expected_digest[:12]}). A "
            "verification or an approval of one patch is not evidence about another",
            reason=PATCH_DIGEST_MISMATCH,
        )

    return Intent(
        patch_text=patch_text,
        masked_patch=masked_patch,
        digest=digest,
        path=rel_path,
        line=line_no,
        language=language,
        context=context,
        kind=kind,
        ref=ref,
        source_sha256=source_sha256,
    )
