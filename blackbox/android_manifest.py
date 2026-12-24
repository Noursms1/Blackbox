"""Android manifest reader: the exported-component surface, read exactly.

The AndroidManifest.xml inside a built APK is binary XML (AXML), not text. This
module decodes the binary form and the plain-text form a decompiled tree
carries, and turns either into one model: per component its type, its export
state together with the reason that state holds, its permission, and its intent
filters with the actions, categories, schemes, hosts and paths that decide what
can reach it.

Nothing here infers reachability. A component is exported because the manifest
says so, or because the platform default says so given that component's filters
and the application's targetSdkVersion; the model records which of the two it
is and why. What the code inside the component then does with an incoming
Intent is a different question, and this module does not answer it.

Both readers are strict on purpose: a manifest that cannot be decoded raises
instead of returning an empty surface, because "no exported components" and
"the file did not parse" must never look the same to a caller.
"""

from __future__ import annotations

import struct
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

# ---------------------------------------------------------------------------
# AXML chunk types and value types (frameworks/base/libs/androidfw/ResourceTypes.h)
# ---------------------------------------------------------------------------

_RES_STRING_POOL = 0x0001
_RES_XML = 0x0002
_RES_XML_START_NAMESPACE = 0x0100
_RES_XML_END_NAMESPACE = 0x0101
_RES_XML_START_ELEMENT = 0x0102
_RES_XML_END_ELEMENT = 0x0103
_RES_XML_CDATA = 0x0104
_RES_XML_RESOURCE_MAP = 0x0180

_TYPE_REFERENCE = 0x01
_TYPE_STRING = 0x03
_TYPE_FLOAT = 0x04
_TYPE_INT_DEC = 0x10
_TYPE_INT_HEX = 0x11
_TYPE_INT_BOOLEAN = 0x12

# Attribute names are normally present in the string pool. When a build strips
# them, the only handle left is the framework resource id the resource map
# carries, so the ids the surface depends on are named here. An attribute that
# is neither named nor in this table is kept with an empty name rather than
# dropped, and the model says so.
_ANDROID_ATTR_NAMES = {
    0x01010001: "label",
    0x01010002: "icon",
    0x01010003: "name",
    0x01010006: "permission",
    0x01010007: "readPermission",
    0x01010008: "writePermission",
    0x0101000f: "process",
    0x01010010: "exported",
    0x01010018: "authorities",
    0x0101001b: "grantUriPermissions",
    0x0101001c: "priority",
    0x0101001d: "launchMode",
    0x01010021: "mimeType",
    0x01010026: "scheme",
    0x01010027: "host",
    0x01010028: "port",
    0x01010029: "path",
    0x0101002a: "pathPrefix",
    0x0101002b: "pathPattern",
    0x0101002c: "targetActivity",
    0x0101020c: "minSdkVersion",
    0x0101021b: "versionCode",
    0x0101021c: "versionName",
    0x01010270: "targetSdkVersion",
    0x010104ee: "autoVerify",
}

_ANDROID_NS = "http://schemas.android.com/apk/res/android"


class ManifestError(ValueError):
    """The manifest could not be decoded. Never swallowed: see the module docstring."""


@dataclass
class Element:
    """One element of a decoded manifest, with its attributes in document order."""

    tag: str
    attributes: list[tuple[str, str, Any, str]]  # (namespace, name, value, value kind)
    children: list["Element"] = field(default_factory=list)
    line: int = 0

    def get(self, name: str, namespace: str = _ANDROID_NS, default: Any = None) -> Any:
        for ns, attr_name, value, _kind in self.attributes:
            if attr_name == name and (namespace is None or ns in ("", namespace)):
                return value
        return default

    def has(self, name: str, namespace: str = _ANDROID_NS) -> bool:
        return any(attr_name == name and ns in ("", namespace) for ns, attr_name, _v, _k in self.attributes)

    def kids(self, tag: str) -> Iterator["Element"]:
        return (child for child in self.children if child.tag == tag)

    def attrs(self) -> dict[str, Any]:
        return {name: value for _ns, name, value, _kind in self.attributes if name}


# ---------------------------------------------------------------------------
# Binary XML (AXML) decoding
# ---------------------------------------------------------------------------


class _StringPool:
    def __init__(self, data: bytes, offset: int) -> None:
        header_size = struct.unpack_from("<H", data, offset + 2)[0]
        count, style_count, flags, strings_start, _styles_start = struct.unpack_from(
            "<IIIII", data, offset + 8
        )
        self.strings: list[str] = []
        utf8 = bool(flags & 0x100)
        offsets_at = offset + header_size
        for index in range(count):
            position = offset + strings_start + struct.unpack_from("<I", data, offsets_at + 4 * index)[0]
            if position >= len(data):
                raise ManifestError("string pool offset outside the file")
            if utf8:
                # Two lengths, each 1 or 2 bytes (the high bit means "read two").
                _n, position = _utf8_len(data, position)
                byte_len, position = _utf8_len(data, position)
                raw = data[position : position + byte_len]
                self.strings.append(raw.decode("utf-8", errors="replace"))
            else:
                length = struct.unpack_from("<H", data, position)[0]
                position += 2
                if length & 0x8000:
                    length = ((length & 0x7FFF) << 16) | struct.unpack_from("<H", data, position)[0]
                    position += 2
                self.strings.append(
                    data[position : position + length * 2].decode("utf-16-le", errors="replace")
                )
        if style_count:
            pass  # styles carry no information the manifest surface uses

    def __len__(self) -> int:
        return len(self.strings)

    def get(self, index: int) -> str:
        if index in (-1, 0xFFFFFFFF) or index >= len(self.strings):
            return ""
        return self.strings[index]


def _utf8_len(data: bytes, position: int) -> tuple[int, int]:
    first = data[position]
    if first & 0x80:
        return ((first & 0x7F) << 8) | data[position + 1], position + 2
    return first, position + 1


def decode_axml(data: bytes) -> Element:
    """Decode binary AndroidManifest.xml into an Element tree."""

    if len(data) < 8:
        raise ManifestError("file is shorter than an AXML header")
    file_type, header_size, file_size = struct.unpack_from("<HHI", data, 0)
    if file_type != 0x0003:
        raise ManifestError(f"not an AXML file: leading type 0x{file_type:04x}")
    if file_size > len(data):
        raise ManifestError(f"AXML header claims {file_size} bytes, file has {len(data)}")

    pool: _StringPool | None = None
    resource_ids: list[int] = []
    root: Element | None = None
    stack: list[Element] = []
    offset = header_size
    while offset + 8 <= file_size:
        chunk_type, chunk_header, chunk_size = struct.unpack_from("<HHI", data, offset)
        if chunk_size < 8:
            raise ManifestError(f"chunk at {offset} has size {chunk_size}")
        if chunk_type == _RES_STRING_POOL:
            pool = _StringPool(data, offset)
        elif chunk_type == _RES_XML_RESOURCE_MAP:
            count = (chunk_size - chunk_header) // 4
            resource_ids = list(struct.unpack_from(f"<{count}I", data, offset + chunk_header))
        elif chunk_type == _RES_XML_START_ELEMENT:
            if pool is None:
                raise ManifestError("element before the string pool")
            element = _read_start_element(data, offset, chunk_header, pool, resource_ids)
            if stack:
                stack[-1].children.append(element)
            elif root is None:
                root = element
            else:
                raise ManifestError("more than one root element")
            stack.append(element)
        elif chunk_type == _RES_XML_END_ELEMENT:
            if not stack:
                raise ManifestError("end element with no open element")
            stack.pop()
        elif chunk_type == _RES_XML_CDATA:
            pass
        offset += chunk_size

    if root is None:
        raise ManifestError("no root element")
    if stack:
        raise ManifestError(f"{len(stack)} element(s) left open")
    return root


def _read_start_element(
    data: bytes, offset: int, header_size: int, pool: _StringPool, resource_ids: list[int]
) -> Element:
    line = struct.unpack_from("<I", data, offset + 8)[0]
    _ns_index, name_index = struct.unpack_from("<II", data, offset + header_size)
    attr_start, attr_size, attr_count = struct.unpack_from("<HHH", data, offset + header_size + 8)
    tag = pool.get(name_index)
    attributes: list[tuple[str, str, Any, str]] = []
    base = offset + header_size + attr_start
    for index in range(attr_count):
        at = base + index * attr_size
        attr_ns, attr_name, raw_value = struct.unpack_from("<III", data, at)
        _vsize, _res0, data_type, value = struct.unpack_from("<HBBI", data, at + 12)
        name = pool.get(attr_name)
        if not name:
            # Stripped name: fall back to the framework id the resource map gives
            # this attribute index, and only to a name the table knows.
            if attr_name < len(resource_ids):
                name = _ANDROID_ATTR_NAMES.get(resource_ids[attr_name], "")
        attributes.append(
            (pool.get(attr_ns), name, _typed_value(pool, data_type, value, raw_value), _kind(data_type))
        )
    return Element(tag=tag, attributes=attributes, line=line)


def _kind(data_type: int) -> str:
    return {
        _TYPE_STRING: "string",
        _TYPE_INT_BOOLEAN: "boolean",
        _TYPE_INT_DEC: "int",
        _TYPE_INT_HEX: "int",
        _TYPE_REFERENCE: "reference",
    }.get(data_type, f"type-0x{data_type:02x}")


def _typed_value(pool: _StringPool, data_type: int, value: int, raw_value: int) -> Any:
    if data_type == _TYPE_STRING:
        return pool.get(value)
    if data_type == _TYPE_INT_BOOLEAN:
        return value != 0
    if data_type in (_TYPE_INT_DEC, _TYPE_INT_HEX):
        return value
    if data_type == _TYPE_REFERENCE:
        return f"@{value:#010x}"
    if data_type == _TYPE_FLOAT:
        return struct.unpack("<f", struct.pack("<I", value))[0]
    if raw_value != 0xFFFFFFFF:
        return pool.get(raw_value)
    return None


# ---------------------------------------------------------------------------
# Text XML decoding (the form a decompiled tree carries)
# ---------------------------------------------------------------------------


def parse_text_xml(text: str) -> Element:
    """Decode a plain-text AndroidManifest.xml into the same Element tree."""

    import xml.etree.ElementTree as ET

    try:
        tree = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ManifestError(f"text manifest does not parse: {exc}") from exc
    return _from_etree(tree)


def _from_etree(node: Any) -> Element:
    def local(name: str) -> tuple[str, str]:
        if name.startswith("{"):
            uri, _, tag = name[1:].partition("}")
            return uri, tag
        return "", name

    attributes: list[tuple[str, str, Any, str]] = []
    for raw_name, value in node.attrib.items():
        uri, name = local(raw_name)
        attributes.append((uri, name, value, "string"))
    _uri, tag = local(node.tag)
    return Element(
        tag=tag,
        attributes=attributes,
        children=[_from_etree(child) for child in list(node)],
    )


# ---------------------------------------------------------------------------
# The component model
# ---------------------------------------------------------------------------

_COMPONENT_TAGS = ("activity", "activity-alias", "service", "receiver", "provider")


@dataclass
class IntentFilter:
    """One <intent-filter>, both as written and as the platform reads it.

    `data` is the filter's <data> elements in document order, each with only the
    attributes it carries, which is what the file says. The platform does not
    match element by element: it collects the schemes, hosts, ports, paths and
    MIME types of every <data> element into one set each, and a URI matches the
    filter when it matches one entry from every set that is not empty. So the
    two views are kept apart on purpose: `data` is evidence, and
    `uri_patterns()` / `mime_types` are the reading, each derived from it.
    """

    actions: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)
    data: list[dict[str, str]] = field(default_factory=list)
    auto_verify: bool | None = None
    priority: int | None = None

    def _set(self, key: str) -> list[str]:
        values: list[str] = []
        for entry in self.data:
            value = entry.get(key)
            if value is not None and value not in values:
                values.append(value)
        return values

    @property
    def schemes(self) -> list[str]:
        return self._set("scheme")

    @property
    def hosts(self) -> list[str]:
        return self._set("host")

    @property
    def mime_types(self) -> list[str]:
        return self._set("mimeType")

    def _paths(self) -> list[dict[str, str]]:
        paths: list[dict[str, str]] = []
        for entry in self.data:
            path = {key: entry[key] for key in ("path", "pathPrefix", "pathPattern") if key in entry}
            if path and path not in paths:
                paths.append(path)
        return paths

    def uri_patterns(self) -> list[dict[str, str]]:
        """Every URI shape this filter accepts, derived from its <data> elements.

        Empty sets are wildcards, which is why a filter with a scheme and no
        host accepts any host under that scheme. A filter that declares no
        scheme and no host accepts no URI at all, and returns nothing here.
        """

        schemes = self.schemes
        hosts = self.hosts
        ports = self._set("port")
        paths = self._paths()
        if not schemes and not hosts:
            return []
        patterns: list[dict[str, str]] = []
        for scheme in schemes or [""]:
            for host in hosts or [""]:
                for port in ports or [""]:
                    for path in paths or [{}]:
                        pattern = {"scheme": scheme, "host": host}
                        if port:
                            pattern["port"] = port
                        pattern.update(path)
                        if pattern not in patterns:
                            patterns.append(pattern)
        return patterns

    def to_dict(self) -> dict[str, Any]:
        return {
            "actions": self.actions,
            "categories": self.categories,
            "data": self.data,
            "uri_patterns": self.uri_patterns(),
            "mime_types": self.mime_types,
            "auto_verify": self.auto_verify,
            "priority": self.priority,
        }


@dataclass
class Component:
    kind: str
    name: str
    target_activity: str | None = None
    exported: bool | None = None
    exported_source: str = "absent"
    exported_reason: str = ""
    permission: str | None = None
    read_permission: str | None = None
    write_permission: str | None = None
    grant_uri_permissions: bool | None = None
    authorities: list[str] = field(default_factory=list)
    intent_filters: list[IntentFilter] = field(default_factory=list)
    line: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "name": self.name,
            "target_activity": self.target_activity,
            "exported": self.exported,
            "exported_source": self.exported_source,
            "exported_reason": self.exported_reason,
            "permission": self.permission,
            "read_permission": self.read_permission,
            "write_permission": self.write_permission,
            "grant_uri_permissions": self.grant_uri_permissions,
            "authorities": self.authorities,
            "intent_filters": [f.to_dict() for f in self.intent_filters],
            "line": self.line,
        }


@dataclass
class Manifest:
    package: str
    version_code: Any = None
    version_name: Any = None
    min_sdk: Any = None
    target_sdk: Any = None
    components: list[Component] = field(default_factory=list)
    uses_permissions: list[dict[str, Any]] = field(default_factory=list)
    application_flags: dict[str, Any] = field(default_factory=dict)
    source: str = ""

    def exported(self) -> list[Component]:
        return [c for c in self.components if c.exported is True]

    def by_kind(self, kind: str) -> list[Component]:
        return [c for c in self.components if c.kind == kind]

    def to_dict(self) -> dict[str, Any]:
        return {
            "package": self.package,
            "version_code": self.version_code,
            "version_name": self.version_name,
            "min_sdk": self.min_sdk,
            "target_sdk": self.target_sdk,
            "source": self.source,
            "application_flags": self.application_flags,
            "uses_permissions": self.uses_permissions,
            "components": [c.to_dict() for c in self.components],
        }


def read_manifest(data: bytes | str, source: str = "") -> Manifest:
    """Read either form of AndroidManifest.xml and build the model."""

    if isinstance(data, str):
        root = parse_text_xml(data)
        source = source or "text"
    elif data[:4] == b"\x03\x00\x08\x00":
        root = decode_axml(data)
        source = source or "axml"
    else:
        try:
            root = parse_text_xml(data.decode("utf-8"))
        except UnicodeDecodeError as exc:
            raise ManifestError("manifest is neither AXML nor UTF-8 text") from exc
        source = source or "text"
    if root.tag != "manifest":
        raise ManifestError(f"root element is <{root.tag}>, not <manifest>")
    return _build(root, source)


def read_apk(path: str | Path) -> Manifest:
    """Read AndroidManifest.xml straight out of an APK."""

    path = Path(path)
    with zipfile.ZipFile(path) as archive:
        try:
            data = archive.read("AndroidManifest.xml")
        except KeyError as exc:
            raise ManifestError(f"{path.name} has no AndroidManifest.xml") from exc
    return read_manifest(data, source=f"{path.name}:AndroidManifest.xml")


def _build(root: Element, source: str) -> Manifest:
    package = str(root.get("package", namespace=None) or "")
    manifest = Manifest(package=package, source=source)
    manifest.version_code = root.get("versionCode", namespace=None)
    manifest.version_name = root.get("versionName", namespace=None)
    for element in root.children:
        if element.tag == "uses-sdk":
            manifest.min_sdk = element.get("minSdkVersion")
            manifest.target_sdk = element.get("targetSdkVersion")
        elif element.tag == "uses-permission":
            manifest.uses_permissions.append(
                {
                    "name": element.get("name"),
                    "max_sdk": element.get("maxSdkVersion"),
                    "uses_permission_flags": element.get("usesPermissionFlags"),
                }
            )
        elif element.tag == "permission":
            manifest.uses_permissions.append({"declares": element.get("name")})
        elif element.tag == "application":
            manifest.application_flags = {
                "label": element.get("label"),
                "debuggable": _bool_or_none(element.get("debuggable")),
                "allow_backup": _bool_or_none(element.get("allowBackup")),
                "uses_cleartext_traffic": _bool_or_none(element.get("usesCleartextTraffic")),
                "network_security_config": element.get("networkSecurityConfig"),
                "permission": element.get("permission"),
                "extract_native_libs": _bool_or_none(element.get("extractNativeLibs")),
                "test_only": _bool_or_none(element.get("testOnly")),
            }
            for component in element.children:
                if component.tag in _COMPONENT_TAGS:
                    manifest.components.append(_component(component, package, manifest.target_sdk))
    return manifest


def _component(element: Element, package: str, target_sdk: Any) -> Component:
    kind = element.tag
    raw_name = str(element.get("name") or "")
    name = _qualify(raw_name, package)
    target = element.get("targetActivity")
    filters = [_intent_filter(child) for child in element.kids("intent-filter")]
    component = Component(
        kind=kind,
        name=name,
        target_activity=_qualify(str(target), package) if target else None,
        permission=_none_if_empty(element.get("permission")),
        read_permission=_none_if_empty(element.get("readPermission")),
        write_permission=_none_if_empty(element.get("writePermission")),
        grant_uri_permissions=_bool_or_none(element.get("grantUriPermissions")),
        authorities=_authorities(element.get("authorities")),
        intent_filters=filters,
        line=element.line,
    )
    declared = element.get("exported")
    if isinstance(declared, bool):
        component.exported = declared
        component.exported_source = "declared"
        component.exported_reason = "android:exported is declared on the component"
    elif isinstance(declared, str):
        component.exported = declared.strip().lower() == "true"
        component.exported_source = "declared"
        component.exported_reason = f"android:exported is declared as {declared!r}"
    else:
        component.exported, component.exported_reason = _default_exported(kind, filters, target_sdk)
        component.exported_source = "platform-default"
    return component


def _default_exported(kind: str, filters: list[IntentFilter], target_sdk: Any) -> tuple[bool, str]:
    """The platform default for a component that declares no android:exported.

    The default is a fact about the platform version, not a guess: a component
    with an intent filter is reachable from other apps before API 31, and one
    without is not. A provider is exported by default only up to API 16. The
    reason is returned with the value so a reader can check it against the
    targetSdkVersion in the same manifest.
    """

    sdk = target_sdk if isinstance(target_sdk, int) else _int_or_none(target_sdk)
    if kind == "provider":
        if sdk is not None and sdk <= 16:
            return True, "provider with no android:exported, targetSdkVersion <= 16: exported by default"
        return False, "provider with no android:exported, targetSdkVersion > 16: not exported by default"
    if filters:
        if sdk is not None and sdk >= 31:
            return (
                True,
                "component declares intent filters and no android:exported; the build would be "
                "rejected at targetSdkVersion >= 31, so this manifest is pre-31 where filters imply "
                "exported",
            )
        return True, "component declares intent filters and no android:exported: exported by platform default"
    return False, "component declares no intent filter and no android:exported: not exported by platform default"


def _intent_filter(element: Element) -> IntentFilter:
    data: list[dict[str, str]] = []
    for child in element.kids("data"):
        entry = {}
        for key in ("scheme", "host", "port", "path", "pathPrefix", "pathPattern", "mimeType"):
            value = child.get(key)
            if value not in (None, ""):
                entry[key] = str(value)
        if entry:
            data.append(entry)
    priority = element.get("priority")
    auto_verify = element.get("autoVerify")
    return IntentFilter(
        actions=[str(action.get("name")) for action in element.kids("action") if action.get("name")],
        categories=[str(c.get("name")) for c in element.kids("category") if c.get("name")],
        data=data,
        auto_verify=_bool_or_none(auto_verify),
        priority=priority if isinstance(priority, int) else _int_or_none(priority),
    )


def _qualify(name: str, package: str) -> str:
    if not name:
        return ""
    if name.startswith("."):
        return f"{package}{name}"
    if "." not in name and package:
        return f"{package}.{name}"
    return name


def _authorities(value: Any) -> list[str]:
    if not value:
        return []
    return [part for part in str(value).split(";") if part]


def _bool_or_none(value: Any) -> bool | None:
    """A boolean attribute, whichever reader produced it.

    The binary reader hands back a real bool; the text reader hands back the
    string the file carries. A caller asking "is this exported" must not have to
    know which reader ran, so both are settled here.
    """

    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in ("true", "false"):
            return lowered == "true"
    if isinstance(value, int):
        return value != 0
    return None


def _none_if_empty(value: Any) -> Any:
    return value if value not in (None, "") else None


def _int_or_none(value: Any) -> int | None:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def main(argv: list[str] | None = None) -> int:
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Read an Android manifest into the component model.")
    parser.add_argument("path", help="AndroidManifest.xml (binary or text) or an .apk")
    parser.add_argument("--json", action="store_true", help="print the whole model")
    args = parser.parse_args(argv)

    path = Path(args.path)
    if path.suffix.lower() == ".apk":
        manifest = read_apk(path)
    else:
        manifest = read_manifest(path.read_bytes(), source=str(path))
    if args.json:
        print(json.dumps(manifest.to_dict(), indent=2, ensure_ascii=False))
        return 0
    print(f"{manifest.package}  targetSdk={manifest.target_sdk}  minSdk={manifest.min_sdk}  ({manifest.source})")
    print(f"{len(manifest.components)} components, {len(manifest.exported())} exported")
    for component in manifest.components:
        state = "exported" if component.exported else "not exported"
        perm = f" permission={component.permission}" if component.permission else ""
        print(f"  {component.kind:14s} {component.name:60s} {state:13s} [{component.exported_source}]{perm}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
