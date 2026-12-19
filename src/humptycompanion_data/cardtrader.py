"""CardTrader marketplace prices (API v2, needs the CARDTRADER_TOKEN of a CardTrader account).

For each printing and finish: the cheapest Near Mint or Mint offer in any language, from every
seller (`cardtrader`) and from sellers shipping through CardTrader Zero (`cardtraderzero`).
"""

import time
from collections.abc import Callable

from . import sources

API = "https://api.cardtrader.com/api/v2"
MAGIC_GAME_ID = 1
# CardTrader allows 200 requests per 10 s overall and 10 per second on marketplace
# products; one request every 0.25 s stays well under both.
PAUSE = 0.25
GOOD_CONDITIONS = frozenset({"Mint", "Near Mint"})
# "Foreign White Bordered", the catalog's set FWB. Its blueprints have no Scryfall IDs.
FWB_EXPANSION = "3ed3"

# (amount, currency) -> EUR, or None when the currency has no rate.
ToEur = Callable[[float, str], float | None]


def cheapest(
    products: dict[str, list[dict]], scryfall_of: dict[int, str], to_eur: ToEur
) -> dict[str, dict[str, float]]:
    """Scryfall ID -> {price column: EUR} from one expansion's marketplace products.

    products is the API's answer, keyed by blueprint id; scryfall_of maps blueprint ids.
    """
    out: dict[str, dict[str, float]] = {}
    for blueprint, offers in products.items():
        sid = scryfall_of.get(int(blueprint))
        if sid is None:
            continue
        for offer in offers:
            props = offer.get("properties_hash") or {}
            if props.get("condition") not in GOOD_CONDITIONS:
                continue
            price = offer.get("price") or {}
            eur = to_eur(price.get("cents", 0) / 100, price.get("currency", "EUR"))
            if not eur:
                continue
            finish = "foil" if props.get("mtg_foil") else "normal"
            providers = ["cardtrader"]
            if (offer.get("user") or {}).get("can_sell_via_hub"):
                providers.append("cardtraderzero")
            row = out.setdefault(sid, {})
            for provider in providers:
                column = f"{provider}_retail_{finish}"
                if eur < row.get(column, float("inf")):
                    row[column] = eur
    return out


def merge(into: dict[str, dict[str, float]], more: dict[str, dict[str, float]]) -> None:
    """Keeps the lower price where both have one (a printing listed in two expansions)."""
    for sid, columns in more.items():
        row = into.setdefault(sid, {})
        for column, value in columns.items():
            if value < row.get(column, float("inf")):
                row[column] = value


def fwb_prices(
    products: dict[str, list[dict]],
    blueprints: list[dict],
    fwb: dict[tuple[str, str], str],
    to_eur: ToEur,
) -> dict[str, dict[str, float]]:
    """cheapest() for FWB, where one blueprint sells the card in every language.

    fwb maps (collector number, language) -> Scryfall ID.
    """
    out: dict[str, dict[str, float]] = {}
    for lang in {lang for _, lang in fwb}:
        scryfall_of = {}
        for b in blueprints:
            # CardTrader pads numbers to three digits ("099"), Scryfall doesn't.
            padded = (b.get("fixed_properties") or {}).get("collector_number")
            number = (padded or "").lstrip("0")
            if (number, lang) in fwb:
                scryfall_of[b["id"]] = fwb[number, lang]
        in_lang = {
            blueprint: [
                o
                for o in offers
                if (o.get("properties_hash") or {}).get("mtg_language") == lang
            ]
            for blueprint, offers in products.items()
        }
        merge(out, cheapest(in_lang, scryfall_of, to_eur))
    return out


def fetch_prices(
    token: str, to_eur: ToEur, fwb: dict[tuple[str, str], str]
) -> dict[str, dict[str, float]]:
    """Every Magic expansion's blueprints (for Scryfall IDs), then its marketplace offers.

    fwb: see fwb_prices.
    """
    headers = {"Authorization": f"Bearer {token}"}

    def get(path: str):
        time.sleep(PAUSE)
        return sources.fetch_json(API + path, headers)

    prices: dict[str, dict[str, float]] = {}
    expansions = [e for e in get("/expansions") if e.get("game_id") == MAGIC_GAME_ID]
    for expansion in expansions:
        blueprints = get(f"/blueprints/export?expansion_id={expansion['id']}")
        if expansion.get("code") == FWB_EXPANSION:
            products = get(f"/marketplace/products?expansion_id={expansion['id']}")
            found = fwb_prices(products, blueprints, fwb, to_eur)
            print(f"cardtrader: prices for {len(found)} of {len(fwb)} FWB printings")
            merge(prices, found)
            continue
        scryfall_of = {
            b["id"]: b["scryfall_id"] for b in blueprints if b.get("scryfall_id")
        }
        if not scryfall_of:
            continue  # sealed products and other expansions without single cards
        products = get(f"/marketplace/products?expansion_id={expansion['id']}")
        merge(prices, cheapest(products, scryfall_of, to_eur))
    print(
        f"cardtrader: {len(expansions)} expansions, prices for {len(prices)} printings"
    )
    return prices
