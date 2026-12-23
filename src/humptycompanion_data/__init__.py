"""Builds the HumptyCompanion card data: catalog.sqlite.gz, prices.sqlite.gz, manifest.json."""

import argparse
import gzip
import hashlib
import json
import os
import shutil
import sqlite3
from pathlib import Path

from . import cardmarket, cardtrader, catalog, prices, sources

# The sets with Secret Lair drops: their files say which extra cards a drop may hold.
SECRET_LAIR_FILES = ["SLD.json.gz", "SLC.json.gz", "SLU.json.gz"]


def gzip_file(src: Path, dest: Path) -> Path:
    """Gzip src to dest; mtime=0 keeps the output identical for identical input."""
    with (
        src.open("rb") as fin,
        dest.open("wb") as raw,
        gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as fout,
    ):
        shutil.copyfileobj(fin, fout, 1 << 20)
    return dest


def content_hash(db_path: Path) -> str:
    """sha256 of every table's definition and rows, except meta and SQLite's own tables.

    Two builds with the same card data hash the same even though meta (build time,
    source dates) differs. Rows are ordered by every column, so WITHOUT ROWID tables
    and insertion order don't matter.
    """
    h = hashlib.sha256()
    db = sqlite3.connect(db_path)
    try:
        tables = db.execute(
            "SELECT name, sql FROM sqlite_master WHERE type = 'table'"
            " AND name != 'meta' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
        for name, sql in tables:
            h.update(sql.encode() + b"\n")
            ncols = len(db.execute(f'PRAGMA table_info("{name}")').fetchall())
            order = ", ".join(str(i) for i in range(1, ncols + 1))
            for row in db.execute(f'SELECT * FROM "{name}" ORDER BY {order}'):
                h.update(repr(row).encode() + b"\n")
    finally:
        db.close()
    return h.hexdigest()


def describe(path: Path, content: str, version: str, schema: int) -> dict:
    return {
        "file": path.name,
        "content": content,
        "version": version,
        "schema": schema,
        "size": path.stat().st_size,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def read_manifest(path: Path | None) -> dict | None:
    """The previous manifest, or None when there is none (first run) or it can't be read."""
    if path is None:
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None


def write_manifest(
    out: Path, built: dict[str, tuple[Path, str, int]], previous: dict | None
) -> dict:
    """Write out/manifest.json for built (kind -> (raw db, version, schema)).

    A kind whose content and schema equal the previous manifest's keeps the previous
    entry, and no new file is written for it, so the publisher uploads nothing.
    """
    manifest = {}
    for kind, (db_path, version, schema) in built.items():
        content = content_hash(db_path)
        old = (previous or {}).get(kind) or {}
        if old.get("content") == content and old.get("schema") == schema:
            manifest[kind] = old
            print(f"{kind}: unchanged")
            continue
        gz = gzip_file(db_path, out / f"{kind}-{content[:12]}.sqlite.gz")
        manifest[kind] = describe(gz, content, version, schema)
    (out / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path(".cache"))
    parser.add_argument("--out", type=Path, default=Path("out"))
    parser.add_argument(
        "--no-foreign",
        action="store_true",
        help="skip the 389 MB all-languages file (no foreign names)",
    )
    parser.add_argument(
        "--previous-manifest",
        type=Path,
        help="the published manifest.json: files whose content is unchanged are reused",
    )
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    date, files = sources.mtgjson(
        args.cache,
        [
            "AllPricesToday.json.gz",
            "csv/cardIdentifiers.csv.gz",
            "csv/setDecks.csv.gz",
            *SECRET_LAIR_FILES,
        ],
    )
    ids = prices.scryfall_ids(files["csv/cardIdentifiers.csv.gz"])

    kinds = ["default_cards", "rulings"] + ([] if args.no_foreign else ["all_cards"])
    bulk = sources.scryfall_bulk(args.cache, kinds)
    cards_version = bulk["default_cards"][0]
    catalog_db = args.out / "catalog.sqlite"
    stats = catalog.build_catalog(
        catalog_db,
        bulk["default_cards"][1],
        None if args.no_foreign else bulk["all_cards"][1],
        bulk["rulings"][1],
        sources.fetch_json(sources.SCRYFALL_SETS)["data"],
        {"scryfall_updated_at": cards_version, "mtgjson_date": date},
        set_decks=files["csv/setDecks.csv.gz"],
        uuid_to_scryfall=ids,
        secret_lair=[files[f] for f in SECRET_LAIR_FILES],
    )
    print("catalog:", stats)

    ecb = sources.fetch_bytes(sources.ECB_DAILY)
    extra: dict[str, dict[str, float]] = {}
    token = os.environ.get("CARDTRADER_TOKEN")
    if token:
        _, rates = prices.parse_ecb(ecb)
        extra = cardtrader.fetch_prices(
            token,
            lambda v, cur: v / rates[cur] if cur in rates else None,
            catalog.fwb_printings(catalog_db),
        )
    else:
        print("cardtrader: no CARDTRADER_TOKEN, skipped")
    # FWB has no Cardmarket price in MTGJSON: take it from Cardmarket's own price guide.
    fwb_cm = cardmarket.fetch_fwb_prices(
        args.cache,
        files["csv/cardIdentifiers.csv.gz"],
        catalog.fwb_names(catalog_db),
        catalog.norm,
    )
    for sid, columns in fwb_cm.items():
        extra.setdefault(sid, {}).update(columns)
    prices_db = args.out / "prices.sqlite"
    stats = prices.build_prices(
        prices_db,
        files["AllPricesToday.json.gz"],
        ids,
        ecb,
        {"mtgjson_date": date},
        extra,
    )
    print("prices:", stats)

    manifest = write_manifest(
        args.out,
        {
            "catalog": (catalog_db, cards_version, catalog.SCHEMA_VERSION),
            "prices": (prices_db, date, prices.SCHEMA_VERSION),
        },
        read_manifest(args.previous_manifest),
    )
    print(json.dumps(manifest, indent=2))
