from humptycompanion_data.cardtrader import cheapest, fwb_prices, merge

RATES = {"EUR": 1.0, "USD": 1.25}


def to_eur(value, currency):
    return value / RATES[currency] if currency in RATES else None


def offer(
    cents, condition="Near Mint", foil=False, zero=False, currency="EUR", lang="it"
):
    return {
        "price": {"cents": cents, "currency": currency},
        "properties_hash": {
            "condition": condition,
            "mtg_foil": foil,
            "mtg_language": lang,
        },
        "user": {"can_sell_via_hub": zero},
    }


def test_cheapest_good_offer_per_finish_and_zero():
    products = {
        "10": [
            offer(300),
            offer(150, condition="Slightly Played"),  # not NM: ignored
            offer(250, zero=True),
            offer(200, condition="Mint"),
            offer(900, foil=True, zero=True),
            offer(500, currency="USD"),  # 4.00 EUR, not the cheapest
            offer(1, currency="XYZ"),  # no rate: ignored
        ],
        "11": [offer(100)],  # no Scryfall ID: ignored
    }
    assert cheapest(products, {10: "bolt"}, to_eur) == {
        "bolt": {
            "cardtrader_retail_normal": 2.0,
            "cardtraderzero_retail_normal": 2.5,
            "cardtrader_retail_foil": 9.0,
            "cardtraderzero_retail_foil": 9.0,
        }
    }


def test_merge_keeps_the_lower_price():
    prices = {"bolt": {"cardtrader_retail_normal": 2.0}}
    merge(
        prices,
        {
            "bolt": {"cardtrader_retail_normal": 1.5, "cardtrader_retail_foil": 4.0},
            "goyf": {"cardtrader_retail_normal": 30.0},
        },
    )
    assert prices == {
        "bolt": {"cardtrader_retail_normal": 1.5, "cardtrader_retail_foil": 4.0},
        "goyf": {"cardtrader_retail_normal": 30.0},
    }


def test_fwb_offers_go_to_the_printing_in_their_language():
    blueprints = [
        # A Scryfall ID here would be another printing's: the number decides.
        {
            "id": 10,
            "scryfall_id": "x",
            "fixed_properties": {"collector_number": "287"},
        },
        {"id": 11, "fixed_properties": {"collector_number": "999"}},
        {"id": 12},  # a sealed product
        {"id": 13, "fixed_properties": {"collector_number": "099"}},
    ]
    products = {
        "10": [
            offer(50000, lang="it"),
            offer(52000, lang="it", zero=True),
            offer(35000, lang="it", zero=True, condition="Slightly Played"),
            offer(60000, lang="de", zero=True),
            offer(100, lang="en", zero=True),  # no such printing: ignored
        ],
        "11": [offer(100, lang="it")],
        "12": [offer(100, lang="it")],
        "13": [offer(200, lang="fr")],
    }
    fwb = {
        ("287", "it"): "taiga-it",
        ("287", "de"): "taiga-de",
        ("287", "fr"): "taiga-fr",  # no offers: no price
        ("99", "fr"): "ritual-fr",
    }
    assert fwb_prices(products, blueprints, fwb, to_eur) == {
        "taiga-it": {
            "cardtrader_retail_normal": 500.0,
            "cardtraderzero_retail_normal": 520.0,
        },
        "taiga-de": {
            "cardtrader_retail_normal": 600.0,
            "cardtraderzero_retail_normal": 600.0,
        },
        "ritual-fr": {"cardtrader_retail_normal": 2.0},
    }
