import json
import sqlite3

from humptycompanion_data import content_hash, read_manifest, write_manifest
from humptycompanion_data.publish import plan


def make_db(path, built_at="2026-12-16T00:00:00", bolt="Lightning Bolt", extra=""):
    db = sqlite3.connect(path)
    db.executescript(
        "CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);"
        "CREATE TABLE card (id INTEGER PRIMARY KEY, name TEXT NOT NULL" + extra + ");"
        "CREATE TABLE alias (card INTEGER, name TEXT, PRIMARY KEY (card, name))"
        " WITHOUT ROWID;"
    )
    db.execute("INSERT INTO meta VALUES ('built_at', ?)", (built_at,))
    db.executemany(
        "INSERT INTO card (id, name) VALUES (?, ?)", [(1, bolt), (2, "Shock")]
    )
    db.executemany(
        "INSERT INTO alias VALUES (?, ?)", [(1, "Fulmine"), (1, "Blitzschlag")]
    )
    db.commit()
    db.execute("ANALYZE")
    db.close()
    return path


def test_hash_ignores_meta(tmp_path):
    a = make_db(tmp_path / "a.sqlite", built_at="2026-12-16T00:00:00")
    b = make_db(tmp_path / "b.sqlite", built_at="2026-12-17T06:30:00")
    assert content_hash(a) == content_hash(b)


def test_hash_sees_rows_and_definitions(tmp_path):
    base = content_hash(make_db(tmp_path / "a.sqlite"))
    assert content_hash(make_db(tmp_path / "b.sqlite", bolt="Chain Lightning")) != base
    assert content_hash(make_db(tmp_path / "c.sqlite", extra=", cost TEXT")) != base


def built(tmp_path, name, **kw):
    return {"catalog": (make_db(tmp_path / name, **kw), "2026-12-16", 1)}


def test_manifest_names_files_by_content(tmp_path):
    manifest = write_manifest(tmp_path, built(tmp_path, "c.sqlite"), None)
    entry = manifest["catalog"]
    assert entry["file"] == f"catalog-{entry['content'][:12]}.sqlite.gz"
    assert (tmp_path / entry["file"]).stat().st_size == entry["size"]
    assert set(entry) == {"file", "content", "version", "schema", "size", "sha256"}
    on_disk = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert on_disk == manifest


def test_unchanged_content_reuses_previous_entry(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    previous = write_manifest(first, built(first, "c.sqlite"), None)
    again = write_manifest(
        second, built(second, "c.sqlite", built_at="2026-12-18"), previous
    )
    assert again == previous
    assert not list(second.glob("*.gz"))


def test_changed_content_or_schema_writes_new_file(tmp_path):
    previous = write_manifest(tmp_path, built(tmp_path, "a.sqlite"), None)
    changed = write_manifest(
        tmp_path, built(tmp_path, "b.sqlite", bolt="Chain Lightning"), previous
    )
    assert changed["catalog"]["file"] != previous["catalog"]["file"]
    db, version, _ = built(tmp_path, "c.sqlite")["catalog"]
    bumped = write_manifest(tmp_path, {"catalog": (db, version, 2)}, previous)
    assert bumped["catalog"]["schema"] == 2


def test_read_manifest_tolerates_missing_or_bad_files(tmp_path):
    assert read_manifest(None) is None
    assert read_manifest(tmp_path / "nope.json") is None
    (tmp_path / "bad.json").write_text("{", encoding="utf-8")
    assert read_manifest(tmp_path / "bad.json") is None


def test_publish_plan():
    manifest = {"catalog": {"file": "catalog-new.gz"}, "prices": {"file": "p-same.gz"}}
    assets = {"manifest.json", "catalog-old.gz", "p-same.gz"}
    assert plan(manifest, assets) == (["catalog-new.gz"], ["catalog-old.gz"])
