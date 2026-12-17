"""Builds the HumptyCompanion card data: catalog.sqlite.gz, prices.sqlite.gz, manifest.json."""

import argparse
import gzip
import hashlib
import json
import shutil
from pathlib import Path

from . import catalog, prices, sources


def gzip_file(src: Path) -> Path:
    """Gzip src next to itself; mtime=0 keeps the output identical for identical input."""
    dest = src.with_name(src.name + ".gz")
    with (
        src.open("rb") as fin,
        dest.open("wb") as raw,
        gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as fout,
    ):
        shutil.copyfileobj(fin, fout, 1 << 20)
    return dest


def describe(path: Path, version: str, schema: int) -> dict:
    return {
        "file": path.name,
        "version": version,
        "schema": schema,
        "size": path.stat().st_size,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path(".cache"))
    parser.add_argument("--out", type=Path, default=Path("out"))
    parser.add_argument(
        "--no-foreign",
        action="store_true",
        help="skip the 389 MB all-languages file (no foreign names)",
    )
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    date, files = sources.mtgjson(
        args.cache,
        [
            "AllPricesToday.json.gz",
            "csv/cardIdentifiers.csv.gz",
            "csv/setDecks.csv.gz",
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
    )
    print("catalog:", stats)

    prices_db = args.out / "prices.sqlite"
    stats = prices.build_prices(
        prices_db,
        files["AllPricesToday.json.gz"],
        ids,
        sources.fetch_bytes(sources.ECB_DAILY),
        {"mtgjson_date": date},
    )
    print("prices:", stats)

    manifest = {
        "catalog": describe(
            gzip_file(catalog_db), cards_version, catalog.SCHEMA_VERSION
        ),
        "prices": describe(gzip_file(prices_db), date, prices.SCHEMA_VERSION),
    }
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))
