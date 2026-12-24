"""The decompiled-source reader: the two lists, their evidence, and what it refuses to claim.

The fixtures are Java source, because that is what the reader reads. Each test
names one fact the layer is allowed to establish and one it is not.
"""

from __future__ import annotations

import json
import zipfile

import pytest

from blackbox.android_sources import (
    AndroidSourcesError,
    scan_archive,
    scan_tree,
)

READER = '''
package com.example;

import android.content.Intent;
import android.os.Bundle;

public final class Entry extends Activity {
    public void onStart(Intent intent) {
        String token = intent.getStringExtra("token");
        String other = intent.getStringExtra(KEY_CONSTANT);
        Bundle all = intent.getExtras();
        Object parcel = intent.getParcelableExtra("payload");
        android.net.Uri data = intent.getData();
        Log.d("tag", token);
    }
}
'''

PREFS = '''
package com.example;

import android.content.SharedPreferences;

public final class Store {
    private SharedPreferences prefs;
    public void save(String value) {
        prefs.edit().putString("token", value).apply();
    }
}
'''

ENCRYPTED = '''
package com.example;

import androidx.security.crypto.EncryptedSharedPreferences;

public final class Secure {
    Object prefs;
    public void save(String value) {
        ((SharedPreferences) prefs).edit().putString("session", value).commit();
    }
}
'''

UNCLASSIFIED = '''
package com.example;

public final class Cache {
    Object bag;
    public void save(String value) {
        bag.putString("token", value);
    }
}
'''

HTTP = '''
package com.example;

public final class Send {
    public void post(String body) {
        Request request = new Request.Builder().url("https://example.com/collect").build();
        client.newCall(request).execute();
        HttpURLConnection c = (HttpURLConnection) url.openConnection();
        c.getOutputStream().write(body.getBytes());
    }
}
'''


@pytest.fixture(scope="module")
def tree(tmp_path_factory):
    root = tmp_path_factory.mktemp("src")
    (root / "Entry.java").write_text(READER, encoding="utf-8")
    (root / "Store.java").write_text(PREFS, encoding="utf-8")
    (root / "Secure.java").write_text(ENCRYPTED, encoding="utf-8")
    (root / "Cache.java").write_text(UNCLASSIFIED, encoding="utf-8")
    (root / "Send.java").write_text(HTTP, encoding="utf-8")
    (root / "Kotlin.kt").write_text("class KotlinThing { fun f() = 1 }", encoding="utf-8")
    return root


def _rows(report, kind):
    for report_class in report.classes.values():
        for row in getattr(report_class, kind):
            yield row


def test_every_intent_read_is_reported_with_its_api_and_its_literal_key(tree):
    report = scan_tree(tree)
    reads = list(_rows(report, "intent_reads"))
    apis = {(row.api, row.key) for row in reads}

    assert ("getStringExtra", "token") in apis
    assert ("getExtras", None) in apis
    assert ("getParcelableExtra", "payload") in apis
    assert ("getData", None) in apis
    # A key that is a constant is reported with no key, not with a guessed one.
    assert ("getStringExtra", None) in apis


def test_a_read_carries_the_line_and_the_source_line_it_came_from(tree):
    report = scan_tree(tree)
    read = next(r for r in _rows(report, "intent_reads") if r.api == "getStringExtra" and r.key == "token")

    assert read.line == 9
    assert 'getStringExtra("token")' in read.evidence
    assert read.klass == "com.example.Entry"
    assert read.method == "onStart"


def test_a_preference_write_is_named_as_one_and_says_what_established_it(tree):
    report = scan_tree(tree)
    store = next(r for r in _rows(report, "stores") if r.klass == "com.example.Store")

    assert store.kind == "shared-preferences"
    assert store.key == "token"
    assert "SharedPreferences" in store.basis


def test_an_encrypted_preference_write_is_named_as_encrypted(tree):
    report = scan_tree(tree)
    store = next(r for r in _rows(report, "stores") if r.klass == "com.example.Secure")

    assert store.kind == "encrypted-shared-preferences"


def test_a_write_with_no_evidence_of_where_it_lands_is_marked_unclassified(tree):
    report = scan_tree(tree)
    store = next(r for r in _rows(report, "stores") if r.klass == "com.example.Cache")

    assert store.kind == "write (unclassified)"
    assert "not established" in store.basis


def test_a_log_write_is_a_sink_and_so_is_an_http_call(tree):
    report = scan_tree(tree)
    sinks = {(r.klass, r.kind, r.api) for r in _rows(report, "sinks")}

    assert ("com.example.Entry", "log", "d") in sinks
    assert ("com.example.Send", "okhttp", "url") in sinks
    assert ("com.example.Send", "http-url-connection", "openConnection") in sinks


def test_kotlin_source_is_reported_as_not_read_rather_than_as_a_class_with_nothing(tree):
    report = scan_tree(tree)

    assert [row["file"] for row in report.files_not_read] == ["Kotlin.kt"]
    assert "not read" in report.files_not_read[0]["reason"]


def test_the_two_lists_stay_two_lists_and_the_join_is_named_as_unanswered(tree):
    report = scan_tree(tree)
    document = report.to_dict()

    assert "cannot_answer" in document
    assert "dataflow" in document["cannot_answer"]
    entry = next(c for c in document["classes"] if c["class"] == "com.example.Entry")
    assert entry["intent_reads"] and entry["sinks"]
    assert "reaches" not in json.dumps(entry).lower()


def test_a_zip_of_sources_is_read_without_unpacking_it(tmp_path, tree):
    archive_path = tmp_path / "src.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        for path in sorted(tree.iterdir()):
            archive.write(path, path.name)

    report = scan_archive(archive_path)

    assert report.files_read >= 5
    assert any(c.klass == "com.example.Entry" for c in report.classes.values())


def test_a_missing_tree_raises_instead_of_reporting_no_classes(tmp_path):
    with pytest.raises(AndroidSourcesError):
        scan_tree(tmp_path / "not-here")


def test_a_nested_class_is_named_in_full(tree):
    nested = tree / "Nested.java"
    nested.write_text(
        '''
package com.example;

public final class Outer {
    public static final class Inner {
        public void f(android.content.Intent intent) {
            intent.getStringExtra("nested");
        }
    }
}
''',
        encoding="utf-8",
    )
    report = scan_tree(nested.parent)
    row = next(r for r in _rows(report, "intent_reads") if r.key == "nested")

    assert row.klass == "com.example.Outer.Inner"


URI = '''
package com.example;

import android.net.Uri;

public final class Route {
    public void h(Uri uri, Activity activity) {
        String host = uri.getHost();
        if ("product.example.com".equals(host)) {
            String state = uri.getQueryParameter("state");
        }
    }
}
'''


def test_a_uri_read_is_its_own_list_with_its_key_and_its_line(tree):
    (tree / "Route.java").write_text(URI, encoding="utf-8")
    report = scan_tree(tree)
    rows = [r for c in report.classes.values() for r in c.uri_reads]

    host = next(r for r in rows if r.api == "getHost")
    assert host.kind == "uri-host"
    assert host.klass == "com.example.Route"
    assert host.method == "h"
    assert 'getHost()' in host.evidence
    state = next(r for r in rows if r.api == "getQueryParameter")
    assert state.key == "state"
    assert state.line == host.line + 2
