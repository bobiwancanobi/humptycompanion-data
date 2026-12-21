import csv
import gzip

from humptycompanion_data.cardmarket import COLUMN, fwb_prices, mcm_ids
from humptycompanion_data.catalog import norm

# Three FWB cards, each printed in Italian and German.
FWB = {
    "taiga": ["taiga-it", "taiga-de"],
    "fastbond": ["fastbond-it", "fastbond-de"],
    "island": ["island-it", "island-de"],
}


def product(pid, name, expansion):
    return {"idProduct": pid, "name": name, "idExpansion": expansion}


PRODUCTS = [
    # Revised: MTGJSON knows its products.
    product(1, "Taiga", 10),
    product(2, "Fastbond", 10),
    product(3, "Island", 10),
    # Foreign White Bordered: unknown to MTGJSON, Island in two versions.
    product(11, "Taiga", 20),
    product(12, "Fastbond", 20),
    product(13, "Island (Version 1)", 20),
    product(14, "Island (Version 2)", 20),
    product(15, "Island", 20),
    product(16, "Island", 20),
    # An unrelated expansion.
    product(21, "Lightning Bolt", 30),
]
GUIDES = [
    {"idProduct": 1, "trend": 300.0},
    {"idProduct": 11, "trend": 224.86, "avg": 190.0},
    {"idProduct": 12, "trend": 0},  # no price
    {"idProduct": 15, "trend": 0.5},
]


def test_fwb_gets_its_own_expansions_trend_in_every_language():
    found = fwb_prices(PRODUCTS, GUIDES, {1, 2, 3}, FWB, norm)
    assert found == {
        "taiga-it": {COLUMN: 224.86},
        "taiga-de": {COLUMN: 224.86},
    }


def test_no_unique_expansion_means_no_prices():
    # Without MTGJSON's IDs, Revised looks like FWB too: two candidates, so nothing is guessed.
    assert fwb_prices(PRODUCTS, GUIDES, set(), FWB, norm) == {}
    assert fwb_prices([], GUIDES, {1}, FWB, norm) == {}


def test_mcm_ids(tmp_path):
    path = tmp_path / "ids.csv.gz"
    with gzip.open(path, "wt", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["uuid", "scryfallId", "mcmId", "mcmMetaId"])
        w.writerow(["a", "s1", "123", "9"])
        w.writerow(["b", "s2", "", ""])
    assert mcm_ids(path) == {123}
