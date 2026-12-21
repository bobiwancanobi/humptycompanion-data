"""Cardmarket prices for Foreign White Border, from Cardmarket's public daily price guide.

MTGJSON has no FWB cards and Scryfall's foreign Revised printings carry no Cardmarket ID, so the
catalog's set `fwb` gets no Cardmarket price from MTGJSON. Cardmarket sells it as its own
expansion, "Foreign White Bordered", one product per card for every language. Its expansion ID
isn't published with a name, so it's found as the one expansion that no MTGJSON card points to and
that holds nearly every FWB card name. The price is the guide's `trend`, the same value MTGJSON
gives as Cardmarket's retail price.
"""

import csv
import gzip
import json
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

from . import sources

BASE = "https://downloads.s3.cardmarket.com/productCatalog/"
PRODUCTS = BASE + "productList/products_singles_1.json"  # 1 is Magic
PRICE_GUIDE = BASE + "priceGuide/price_guide_1.json"
COLUMN = "cardmarket_retail_normal"
# An expansion counts as FWB when it holds at least this share of FWB's card names.
MATCH_SHARE = 0.9


def mcm_ids(card_identifiers: Path) -> set[int]:
    """Cardmarket product IDs of every MTGJSON card, from cardIdentifiers.csv.gz."""
    with gzip.open(card_identifiers, "rt", encoding="utf-8", newline="") as f:
        return {
            int(row["mcmId"])
            for row in csv.DictReader(f)
            if (row.get("mcmId") or "").isdigit()
        }


def _rows(data: dict) -> list[dict]:
    """The list of records in one of Cardmarket's files ("products" or "priceGuides")."""
    return next((v for v in data.values() if isinstance(v, list)), [])


def fwb_prices(
    products: list[dict],
    guides: list[dict],
    known_products: set[int],
    fwb_names: dict[str, list[str]],
    norm,
) -> dict[str, dict[str, float]]:
    """Scryfall ID -> {COLUMN: EUR} for FWB printings.

    fwb_names maps each FWB card's normalized name to its printings (one per language), which share
    Cardmarket's single product for the card. A name sold as several products in the expansion
    (basic lands in versions) gets no price: there is no telling which printing is which.
    """
    known = {p["idExpansion"] for p in products if p.get("idProduct") in known_products}
    by_expansion: dict[int, list[dict]] = defaultdict(list)
    for p in products:
        if p.get("idExpansion") not in known:
            by_expansion[p.get("idExpansion")].append(p)
    need = MATCH_SHARE * len(fwb_names)
    candidates = [
        e
        for e, items in by_expansion.items()
        if fwb_names
        and len({norm(p.get("name") or "") for p in items} & fwb_names.keys()) >= need
    ]
    if len(candidates) != 1:
        print(f"cardmarket: FWB expansion not found, candidates {candidates}")
        return {}
    items = by_expansion[candidates[0]]
    count = defaultdict(int)
    for p in items:
        count[norm(p.get("name") or "")] += 1
    trend = {g.get("idProduct"): g.get("trend") for g in guides}
    out: dict[str, dict[str, float]] = {}
    for p in items:
        name = norm(p.get("name") or "")
        price = trend.get(p.get("idProduct"))
        if count[name] != 1 or name not in fwb_names or not price:
            continue
        for sid in fwb_names[name]:
            out[sid] = {COLUMN: float(price)}
    print(f"cardmarket: expansion {candidates[0]}, prices for {len(out)} FWB printings")
    return out


def fetch_fwb_prices(
    cache: Path, card_identifiers: Path, fwb_names: dict[str, list[str]], norm
) -> dict[str, dict[str, float]]:
    """Downloads today's product list and price guide (two requests a day) and prices FWB.

    A download or format problem leaves FWB without Cardmarket prices; it doesn't stop the build.
    """
    folder = cache / "cardmarket" / datetime.now(UTC).strftime("%Y-%m-%d")
    try:
        products = json.loads(
            sources.download(PRODUCTS, folder / "products_singles_1.json").read_bytes()
        )
        guides = json.loads(
            sources.download(PRICE_GUIDE, folder / "price_guide_1.json").read_bytes()
        )
    except (OSError, ValueError) as e:
        print(f"cardmarket: skipped, {e}")
        return {}
    return fwb_prices(
        _rows(products), _rows(guides), mcm_ids(card_identifiers), fwb_names, norm
    )
