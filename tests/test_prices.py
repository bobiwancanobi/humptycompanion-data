import gzip
import json
import sqlite3

from humptycompanion_data.prices import build_prices, parse_ecb, scryfall_ids

ECB = b"""<?xml version="1.0" encoding="UTF-8"?>
<gesmes:Envelope xmlns:gesmes="http://www.gesmes.org/xml/2002-08-01"
 xmlns="http://www.ecb.int/vocabulary/2002-08-01/eurofxref">
 <Cube><Cube time="2026-12-16">
  <Cube currency="USD" rate="1.0412"/><Cube currency="GBP" rate="0.8301"/>
 </Cube></Cube>
</gesmes:Envelope>"""

PRICES = {
    "meta": {"date": "2026-12-16"},
    "data": {
        "uuid-bolt": {
            "paper": {
                "tcgplayer": {
                    "currency": "USD",
                    "retail": {"normal": {"2026-12-15": 1.5, "2026-12-16": 1.75}},
                    "buylist": {"normal": {"2026-12-16": 1.0}},
                },
                "cardmarket": {
                    "currency": "EUR",
                    "retail": {
                        "normal": {"2026-12-16": 1.2},
                        "foil": {"2026-12-16": 4.0},
                    },
                },
                "newstore": {
                    "currency": "USD",
                    "retail": {"normal": {"2026-12-16": 9.0}},
                },
            },
            "mtgo": {
                "cardhoarder": {
                    "currency": "TIX",
                    "retail": {"normal": {"2026-12-16": 0.03}},
                }
            },
        },
        # Two faces of one card: same Scryfall ID, the first value wins.
        "uuid-delver-a": {
            "paper": {
                "tcgplayer": {
                    "currency": "USD",
                    "retail": {"normal": {"2026-12-16": 0.5}},
                }
            }
        },
        "uuid-delver-b": {
            "paper": {
                "tcgplayer": {
                    "currency": "USD",
                    "retail": {"normal": {"2026-12-16": 0.6}},
                }
            }
        },
        "uuid-unknown": {
            "paper": {
                "tcgplayer": {
                    "currency": "USD",
                    "retail": {"normal": {"2026-12-16": 2.0}},
                }
            }
        },
    },
}

IDENTIFIERS = (
    "uuid,scryfallId,mcmId\n"
    "uuid-bolt,b-m10,123\n"
    "uuid-delver-a,delver-isd,\n"
    "uuid-delver-b,delver-isd,\n"
    "uuid-noscry,,\n"
)


def build(tmp_path, extra=None):
    prices_path = tmp_path / "AllPricesToday.json.gz"
    with gzip.open(prices_path, "wt", encoding="utf-8") as f:
        json.dump(PRICES, f)
    ids_path = tmp_path / "cardIdentifiers.csv.gz"
    with gzip.open(ids_path, "wt", encoding="utf-8", newline="") as f:
        f.write(IDENTIFIERS)
    out = tmp_path / "prices.sqlite"
    ids = scryfall_ids(ids_path)
    assert "uuid-noscry" not in ids  # rows without a Scryfall ID are dropped
    stats = build_prices(
        out, prices_path, ids, ECB, {"mtgjson_date": "2026-12-16"}, extra
    )
    db = sqlite3.connect(out)
    db.row_factory = sqlite3.Row
    return stats, db


def test_parse_ecb():
    date, rates = parse_ecb(ECB)
    assert date == "2026-12-16"
    assert rates == {"EUR": 1.0, "USD": 1.0412, "GBP": 0.8301}


def test_latest_price_per_provider_list_finish(tmp_path):
    stats, db = build(tmp_path)
    assert stats == {"price": 2, "unmapped_uuid": 1, "fx_rate": 3}
    bolt = db.execute("SELECT * FROM price WHERE scryfall_id = 'b-m10'").fetchone()
    assert bolt["tcgplayer_retail_normal"] == 1.75
    assert bolt["tcgplayer_buylist_normal"] == 1.0
    assert bolt["cardmarket_retail_foil"] == 4.0
    assert bolt["cardhoarder_retail_normal"] == 0.03
    assert bolt["cardkingdom_retail_normal"] is None


def test_faces_merge_and_currencies(tmp_path):
    _, db = build(tmp_path)
    delver = db.execute(
        "SELECT * FROM price WHERE scryfall_id = 'delver-isd'"
    ).fetchone()
    assert delver["tcgplayer_retail_normal"] == 0.5
    currencies = dict(db.execute("SELECT name, currency FROM provider").fetchall())
    assert currencies == {"tcgplayer": "USD", "cardmarket": "EUR", "cardhoarder": "TIX"}
    meta = dict(db.execute("SELECT key, value FROM meta").fetchall())
    assert meta["fx_date"] == "2026-12-16"


def test_extra_prices_from_cardtrader(tmp_path):
    extra = {
        "b-m10": {"cardtrader_retail_normal": 1.2, "cardtraderzero_retail_normal": 1.5},
        "only-on-cardtrader": {"cardtrader_retail_foil": 9.0},
    }
    stats, db = build(tmp_path, extra)
    assert stats["price"] == 3
    bolt = db.execute("SELECT * FROM price WHERE scryfall_id = 'b-m10'").fetchone()
    assert bolt["tcgplayer_retail_normal"] == 1.75  # MTGJSON prices stay
    assert bolt["cardtrader_retail_normal"] == 1.2
    assert bolt["cardtraderzero_retail_normal"] == 1.5
    currencies = dict(db.execute("SELECT name, currency FROM provider").fetchall())
    assert currencies["cardtrader"] == "EUR"
    assert currencies["cardtraderzero"] == "EUR"
    meta = dict(db.execute("SELECT key, value FROM meta").fetchall())
    assert meta["schema_version"] == "2"
