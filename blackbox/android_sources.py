"""What a decompiled Android class actually shows: intent reads, stores, sinks.

This layer reads Java source - the output of a decompiler over the app's dex -
and reports two lists side by side, per class and per line:

- the intent reads: every call that takes a value out of an Intent, with the API
  it calls and the key it names when the key is a literal;
- the stores and sinks: every call that writes a value into SharedPreferences,
  EncryptedSharedPreferences or the Keystore, every log write, and every HTTP
  client or WebView call that sends or loads something.

The join between the two lists is a dataflow question, and this layer does not
answer it. A class that reads `getStringExtra("token")` and a class that calls
`Log.d` are two facts; that the value read in the first arrives at the second is
not established by either, and nothing here says it is.

Every row carries the source line it came from, so a reader checks the claim
against the code rather than trusting the row. A row whose receiver type the
source does not establish is marked `unclassified` instead of being given a type
this layer cannot see.
"""

from __future__ import annotations

import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

try:
    from tree_sitter import Language, Parser

    import tree_sitter_java as _tsjava

    _TS_AVAILABLE = True
except Exception:  # pragma: no cover - availability handled explicitly
    Language = Parser = None  # type: ignore
    _tsjava = None  # type: ignore
    _TS_AVAILABLE = False


class AndroidSourcesError(ValueError):
    """The tree could not be read. Raised, never swallowed."""


# Calls that take a value out of an Intent. The value is the API name; a call
# with no argument is marked so, because "it reads the intent" and "it reads one
# named extra" are different facts.
INTENT_READS: dict[str, str] = {
    "getStringExtra": "extra",
    "getIntExtra": "extra",
    "getBooleanExtra": "extra",
    "getLongExtra": "extra",
    "getFloatExtra": "extra",
    "getDoubleExtra": "extra",
    "getShortExtra": "extra",
    "getByteExtra": "extra",
    "getCharExtra": "extra",
    "getCharSequenceExtra": "extra",
    "getParcelableExtra": "extra",
    "getParcelableArrayListExtra": "extra",
    "getSerializableExtra": "extra",
    "getStringArrayListExtra": "extra",
    "getIntegerArrayListExtra": "extra",
    "getBundleExtra": "extra",
    "getParcelableArrayExtra": "extra",
    "hasExtra": "extra-presence",
    "getExtras": "whole-bundle",
    "getData": "data-uri",
    "getDataString": "data-uri",
    "getAction": "action",
    "getCategories": "categories",
    "getClipData": "clip",
    "getSelector": "selector",
}

# Calls that take a value out of a Uri. The intent read says "it read the data";
# these say what it took out of the data, which is the next fact a reader needs
# and a different one.
URI_READS: dict[str, str] = {
    "getHost": "uri-host",
    "getAuthority": "uri-authority",
    "getScheme": "uri-scheme",
    "getPath": "uri-path",
    "getEncodedPath": "uri-path",
    "getPathSegments": "uri-path",
    "getLastPathSegment": "uri-path",
    "getQuery": "uri-query",
    "getEncodedQuery": "uri-query",
    "getQueryParameter": "uri-query-parameter",
    "getQueryParameterNames": "uri-query",
    "getQueryParameters": "uri-query",
    "getFragment": "uri-fragment",
}

# Calls that persist a value. The kind is decided by the evidence in the same
# file, because the call alone does not say what it writes into.
STORE_APIS = ("putString", "putStringSet", "putInt", "putLong", "putFloat", "putBoolean")

# Evidence that a file's writes land in a preference store, strongest first.
_PREFERENCE_EVIDENCE = (
    ("androidx.security.crypto.EncryptedSharedPreferences", "encrypted-shared-preferences"),
    ("EncryptedSharedPreferences", "encrypted-shared-preferences"),
    ("android.content.SharedPreferences", "shared-preferences"),
    ("SharedPreferences", "shared-preferences"),
    ("getSharedPreferences", "shared-preferences"),
    ("getDefaultSharedPreferences", "shared-preferences"),
    ("DataStore", "datastore"),
)

_KEYSTORE_EVIDENCE = ("AndroidKeyStore", "KeyGenParameterSpec", "KeyStore.getInstance", "KeyProperties")

# Sinks: a call that sends a value somewhere, or leaves it where another party
# reads it. Each entry is (kind, api names, receiver the kind needs or None).
_SINKS: tuple[tuple[str, tuple[str, ...], str | None], ...] = (
    ("log", ("d", "i", "w", "e", "v", "wtf", "println"), "Log"),
    ("stdout", ("println", "print"), "System.out"),
    ("stdout", ("println", "print"), "System.err"),
    ("http-url-connection", ("openConnection",), None),
    ("http-url-connection", ("setRequestProperty",), None),
    ("http-url-connection", ("getOutputStream",), None),
    ("okhttp", ("newCall",), None),
    ("okhttp", ("url",), "Request.Builder"),
    ("retrofit", ("create",), "Retrofit"),
    ("webview", ("loadUrl",), None),
    ("webview", ("evaluateJavascript",), None),
)

_JAVA_SUFFIXES = (".java",)


@dataclass
class Row:
    file: str
    line: int
    klass: str
    method: str
    api: str
    kind: str
    key: str | None = None
    receiver: str = ""
    evidence: str = ""
    basis: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "file": self.file,
            "line": self.line,
            "class": self.klass,
            "method": self.method,
            "api": self.api,
            "kind": self.kind,
            "key": self.key,
            "receiver": self.receiver,
            "evidence": self.evidence,
            "basis": self.basis,
        }


@dataclass
class ClassReport:
    klass: str
    file: str
    intent_reads: list[Row] = field(default_factory=list)
    uri_reads: list[Row] = field(default_factory=list)
    stores: list[Row] = field(default_factory=list)
    sinks: list[Row] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "class": self.klass,
            "file": self.file,
            "intent_reads": [r.to_dict() for r in self.intent_reads],
            "uri_reads": [r.to_dict() for r in self.uri_reads],
            "stores": [r.to_dict() for r in self.stores],
            "sinks": [r.to_dict() for r in self.sinks],
        }


@dataclass
class SourceReport:
    tree: str
    files_read: int = 0
    files_not_read: list[dict[str, str]] = field(default_factory=list)
    classes: dict[str, ClassReport] = field(default_factory=dict)

    def summary(self) -> dict[str, Any]:
        reads = sum(len(c.intent_reads) for c in self.classes.values())
        uri_reads = sum(len(c.uri_reads) for c in self.classes.values())
        stores = sum(len(c.stores) for c in self.classes.values())
        sinks = sum(len(c.sinks) for c in self.classes.values())
        both = sum(1 for c in self.classes.values() if c.intent_reads and (c.stores or c.sinks))
        return {
            "classes": len(self.classes),
            "files_read": self.files_read,
            "files_not_read": len(self.files_not_read),
            "intent_reads": reads,
            "uri_reads": uri_reads,
            "stores": stores,
            "sinks": sinks,
            "classes_with_a_read_and_a_store_or_sink": both,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "tree": self.tree,
            "summary": self.summary(),
            "files_not_read": self.files_not_read,
            "classes": [c.to_dict() for c in self.classes.values()],
            "cannot_answer": (
                "Whether a value read from an Intent reaches a store or a sink. That is a "
                "dataflow question across statements and methods, and this layer reads "
                "calls, not values. The two lists are reported side by side and the join "
                "between them is not claimed."
            ),
        }


def _language():
    if not _TS_AVAILABLE:
        raise AndroidSourcesError(
            "tree-sitter and tree-sitter-java are required to read Java source; install "
            "them (they are declared dependencies) rather than reading the tree another way"
        )
    return Language(_tsjava.language())


def scan_tree(root: str | Path, *, limit: int | None = None) -> SourceReport:
    """Read every Java file under root into the two lists."""

    root = Path(root)
    if not root.exists():
        raise AndroidSourcesError(f"{root} does not exist")
    parser = Parser(_language())
    report = SourceReport(tree=str(root))
    count = 0
    for path in sorted(_iter_files(root)):
        if limit is not None and count >= limit:
            break
        count += 1
        relative = path.relative_to(root).as_posix() if root.is_dir() else path.name
        if path.suffix.lower() not in _JAVA_SUFFIXES:
            report.files_not_read.append(
                {
                    "file": relative,
                    "reason": (
                        f"{path.suffix} source is not read by this layer: it parses Java, and "
                        "a Kotlin class reported by a Java reader would be a class with no reads"
                    ),
                }
            )
            continue
        try:
            source = path.read_bytes()
        except OSError as exc:
            report.files_not_read.append({"file": relative, "reason": f"could not be read: {exc}"})
            continue
        try:
            tree = parser.parse(source)
        except Exception as exc:  # a parse that throws is a file that is not read
            report.files_not_read.append({"file": relative, "reason": f"did not parse: {exc}"})
            continue
        _read_file(report, relative, source, tree.root_node)
        report.files_read += 1
    return report


def scan_archive(path: str | Path) -> SourceReport:
    """Read a zip of decompiled sources without unpacking it to disk first."""

    path = Path(path)
    if not path.is_file():
        raise AndroidSourcesError(f"{path} does not exist")
    parser = Parser(_language())
    report = SourceReport(tree=str(path))
    with zipfile.ZipFile(path) as archive:
        for name in sorted(archive.namelist()):
            if not name.lower().endswith(_JAVA_SUFFIXES):
                if name.lower().endswith((".kt", ".kotlin")):
                    report.files_not_read.append({"file": name, "reason": "Kotlin source is not read by this layer"})
                continue
            try:
                source = archive.read(name)
            except (KeyError, OSError) as exc:
                report.files_not_read.append({"file": name, "reason": f"could not be read: {exc}"})
                continue
            tree = parser.parse(source)
            _read_file(report, name, source, tree.root_node)
            report.files_read += 1
    return report


def _iter_files(root: Path) -> Iterator[Path]:
    if root.is_file():
        yield root
        return
    for path in root.rglob("*"):
        if path.is_file() and path.suffix.lower() in (".java", ".kt"):
            yield path


def _read_file(report: SourceReport, relative: str, source: bytes, root_node: Any) -> None:
    text = source.decode("utf-8", errors="replace")
    package = _package_of(text)
    before = set(report.classes)
    lines = text.splitlines()
    evidence = _file_evidence(text)
    stack = [root_node]
    while stack:
        node = stack.pop()
        if node.type == "method_invocation":
            _read_call(report, relative, source, node, lines, evidence)
        stack.extend(reversed(node.children))
    # class declarations with no calls still matter: they are classes that show
    # nothing, and a reader must be able to tell that from a class not read.
    for node in _walk_type(root_node, "class_declaration"):
        name, _method = _enclosing(node, source)
        qualified = _qualify(name, package)
        report.classes.setdefault(qualified, ClassReport(klass=qualified, file=relative))
    # A class is named the way a reader looks it up: package.Class, and
    # package.Outer.Inner for a nested one. A row that says only `e` cannot be
    # found in a tree of five thousand classes, and `consent.e` is what a reader
    # is told to look for.
    if package:
        for key in [k for k in report.classes if k not in before]:
            entry = report.classes.pop(key)
            qualified = _qualify(key, package)
            entry.klass = qualified
            for attr in ("intent_reads", "uri_reads", "stores", "sinks"):
                for row in getattr(entry, attr):
                    row.klass = qualified
            report.classes[qualified] = entry


def _walk_type(root_node: Any, type_name: str) -> Iterator[Any]:
    stack = [root_node]
    while stack:
        node = stack.pop()
        if node.type == type_name:
            yield node
        stack.extend(reversed(node.children))


def _class_name(node: Any, source: bytes) -> str:
    for child in node.children:
        if child.type == "identifier":
            return _text(child, source)
    return "<anonymous>"


def _package_of(text: str) -> str:
    for line in text.splitlines()[:40]:
        stripped = line.strip()
        if stripped.startswith("package ") and stripped.endswith(";"):
            return stripped[len("package ") : -1].strip()
    return ""


def _qualify(name: str, package: str) -> str:
    if not package or not name or name.startswith("<"):
        return name
    if name.startswith(package + "."):
        return name
    return f"{package}.{name}"


def _text(node: Any, source: bytes) -> str:
    return source[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _file_evidence(text: str) -> dict[str, str]:
    """What this file's own text establishes about where its writes land."""

    evidence: dict[str, str] = {}
    for needle, kind in _PREFERENCE_EVIDENCE:
        if needle in text:
            evidence.setdefault("store", kind)
            evidence["store_basis"] = f"the file names {needle}"
            break
    for needle in _KEYSTORE_EVIDENCE:
        if needle in text:
            evidence.setdefault("keystore", needle)
            evidence["keystore_basis"] = f"the file names {needle}"
            break
    return evidence


def _read_call(
    report: SourceReport,
    relative: str,
    source: bytes,
    node: Any,
    lines: list[str],
    evidence: dict[str, str],
) -> None:
    name_node = node.child_by_field_name("name")
    if name_node is None:
        return
    api = _text(name_node, source)
    receiver_node = node.child_by_field_name("object")
    receiver = _text(receiver_node, source) if receiver_node is not None else ""
    line = node.start_point[0] + 1
    klass, method = _enclosing(node, source)
    row_evidence = lines[line - 1].strip() if 0 < line <= len(lines) else ""

    if api in INTENT_READS:
        key = _first_string_argument(node, source)
        row = Row(
            file=relative,
            line=line,
            klass=klass,
            method=method,
            api=api,
            kind=INTENT_READS[api],
            key=key,
            receiver=receiver,
            evidence=row_evidence,
            basis="the call name is an Intent read; the receiver's type is not established by this layer",
        )
        report.classes.setdefault(klass, ClassReport(klass=klass, file=relative)).intent_reads.append(row)
        return

    if api in URI_READS:
        row = Row(
            file=relative,
            line=line,
            klass=klass,
            method=method,
            api=api,
            kind=URI_READS[api],
            key=_first_string_argument(node, source),
            receiver=receiver,
            evidence=row_evidence,
            basis="the call name is a Uri read; the receiver's type is not established by this layer",
        )
        report.classes.setdefault(klass, ClassReport(klass=klass, file=relative)).uri_reads.append(row)
        return

    if api in STORE_APIS:
        kind = evidence.get("store") or ("keystore" if "keystore" in evidence else "write (unclassified)")
        basis = evidence.get("store_basis") or evidence.get("keystore_basis") or (
            "no preference or keystore type is named in this file, so what this write lands in is not established"
        )
        row = Row(
            file=relative,
            line=line,
            klass=klass,
            method=method,
            api=api,
            kind=kind,
            key=_first_string_argument(node, source),
            receiver=receiver,
            evidence=row_evidence,
            basis=basis,
        )
        report.classes.setdefault(klass, ClassReport(klass=klass, file=relative)).stores.append(row)
        return

    for kind, apis, required_receiver in _SINKS:
        if api not in apis:
            continue
        if required_receiver is not None and required_receiver not in receiver:
            continue
        row = Row(
            file=relative,
            line=line,
            klass=klass,
            method=method,
            api=api,
            kind=kind,
            key=_first_string_argument(node, source),
            receiver=receiver,
            evidence=row_evidence,
            basis="the call name and receiver match a sink this layer knows",
        )
        report.classes.setdefault(klass, ClassReport(klass=klass, file=relative)).sinks.append(row)
        return


def _enclosing(node: Any, source: bytes) -> tuple[str, str]:
    """The class and method a call sits in, with nested classes named in full.

    A row from a nested class is named `Outer.Inner`, because a row that says
    only `c` cannot be found in the tree by a reader looking for it.
    """

    chain: list[str] = []
    method = "<none>"
    parent = node.parent
    while parent is not None:
        if parent.type == "class_declaration":
            chain.append(_class_name(parent, source))
        elif parent.type in ("method_declaration", "constructor_declaration") and method == "<none>":
            name_node = parent.child_by_field_name("name")
            if name_node is not None:
                method = _text(name_node, source)
        parent = parent.parent
    klass = ".".join(reversed(chain)) if chain else "<none>"
    return klass, method


def _first_string_argument(node: Any, source: bytes) -> str | None:
    arguments = node.child_by_field_name("arguments")
    if arguments is None:
        return None
    for child in arguments.children:
        if child.type == "string_literal":
            raw = _text(child, source)
            return raw.strip('"')
    return None


def main(argv: list[str] | None = None) -> int:
    import argparse
    import json

    parser = argparse.ArgumentParser(
        description="Report what a decompiled Android tree shows: intent reads, stores and sinks, side by side."
    )
    parser.add_argument("path", help="A directory of .java files, a .zip of them, or one file")
    parser.add_argument("--json", action="store_true", help="print the whole report")
    parser.add_argument("--class", dest="klass", help="only classes whose name contains this")
    parser.add_argument("--limit", type=int, default=None, help="read at most this many files")
    args = parser.parse_args(argv)

    target = Path(args.path)
    report = scan_archive(target) if target.suffix.lower() == ".zip" else scan_tree(target, limit=args.limit)
    if args.klass:
        report.classes = {k: v for k, v in report.classes.items() if args.klass.lower() in k.lower()}
    if args.json:
        print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
        return 0
    summary = report.summary()
    print(f"{report.tree}: {summary['files_read']} files read, {summary['files_not_read']} not read")
    print(
        f"{summary['classes']} classes, {summary['intent_reads']} intent reads, {summary['uri_reads']} uri reads, "
        f"{summary['stores']} stores, {summary['sinks']} sinks"
    )
    for report_class in report.classes.values():
        if not (report_class.intent_reads or report_class.uri_reads or report_class.stores or report_class.sinks):
            continue
        print(f"\n  {report_class.klass}  ({report_class.file})")
        for row in report_class.intent_reads:
            key = f' key={row.key!r}' if row.key else ""
            print(f"    read   {row.api}{key}  line {row.line}")
        for row in report_class.uri_reads:
            key = f" key={row.key!r}" if row.key else ""
            print(f"    uri    {row.api}{key}  line {row.line}")
        for row in report_class.stores:
            key = f' key={row.key!r}' if row.key else ""
            print(f"    store  {row.api}{key}  {row.kind}  line {row.line}")
        for row in report_class.sinks:
            print(f"    sink   {row.api}  {row.kind}  line {row.line}")
    print("\nThe join between a read and a store or sink is a dataflow question this layer does not answer.")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
