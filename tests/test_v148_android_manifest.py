"""The Android manifest reader: the component model, both readers, and its refusals.

The binary-XML fixture is built here from the format (chunk headers, string
pool, start/end element records) rather than checked in as bytes, so the test
says what the reader is expected to read. The reader itself was validated
against a real 108,732-byte manifest from a published build and cross-checked
component for component against an independent decoder; these tests hold the
model's own semantics.
"""

from __future__ import annotations

import struct
import zipfile

import pytest

from blackbox.android_manifest import (
    ManifestError,
    decode_axml,
    read_apk,
    read_manifest,
)

NS = "http://schemas.android.com/apk/res/android"


# ---------------------------------------------------------------------------
# A tiny AXML writer, from the format, for the binary path
# ---------------------------------------------------------------------------

ANDROID_URI = NS


class _Pool:
    def __init__(self) -> None:
        self.strings: list[str] = []
        self.index: dict[str, int] = {}

    def add(self, value: str) -> int:
        if value not in self.index:
            self.index[value] = len(self.strings)
            self.strings.append(value)
        return self.index[value]

    def encode(self) -> bytes:
        offsets = b""
        data = b""
        for text in self.strings:
            raw = text.encode("utf-8")
            offsets += struct.pack("<I", len(data))
            data += bytes([len(text), len(raw)]) + raw + b"\x00"
        while len(data) % 4:
            data += b"\x00"
        strings_start = 28 + 4 * len(self.strings)
        size = strings_start + len(data)
        header = struct.pack(
            "<HHIIIIII",
            0x0001,
            28,
            size,
            len(self.strings),
            0,  # styleCount
            0x100,  # UTF-8
            strings_start,
            0,  # stylesStart
        )
        return header + offsets + data


def _attr(pool: _Pool, name: str, value: object, ns: str = ANDROID_URI) -> bytes:
    ns_index = pool.add(ns) if ns else 0xFFFFFFFF
    name_index = pool.add(name)
    if isinstance(value, bool):
        return struct.pack(
            "<IIIHBBI",
            ns_index,
            name_index,
            0xFFFFFFFF,
            8,
            0,
            0x12,
            0xFFFFFFFF if value else 0,
        )
    index = pool.add(str(value))
    return struct.pack("<IIIHBBI", ns_index, name_index, index, 8, 0, 0x03, index)


def _element(pool: _Pool, tag: str, attrs: list[tuple[str, object, str]], children: list) -> bytes:
    name_index = pool.add(tag)
    attributes = b"".join(_attr(pool, name, value, ns) for name, value, ns in attrs)
    start = struct.pack(
        "<HHIIIIIHHHHHH",
        0x0102,
        16,
        16 + 20 + len(attributes),
        1,  # lineNumber
        0xFFFFFFFF,  # comment
        0xFFFFFFFF,  # ns
        name_index,
        20,  # attributeStart
        20,  # attributeSize
        len(attrs),
        0,
        0,
        0,
    ) + attributes
    body = start + b"".join(child(pool) for child in children)
    end = struct.pack("<HHIIIII", 0x0103, 16, 24, 1, 0xFFFFFFFF, 0xFFFFFFFF, name_index)
    return body + end


def build_axml() -> bytes:
    pool = _Pool()
    pool.add("android")  # prefix
    pool.add(ANDROID_URI)

    def node(tag, attrs, children=()):
        return lambda p: _element(p, tag, attrs, list(children))

    uses_sdk = node(
        "uses-sdk",
        [("minSdkVersion", "21", ANDROID_URI), ("targetSdkVersion", "30", ANDROID_URI)],
    )
    view_filter = node(
        "intent-filter",
        [],
        [
            node("action", [("name", "android.intent.action.VIEW", ANDROID_URI)]),
            node("data", [("scheme", "https", ANDROID_URI), ("host", "example.com", ANDROID_URI)]),
        ],
    )
    application = node(
        "application",
        [("allowBackup", False, ANDROID_URI)],
        [
            node("activity", [("name", ".Main", ANDROID_URI), ("exported", True, ANDROID_URI)]),
            node("activity", [("name", ".Hidden", ANDROID_URI), ("exported", False, ANDROID_URI)]),
            node("activity", [("name", ".Implicit", ANDROID_URI)], [view_filter]),
            node(
                "provider",
                [
                    ("name", ".Files", ANDROID_URI),
                    ("authorities", "com.example.app.files;com.example.app.shared", ANDROID_URI),
                ],
            ),
        ],
    )
    root = _element(pool, "manifest", [("package", "com.example.app", "")], [uses_sdk, application])

    prefix_index, uri_index = 0, 1
    start_ns = struct.pack("<HHIIIII", 0x0100, 16, 24, 1, 0xFFFFFFFF, prefix_index, uri_index)
    end_ns = struct.pack("<HHIIIII", 0x0101, 16, 24, 1, 0xFFFFFFFF, prefix_index, uri_index)
    body = pool.encode() + start_ns + root + end_ns
    return struct.pack("<HHI", 0x0003, 8, 8 + len(body)) + body


# ---------------------------------------------------------------------------
# The binary path
# ---------------------------------------------------------------------------


def test_the_binary_reader_reads_components_and_their_export_state():
    manifest = read_manifest(build_axml())

    assert manifest.package == "com.example.app"
    assert manifest.min_sdk == "21"
    assert manifest.target_sdk == "30"
    names = {component.name: component for component in manifest.components}
    assert set(names) == {
        "com.example.app.Main",
        "com.example.app.Hidden",
        "com.example.app.Implicit",
        "com.example.app.Files",
    }
    assert names["com.example.app.Main"].exported is True
    assert names["com.example.app.Main"].exported_source == "declared"
    assert names["com.example.app.Hidden"].exported is False
    assert manifest.application_flags["allow_backup"] is False


def test_a_component_with_a_filter_and_no_declared_export_is_reported_as_the_default():
    manifest = read_manifest(build_axml())
    implicit = next(c for c in manifest.components if c.name.endswith(".Implicit"))

    assert implicit.exported is True
    assert implicit.exported_source == "platform-default"
    assert "platform default" in implicit.exported_reason


def test_a_provider_with_no_declared_export_is_not_exported_above_api_16():
    manifest = read_manifest(build_axml())
    provider = next(c for c in manifest.components if c.kind == "provider")

    assert provider.exported is False
    assert provider.exported_source == "platform-default"
    assert provider.authorities == ["com.example.app.files", "com.example.app.shared"]


def test_the_binary_reader_reaches_components_through_an_apk(tmp_path):
    apk = tmp_path / "sample.apk"
    with zipfile.ZipFile(apk, "w") as archive:
        archive.writestr("AndroidManifest.xml", build_axml())
        archive.writestr("classes.dex", b"dex\n035\x00")

    manifest = read_apk(apk)

    assert manifest.package == "com.example.app"
    assert len(manifest.components) == 4
    assert "sample.apk:AndroidManifest.xml" == manifest.source


# ---------------------------------------------------------------------------
# The text path and the semantics the question depends on
# ---------------------------------------------------------------------------

TEXT = """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="com.example.text">
  <uses-sdk android:minSdkVersion="24" android:targetSdkVersion="34" />
  <application android:allowBackup="true" android:debuggable="false">
    <activity android:name=".Entry" android:exported="true">
      <intent-filter android:autoVerify="true" android:priority="10">
        <action android:name="android.intent.action.VIEW" />
        <category android:name="android.intent.category.BROWSABLE" />
        <data android:scheme="https" />
        <data android:host="a.example.com" />
        <data android:host="b.example.com" />
        <data android:pathPrefix="/join/" />
      </intent-filter>
    </activity>
    <activity-alias android:name=".Alias" android:targetActivity=".Entry" android:exported="false" />
    <service android:name="Svc" android:permission="com.example.BIND" android:exported="true" />
    <provider android:name=".Prov" android:authorities="com.example.text.prov"
              android:exported="false" android:grantUriPermissions="true"
              android:readPermission="com.example.READ" />
    <receiver android:name=".Receiver" />
  </application>
</manifest>
"""


def test_the_text_reader_builds_the_same_model():
    manifest = read_manifest(TEXT)
    by_name = {component.name: component for component in manifest.components}

    assert manifest.package == "com.example.text"
    assert manifest.target_sdk == "34"
    assert by_name["com.example.text.Entry"].exported is True
    assert by_name["com.example.text.Alias"].target_activity == "com.example.text.Entry"
    assert by_name["com.example.text.Svc"].permission == "com.example.BIND"
    assert by_name["com.example.text.Svc"].name == "com.example.text.Svc"
    assert by_name["com.example.text.Prov"].grant_uri_permissions is True
    assert by_name["com.example.text.Prov"].read_permission == "com.example.READ"
    assert by_name["com.example.text.Receiver"].exported is False
    assert by_name["com.example.text.Receiver"].exported_source == "platform-default"


def test_a_filter_reports_the_uris_that_reach_it_not_only_its_data_elements():
    manifest = read_manifest(TEXT)
    entry = next(c for c in manifest.components if c.name.endswith(".Entry"))
    intent_filter = entry.intent_filters[0]

    # The file carries four separate <data> elements; the platform matches the
    # union, so the reading is one pattern per scheme x host x path.
    assert len(intent_filter.data) == 4
    patterns = intent_filter.uri_patterns()
    assert len(patterns) == 2
    assert {p["host"] for p in patterns} == {"a.example.com", "b.example.com"}
    assert {p["scheme"] for p in patterns} == {"https"}
    assert {p["pathPrefix"] for p in patterns} == {"/join/"}
    assert intent_filter.auto_verify is True
    assert intent_filter.priority == 10
    assert intent_filter.actions == ["android.intent.action.VIEW"]
    assert intent_filter.categories == ["android.intent.category.BROWSABLE"]


def test_a_filter_with_a_scheme_and_no_host_accepts_any_host():
    manifest = read_manifest(
        """<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="p">
             <application><activity android:name=".A" android:exported="true">
               <intent-filter><data android:scheme="myapp" /></intent-filter>
             </activity></application></manifest>"""
    )
    patterns = manifest.components[0].intent_filters[0].uri_patterns()

    assert patterns == [{"scheme": "myapp", "host": ""}]


def test_a_filter_with_no_data_element_matches_no_uri():
    manifest = read_manifest(
        """<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="p">
             <application><activity android:name=".A" android:exported="true">
               <intent-filter><action android:name="android.intent.action.SEND" /></intent-filter>
             </activity></application></manifest>"""
    )

    assert manifest.components[0].intent_filters[0].uri_patterns() == []


def test_exported_true_is_read_from_a_string_value_too():
    manifest = read_manifest(
        """<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="p">
             <application><activity android:name=".A" android:exported="TRUE" /></application></manifest>"""
    )

    assert manifest.components[0].exported is True
    assert manifest.components[0].exported_source == "declared"


# ---------------------------------------------------------------------------
# Refusals: a manifest that does not read must not look like an empty surface
# ---------------------------------------------------------------------------


def test_a_binary_file_that_is_not_axml_raises():
    with pytest.raises(ManifestError):
        decode_axml(b"\x03\x00\x08\x00" + b"\x00" * 4 + b"garbage" * 4)


def test_a_wrong_leading_type_raises():
    with pytest.raises(ManifestError):
        decode_axml(b"\x02\x00\x08\x00" + b"\x00" * 8)


def test_text_that_does_not_parse_raises():
    with pytest.raises(ManifestError):
        read_manifest("<manifest><application></manifest>")


def test_a_root_that_is_not_manifest_raises():
    with pytest.raises(ManifestError):
        read_manifest("<application package='p' />")


def test_an_apk_without_a_manifest_raises(tmp_path):
    apk = tmp_path / "empty.apk"
    with zipfile.ZipFile(apk, "w") as archive:
        archive.writestr("classes.dex", b"dex\n035\x00")

    with pytest.raises(ManifestError):
        read_apk(apk)
