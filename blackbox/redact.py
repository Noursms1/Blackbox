from __future__ import annotations

import base64
import binascii
import contextlib
import contextvars
import re
from dataclasses import dataclass
from typing import Any, Iterator

REDACTED = "[REDACTED]"

#: The markers this tool writes where it replaced a value. A marker is not a value: a line
#: the tool has already redacted is not a new finding, and a scan that kept reporting it
#: would mean a redaction could never verify as a fix.
TOOL_MARKERS = frozenset({REDACTED, "<REDACTED_SECRET>", "REDACTED_SECRET"})

#: The numbered form of the marker, `[REDACTED-1]`, is a marker too. Without this a second
#: pass over an already redacted report would read the number as a value and hide the
#: number inside a new one, so one secret would end up carrying two.
_NUMBERED_MARK_RE = re.compile(r"^\[REDACTED(?:-\d+)?\]$")

#: The shape placeholders `blackbox.identity` writes where a literal was, so a template can
#: be compared between two readings of the same code. `password = "<str>"` is a shape, not
#: a credential, and a report that numbered it would be numbering its own placeholder.
_SHAPE_PLACEHOLDER_RE = re.compile(r"^<(?:str|num)>$")


def is_tool_marker(value: str) -> bool:
    """Whether this text is a marker or a shape placeholder this tool wrote."""

    if not value:
        return False
    return (
        value in TOOL_MARKERS
        or bool(_NUMBERED_MARK_RE.fullmatch(value))
        or bool(_SHAPE_PLACEHOLDER_RE.fullmatch(value))
    )


#: The register that assigns the number a mark carries, when a run has an engagement. It is
#: a context variable rather than an argument because redaction happens in dozens of places
#: that do not know what an engagement is, and threading one through all of them would put
#: the report's audience into the detector. No register means no number: the plain marker,
#: never one derived from the value.
_ACTIVE_MARKS: contextvars.ContextVar[Any] = contextvars.ContextVar(
    "blackbox_active_redaction_marks", default=None
)


def active_marks() -> Any:
    """The register this run is writing under, or None."""

    return _ACTIVE_MARKS.get()


@contextlib.contextmanager
def marks_active(marks: Any) -> Iterator[Any]:
    """Run with this register assigning the marks, and put the previous one back after."""

    token = _ACTIVE_MARKS.set(marks)
    try:
        yield marks
    finally:
        _ACTIVE_MARKS.reset(token)


def mark_for(value: str) -> str:
    """The mark that stands where this value was.

    With a register, the value's own number: the same number wherever the same value
    appears, and never a number computed from the value. Without one, the plain marker.
    """

    marks = _ACTIVE_MARKS.get()
    if marks is None:
        return REDACTED
    return marks.label(value)

# Told to the system owner on every secret finding, in its own field so it
# never mixes with the evidence text.
SECRET_OWNER_ACTION = (
    "Rotate this credential if it is real. Hiding it from this report "
    "protects the report, not the system: the value keeps working until it "
    "is changed."
)

# A secret is a value, and only a value. The key may be a property
# (`g.password`), the operator may only be an assignment (`=` or `:`), and what
# follows must be a literal: quoted and non-empty, or a bare token inside a
# quoted string such as a connection string. A comparison (`===`, `==`, `!=`)
# and an assignment between variables (`a.password = b.username`) are not
# secrets, and the redactor may not touch them.
_SECRET_KEY = (
    r"(?:password|passwd|pwd|secret|api[_-]?key|apikey|access[_-]?key|"
    r"client[_-]?secret|auth[_-]?token|token)"
    # An environment variable names the thing and then qualifies it:
    # AWS_ACCESS_KEY_ID, STRIPE_SECRET_KEY, GITHUB_TOKEN_VALUE. Without this the
    # key stopped at the bare word, the "=" was never adjacent, and the single
    # most common way a credential is written in a .env file went unmatched.
    r"(?:_(?:id|key|secret|token|value|name))?"
)
_ASSIGNMENT_RE = re.compile(
    r"(?i)(?P<key>[\"']?[A-Za-z0-9_.$-]*" + _SECRET_KEY + r"\b[\"']?)"
    r"(?P<space>\s*)"
    r"(?P<op>===|!==|==|!=|<=|>=|=>|:=|=|:)"
    r"(?P<gap>\s*)"
    r"(?P<value>\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'|`(?:[^`\\]|\\.)*`"
    r"|[^\s\"';,)]+)"
)

CONFIG_LANGUAGES = {
    "INI Configuration",
    ".NET/XML Configuration",
    "XML",
    "JSON",
    "YAML",
    "Configuration",
    "Dotenv",
    "Properties",
    "TOML",
}

# A value that points at a secret store is not the secret itself.
SAFE_INDIRECTION_VALUE = re.compile(
    r"(?:"
    r"\$\{[A-Za-z_][A-Za-z0-9_]*\}"                       # ${VAR}
    r"|\$[A-Za-z_][A-Za-z0-9_]*"                           # $VAR
    r"|\{\{\s*secrets\.[A-Za-z0-9_.]+\s*\}\}"           # {{ secrets.NAME }}
    r"|os\.environ\[[\"\'][A-Za-z_][A-Za-z0-9_]*[\"\']\]"    # os.environ["VAR"]
    r"|os\.environ\.get\([\"\'][A-Za-z_][A-Za-z0-9_]*[\"\']\)" # os.environ.get("VAR")
    r"|env\([\"\'][A-Za-z_][A-Za-z0-9_]*[\"\']\)"          # env("VAR")
    r"|secret://[A-Za-z0-9._/-]+"                          # secret://path
    r")"
)


def is_safe_indirection(value: str) -> bool:
    """True only when the whole value points somewhere else for the secret."""

    inner = _unquote(value or "").strip()
    return bool(SAFE_INDIRECTION_VALUE.fullmatch(inner))


# Values that mean "this is not a secret", whatever sits around them.
_NOT_A_VALUE = re.compile(
    r"^(?:=|==|===|!=|<|>|\+|-|\*|/|\(|\)|\{|\}|\[|\]|,|;|\?|\|\||&&)$"
)


@dataclass(frozen=True)
class SecretSpan:
    """The exact span of a value that is a secret, and nothing around it."""

    start: int
    end: int
    inner: str
    key: str


_REFERENCE_SHAPE = re.compile(r"[.()\[\]]")
_PLAIN_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _looks_like_literal(value: str, config_style: bool = False) -> bool:
    """A literal reads like a value; a reference reads like a name."""

    if _REFERENCE_SHAPE.search(value):
        return False
    if not _PLAIN_IDENTIFIER.fullmatch(value):
        # Punctuation and digits mixed in: a token, not a variable name.
        return True
    if any(character.isdigit() for character in value):
        return True
    if value.lower() != value and value.upper() != value and len(value) >= 8:
        # A short camelCase name such as `apiKey` is a variable; a long mixed
        # case token such as `MySecretValue` is a value.
        return True
    if len(value) >= 12:
        return True
    if config_style:
        # `key=value` with no spaces is a configuration line, where the right
        # hand side is a value whatever it looks like.
        return True
    # A single lowercase word with no digits reads as a name, not a value.
    return False


def _inside_quoted_string(text: str, offset: int) -> bool:
    """Whether the offset sits inside a quoted string on its line."""

    start = text.rfind("\n", 0, offset) + 1
    prefix = text[start:offset]
    return prefix.count('"') % 2 == 1 or prefix.count("'") % 2 == 1


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"', "`"):
        return value[1:-1]
    return value


def find_secret_spans(
    text: str, language: str = "", protect: tuple[str, ...] | set[str] = ()
) -> list[SecretSpan]:
    """Every value in the text that is a secret, with its exact span.

    A credential finding needs a literal value that is not empty, not a
    comparison, and not an assignment between variables. Anything else is code
    that mentions a password, which is not a credential.
    """

    spans: list[SecretSpan] = []
    for match in _ASSIGNMENT_RE.finditer(text):
        if match.group("op") not in {"=", ":", ":="}:
            continue
        start = match.start("value")
        end = match.end("value")
        value = match.group("value")

        # `{{ secrets.NAME }}` holds a space, so the token match stops early.
        if value.startswith("{{"):
            close = text.find("}}", start)
            if close != -1:
                end = close + 2
                value = text[start:end]
                if end < len(text) and text[end] in ("'", '"'):
                    end += 1
                    value = text[start:end]

        quoted = bool(value) and value[0] in ("'", '"', "`") and value[-1] == value[0]
        inner = _unquote(value).strip()
        if not inner or _NOT_A_VALUE.match(inner):
            continue
        if is_safe_indirection(value):
            continue
        if is_tool_marker(inner):
            continue
        if inner in protect:
            # A name that holds a secret elsewhere in the file is a reference to
            # it, not a value: redacting it would destroy the evidence.
            continue
        if not quoted:
            config_style = not match.group("space") and not match.group("gap")
            if not _looks_like_literal(inner, config_style):
                # A bare token is a literal only when it reads like a value. In
                # `key=value` form it does; in `key = value` form a short plain
                # identifier is a reference to a variable, not a credential.
                continue
        spans.append(SecretSpan(start=start, end=end, inner=inner, key=match.group("key")))
    return spans


def redact_spans(text: str, spans: list[SecretSpan]) -> str:
    """Replace the value of each span, keeping quotes and everything else."""

    out = text
    for span in sorted(spans, key=lambda item: item.start, reverse=True):
        value = out[span.start:span.end]
        if is_tool_marker(_unquote(value).strip()):
            continue
        marker = mark_for(span.inner)
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"', "`"):
            replacement = value[0] + marker + value[-1]
        else:
            replacement = marker
        out = out[:span.start] + replacement + out[span.end:]
    return out

_BEARER_RE = re.compile(r"(?i)\bBearer\s+([A-Za-z0-9._\-+/=]{8,})")

_PRIVATE_KEY_RE = re.compile(
    r"(?s)-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?-----END [A-Z0-9 ]*PRIVATE KEY-----"
)

_AWS_KEY_RE = re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")

_BASE64_RE = re.compile(r"[A-Za-z0-9+/]{20,}={0,2}")

# Text that makes a decoded blob a credential rather than an image or a hash.
_CREDENTIAL_HINT_RE = re.compile(
    r"(?i)(password|passwd|pwd|secret|token|api[_-]?key)\s*[:=]|:\w+@"
)


def _redact_assignment(match: re.Match[str]) -> str:
    value = match.group(3)
    inner = value.strip("\"'")
    if not inner or is_tool_marker(inner):
        return match.group(0)
    return f"{match.group(1)}{match.group(2)}{mark_for(inner)}"


def _redact_base64(match: re.Match[str]) -> str:
    blob = match.group(0)
    padded = blob + "=" * (-len(blob) % 4)
    try:
        decoded = base64.b64decode(padded, validate=False)
    except (binascii.Error, ValueError):
        return blob
    try:
        text = decoded.decode("utf-8", errors="ignore")
    except Exception:
        return blob
    if _CREDENTIAL_HINT_RE.search(text):
        return mark_for(blob)
    return blob


def redact_text(
    value: str, language: str = "", protect: tuple[str, ...] | set[str] = ()
) -> str:
    """Remove credentials from text before it is written or shown.

    Covers assignments (.env, ini, connection strings), bearer tokens,
    private key blocks, cloud access key ids, and base64 blobs that decode to
    something holding a credential.
    """

    if not value:
        return value

    text = _PRIVATE_KEY_RE.sub(lambda match: mark_for(match.group(0)), value)
    text = _BEARER_RE.sub(
        lambda match: f"Bearer {mark_for(match.group(1))}", text
    )
    text = redact_spans(text, find_secret_spans(text, language, protect))
    text = _AWS_KEY_RE.sub(lambda match: mark_for(match.group(0)), text)
    text = _BASE64_RE.sub(_redact_base64, text)
    return text
