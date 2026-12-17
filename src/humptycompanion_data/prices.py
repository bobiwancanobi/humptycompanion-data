"""Builds prices.sqlite from MTGJSON's AllPricesToday plus ECB exchange rates.

One row per Scryfall ID, one column per provider, list (retail/buylist) and finish.
"""

import csv
import gzip
import json
import sqlite3
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path

SCHEMA_VERSION = 2
PROVIDERS = (
    "tcgplayer",
    "cardmarket",
    "cardkingdom",
    "manapool",
    "cardsphere",
    "cardhoarder",
    "cardtrader",
    "cardtraderzero",
)
LISTS = ("retail", "buylist")
FINISHES = ("normal", "foil", "etched")
COLUMNS = tuple(f"{p}_{lst}_{f}" for p in PROVIDERS for lst in LISTS for f in FINISHES)
COLUMN_INDEX = {c: i for i, c in enumerate(COLUMNS)}

SCHEMA = f"""
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE provider (name TEXT PRIMARY KEY, currency TEXT NOT NULL);
-- Units of each currency per 1 EUR (ECB reference rates); EUR itself is 1.
CREATE TABLE fx_rate (currency TEXT PRIMARY KEY, per_eur REAL NOT NULL);
CREATE TABLE price (
  scryfall_id TEXT PRIMARY KEY,
  {", ".join(f"{c} REAL" for c in COLUMNS)}
) WITHOUT ROWID;
"""


def scryfall_ids(card_identifiers: Path) -> dict[str, str]:
    """MTGJSON uuid -> Scryfall ID, from cardIdentifiers.csv.gz."""
    with gzip.open(card_identifiers, "rt", encoding="utf-8", newline="") as f:
        return {
            row["uuid"]: row["scryfallId"]
            for row in csv.DictReader(f)
            if row.get("scryfallId")
        }


def parse_ecb(xml: bytes) -> tuple[str, dict[str, float]]:
    """(date, currency -> units per EUR) from the ECB daily reference rates."""
    date, rates = "", {"EUR": 1.0}
    for el in ET.fromstring(xml).iter():
        if el.get("time"):
            date = el.get("time")
        if el.get("currency"):
            rates[el.get("currency")] = float(el.get("rate"))
    return date, rates


def build_prices(
    out: Path,
    all_prices_today: Path,
    ids: dict[str, str],
    ecb_xml: bytes,
    meta: dict[str, str],
    extra: dict[str, dict[str, float]] | None = None,
) -> dict[str, int]:
    """Write a fresh prices database to out; ids maps MTGJSON uuid -> Scryfall ID.

    extra adds prices from other sources (CardTrader): Scryfall ID -> {column: EUR price}.
    """
    with gzip.open(all_prices_today, "rt", encoding="utf-8") as f:
        data = json.load(f)["data"]

    rows: dict[str, list[float | None]] = {}
    currencies: dict[str, str] = {}
    unmapped = 0
    for uuid, games in data.items():
        sid = ids.get(uuid)
        if sid is None:
            unmapped += 1
            continue
        # Faces of one card share a Scryfall ID: keep the first value per column.
        row = rows.setdefault(sid, [None] * len(COLUMNS))
        for providers in games.values():
            for provider, price_list in providers.items():
                if provider not in PROVIDERS:
                    continue
                if price_list.get("currency"):
                    currencies.setdefault(provider, price_list["currency"])
                for lst in LISTS:
                    for finish, points in (price_list.get(lst) or {}).items():
                        i = COLUMN_INDEX.get(f"{provider}_{lst}_{finish}")
                        if i is not None and points and row[i] is None:
                            row[i] = points[max(points)]  # latest date

    for sid, columns in (extra or {}).items():
        row = rows.setdefault(sid, [None] * len(COLUMNS))
        for column, value in columns.items():
            row[COLUMN_INDEX[column]] = value
            currencies.setdefault(column.split("_", 1)[0], "EUR")

    fx_date, rates = parse_ecb(ecb_xml)
    out.unlink(missing_ok=True)
    db = sqlite3.connect(out)
    db.executescript(SCHEMA)
    with db:
        db.executemany(
            f"INSERT INTO price VALUES (?{',?' * len(COLUMNS)})",
            (
                (sid, *row)
                for sid, row in rows.items()
                if any(v is not None for v in row)
            ),
        )
        db.executemany("INSERT INTO provider VALUES (?,?)", currencies.items())
        db.executemany("INSERT INTO fx_rate VALUES (?,?)", rates.items())
        meta = {
            **meta,
            "fx_date": fx_date,
            "schema_version": str(SCHEMA_VERSION),
            "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        db.executemany("INSERT INTO meta VALUES (?,?)", meta.items())
        count = db.execute("SELECT count(*) FROM price").fetchone()[0]
    db.execute("VACUUM")
    db.close()
    return {"price": count, "unmapped_uuid": unmapped, "fx_rate": len(rates)}
