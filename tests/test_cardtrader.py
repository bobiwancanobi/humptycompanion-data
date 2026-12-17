from humptycompanion_data.cardtrader import cheapest, merge

RATES = {"EUR": 1.0, "USD": 1.25}


def to_eur(value, currency):
    return value / RATES[currency] if currency in RATES else None


def offer(cents, condition="Near Mint", foil=False, zero=False, currency="EUR"):
    return {
        "price": {"cents": cents, "currency": currency},
        "properties_hash": {
            "condition": condition,
            "mtg_foil": foil,
            "mtg_language": "it",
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
