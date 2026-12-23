import csv
import gzip
import json
import sqlite3

from humptycompanion_data.catalog import (
    build_catalog,
    fwb_printings,
    image_uri,
    norm,
)

BOLT = "11111111-0000-0000-0000-000000000001"
DELVER = "22222222-0000-0000-0000-000000000002"
KRENKO = "33333333-0000-0000-0000-000000000003"
GOBLIN = "44444444-0000-0000-0000-000000000004"
BOLT_LEGAL = {"standard": "not_legal", "modern": "legal", "vintage": "restricted"}


def bolt(pid, set_code, cn, lang="en", **extra):
    return {
        "id": pid,
        "oracle_id": BOLT,
        "name": "Lightning Bolt",
        "lang": lang,
        "layout": "normal",
        "mana_cost": "{R}",
        "cmc": 1.0,
        "type_line": "Instant",
        "oracle_text": "Lightning Bolt deals 3 damage to any target.",
        "colors": ["R"],
        "color_identity": ["R"],
        "keywords": [],
        "legalities": BOLT_LEGAL,
        "reserved": False,
        "set": set_code,
        "collector_number": cn,
        "rarity": "common",
        "finishes": ["nonfoil", "foil"],
        "games": ["paper", "mtgo"],
        "reprint": set_code != "lea",
        "image_uris": {"normal": image_uri(pid, 7)},
        **extra,
    }


DEFAULT = [
    bolt("b-lea", "lea", "161"),
    bolt("b-m10", "m10", "146"),
    {
        "id": "delver-isd",
        "name": "Delver of Secrets // Insectile Aberration",
        "oracle_id": DELVER,
        "lang": "en",
        "layout": "transform",
        "cmc": 1.0,
        "type_line": "Creature — Human Wizard // Creature — Human Insect",
        "color_identity": ["U"],
        "legalities": {"modern": "legal", "pauper": "legal"},
        "set": "isd",
        "collector_number": "51",
        "rarity": "common",
        "finishes": ["nonfoil"],
        "games": ["paper"],
        "card_faces": [
            {
                "name": "Delver of Secrets",
                "mana_cost": "{U}",
                "type_line": "Creature — Human Wizard",
                "oracle_text": "At the beginning of your upkeep, look at the top card.",
                "power": "1",
                "toughness": "1",
                "colors": ["U"],
                "image_uris": {"normal": image_uri("delver-isd", 9, "front")},
            },
            {
                "name": "Insectile Aberration",
                "mana_cost": "",
                "type_line": "Creature — Human Insect",
                "oracle_text": "Flying",
                "power": "3",
                "toughness": "2",
                "colors": ["U"],
                "image_uris": {"normal": image_uri("delver-isd", 9, "back")},
            },
        ],
    },
    {
        "id": "krenko-m13",
        "oracle_id": KRENKO,
        "name": "Krenko, Mob Boss",
        "lang": "en",
        "layout": "normal",
        "mana_cost": "{2}{R}{R}",
        "cmc": 4.0,
        "type_line": "Legendary Creature — Goblin Warrior",
        "oracle_text": "{T}: Create X 1/1 red Goblin creature tokens.",
        "colors": ["R"],
        "color_identity": ["R"],
        "legalities": {"commander": "legal"},
        "game_changer": True,
        "image_uris": {"normal": "https://elsewhere.example/krenko.jpg"},
        "set": "m13",
        "collector_number": "139",
        "rarity": "rare",
        "finishes": ["nonfoil", "foil"],
        "games": ["paper"],
        "all_parts": [
            {"id": "krenko-m13", "component": "combo_piece"},
            {"id": "goblin-tm13", "component": "token"},
        ],
    },
    {
        "id": "goblin-tm13",
        "oracle_id": GOBLIN,
        "name": "Goblin",
        "lang": "en",
        "layout": "token",
        "cmc": 0,
        "type_line": "Token Creature — Goblin",
        "colors": ["R"],
        "color_identity": ["R"],
        "legalities": {},
        "set": "tm13",
        "collector_number": "4",
        "rarity": "common",
        "finishes": ["nonfoil"],
        "games": ["paper"],
    },
]

ALL = DEFAULT + [
    bolt("b-m10-it", "m10", "146", lang="it", printed_name="Fulmine"),
    bolt("b-m10-de", "m10", "146", lang="de", printed_name="Blitzschlag"),
    bolt("b-m10-ko", "m10", "146", lang="ko", printed_name="번개"),
    bolt(
        "b-xyz-it", "xyz", "1", lang="it", printed_name="Fulmine"
    ),  # no English printing
]

RULINGS = [
    {
        "oracle_id": BOLT,
        "source": "wotc",
        "published_at": "2004-10-04",
        "comment": "Ok.",
    },
    {
        "oracle_id": "unknown",
        "source": "wotc",
        "published_at": "2004-10-04",
        "comment": "x",
    },
]

SETS = [
    {
        "code": "lea",
        "name": "Limited Edition Alpha",
        "set_type": "core",
        "digital": False,
    }
]


UUIDS = {
    "uuid-krenko": "krenko-m13",
    "uuid-bolt-m10": "b-m10",
    "uuid-delver-a": "delver-isd",
    "uuid-delver-b": "delver-isd",
}


def board(*entries):
    return json.dumps([{"uuid": u, "count": n, **extra} for u, n, extra in entries])


SET_DECKS = [
    {
        "setCode": "C13",
        "name": "Goblin Horde",
        "type": "Commander Deck",
        "releaseDate": "2013-11-01",
        "commander": board(("uuid-krenko", 1, {})),
        "mainBoard": board(
            ("uuid-bolt-m10", 2, {"isFoil": True}),
            ("uuid-delver-a", 1, {}),  # both faces map to one printing
            ("uuid-delver-b", 1, {}),
            ("uuid-missing", 1, {}),
        ),
        "sideBoard": "[]",
    },
    {  # nothing maps: the deck is left out
        "setCode": "XXX",
        "name": "Ghost Deck",
        "type": "Theme Deck",
        "releaseDate": "",
        "commander": "[]",
        "mainBoard": board(("uuid-missing", 4, {})),
        "sideBoard": "[]",
    },
]


def write_jsonl(path, objects):
    with gzip.open(path, "wt", encoding="utf-8") as f:
        f.writelines(json.dumps(o) + "\n" for o in objects)
    return path


def write_csv(path, rows):
    with gzip.open(path, "wt", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


def build(
    tmp_path, with_foreign=True, default=DEFAULT, set_decks=SET_DECKS, secret_lair=()
):
    out = tmp_path / "catalog.sqlite"
    stats = build_catalog(
        out,
        write_jsonl(tmp_path / "default.jsonl.gz", default),
        write_jsonl(tmp_path / "all.jsonl.gz", ALL) if with_foreign else None,
        write_jsonl(tmp_path / "rulings.jsonl.gz", RULINGS),
        SETS,
        {"scryfall_updated_at": "2026-12-13"},
        set_decks=write_csv(tmp_path / "setDecks.csv.gz", set_decks),
        uuid_to_scryfall=UUIDS,
        secret_lair=secret_lair,
    )
    return stats, sqlite3.connect(out)


def test_precons(tmp_path):
    stats, db = build(tmp_path)
    assert (stats["precon"], stats["precon_card"], stats["precon_skipped"]) == (1, 3, 2)
    assert db.execute(
        "SELECT set_code, name, type, digital FROM precon"
    ).fetchall() == [("c13", "Goblin Horde", "Commander Deck", 0)]
    cards = db.execute(
        "SELECT p.scryfall_id, c.board, c.count, c.finish FROM precon_card c "
        "JOIN printing p ON p.id = c.printing_ref ORDER BY p.scryfall_id"
    ).fetchall()
    assert cards == [
        ("b-m10", "main", 2, "foil"),
        ("delver-isd", "main", 1, "nonfoil"),
        ("krenko-m13", "commander", 1, "nonfoil"),
    ]


def test_secret_lair_extras(tmp_path):
    """The fixed card, the choices and the pool of a drop's product go to its sideboard."""

    def card(uuid, scryfall_id):
        return {"uuid": uuid, "identifiers": {"scryfallId": scryfall_id}}

    path = tmp_path / "SLD.json.gz"
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(
            {
                "data": {
                    "cards": [
                        card("u-krenko", "krenko-m13"),
                        card("u-delver-a", "delver-isd"),  # two faces, one printing
                        card("u-delver-b", "delver-isd"),
                        card("u-unknown", "not-in-scryfall-data"),
                    ],
                    "tokens": [card("u-lea", "b-lea")],
                    "booster": {
                        "bonus-drop": {
                            "sheets": {
                                "pool": {
                                    "foil": True,
                                    "cards": {
                                        "u-delver-a": 1,
                                        "u-delver-b": 1,
                                        "u-unknown": 1,
                                    },
                                }
                            }
                        }
                    },
                    "sealedProduct": [
                        {
                            "contents": {
                                "deck": [{"set": "sld", "name": "Drop"}],
                                "card": [{"uuid": "u-krenko", "foil": True}],
                                "variable": [
                                    {"configs": [{"card": [{"uuid": "u-lea"}]}]}
                                ],
                                "pack": [{"set": "sld", "code": "bonus-drop"}],
                            }
                        },
                        {"contents": {"sealed": [{"name": "Drop"}]}},  # a bundle
                        {},
                    ],
                }
            },
            f,
        )
    drop = {
        "setCode": "SLD",
        "name": "Drop",
        "type": "Secret Lair Drop",
        "releaseDate": "2022-01-01",
        "commander": "[]",
        "mainBoard": board(("uuid-bolt-m10", 1, {})),
        "sideBoard": "[]",
    }
    other = {**drop, "type": "Commander Deck"}
    stats, db = build(tmp_path, set_decks=[drop, other], secret_lair=[path])
    assert stats["secret_lair_extra"] == 3
    cards = db.execute(
        "SELECT c.precon_id, p.scryfall_id, c.board, c.count, c.finish FROM precon_card c "
        "JOIN printing p ON p.id = c.printing_ref ORDER BY 1, 3, 2"
    ).fetchall()
    assert cards == [
        (1, "b-m10", "main", 1, "nonfoil"),
        (1, "b-lea", "side", 1, "nonfoil"),
        (1, "delver-isd", "side", 1, "foil"),
        (1, "krenko-m13", "side", 1, "foil"),
        (2, "b-m10", "main", 1, "nonfoil"),
    ]


def test_norm():
    assert norm("Æther Vial") == "aether vial"
    assert norm("Lim-Dûl's Vault") == "lim-dul's vault"
    assert norm("Séance") == "seance"
    assert (
        norm("ガイアの揺籃の地") == "ガイアの揺籃の地"
    )  # Japanese voiced marks survive


def test_printings_share_one_oracle(tmp_path):
    stats, db = build(tmp_path)
    assert stats["oracle"] == 4
    assert stats["printing"] == 5
    rows = db.execute(
        "SELECT p.set_code, o.name, o.colors, o.legal FROM printing p "
        "JOIN oracle o ON o.id = p.oracle_ref WHERE o.oracle_id = ? ORDER BY p.set_code",
        (BOLT,),
    ).fetchall()
    assert [r[0] for r in rows] == ["lea", "m10"]
    assert rows[0][2] == 8  # red bit


def test_legal_string_follows_format_table(tmp_path):
    _, db = build(tmp_path)
    formats = [r[0] for r in db.execute("SELECT name FROM format ORDER BY idx")]
    legal = db.execute(
        "SELECT legal FROM oracle WHERE oracle_id = ?", (BOLT,)
    ).fetchone()[0]
    assert len(legal) == len(formats)
    status = dict(zip(formats, legal, strict=True))
    assert status["modern"] == "l"
    assert status["vintage"] == "r"
    assert status["standard"] == "n"
    assert status["commander"] == "n"  # missing from the card's legalities


def test_transform_card_uses_faces(tmp_path):
    _, db = build(tmp_path)
    mana, text, power, colors, faces = db.execute(
        "SELECT mana_cost, oracle_text, power, colors, faces FROM oracle WHERE oracle_id = ?",
        (DELVER,),
    ).fetchone()
    assert mana == "{U}"
    assert text.endswith("\n//\nFlying")
    assert power == "1"
    assert colors == 2  # blue bit
    assert [f["name"] for f in json.loads(faces)] == [
        "Delver of Secrets",
        "Insectile Aberration",
    ]
    image = db.execute(
        "SELECT img_version, img_faces FROM printing WHERE scryfall_id = 'delver-isd'"
    ).fetchone()
    assert image == (9, 2)


def test_face_rows(tmp_path):
    _, db = build(tmp_path)
    rows = db.execute(
        "SELECT o.oracle_id, f.idx, f.colors, f.power, f.toughness, f.loyalty "
        "FROM face f JOIN oracle o ON o.id = f.oracle_ref ORDER BY f.idx"
    ).fetchall()
    # Single-face cards have no rows.
    assert rows == [(DELVER, 0, 2, "1", "1", None), (DELVER, 1, 2, "3", "2", None)]


def test_regular_printing_describes_a_reversible_card(tmp_path):
    face = {
        "oracle_id": BOLT,
        "name": "Lightning Bolt",
        "mana_cost": "{R}",
        "type_line": "Instant",
        "oracle_text": "Lightning Bolt deals 3 damage to any target.",
        "colors": ["R"],
    }
    reversible = {
        **bolt("b-sld", "sld", "1"),
        "name": "Lightning Bolt // Lightning Bolt",
        "layout": "reversible_card",
        "card_faces": [face, face],
    }
    for key in ("oracle_id", "mana_cost", "type_line", "oracle_text", "colors"):
        del reversible[key]
    # The reversible printing comes first, as it can in Scryfall's bulk file.
    stats, db = build(tmp_path, default=[reversible, bolt("b-m10", "m10", "146")])
    assert stats["oracle"] == 1
    assert db.execute(
        "SELECT name, layout, type_line, faces FROM oracle"
    ).fetchall() == [("Lightning Bolt", "normal", "Instant", None)]
    assert db.execute("SELECT count(*) FROM printing").fetchone()[0] == 2


def test_images_store_only_the_version(tmp_path):
    stats, db = build(tmp_path)
    images = {
        sid: (v, n)
        for sid, v, n in db.execute(
            "SELECT scryfall_id, img_version, img_faces FROM printing"
        )
    }
    assert images["b-lea"] == (7, 1)
    assert images["goblin-tm13"] == (None, 0)  # no image at all
    assert images["krenko-m13"] == (None, 0)  # URL off the pattern: counted
    assert stats["image_unmatched"] == 1


def test_tokens_link_oracles(tmp_path):
    _, db = build(tmp_path)
    rows = db.execute(
        "SELECT a.name, b.name FROM token_link t "
        "JOIN oracle a ON a.id = t.oracle_ref JOIN oracle b ON b.id = t.token_oracle_ref"
    ).fetchall()
    assert rows == [("Krenko, Mob Boss", "Goblin")]


def test_foreign_names(tmp_path):
    stats, db = build(tmp_path)
    # Korean is not a search language; the two Italian printings share one name.
    assert stats["foreign_name"] == 2
    assert db.execute(
        "SELECT lang, name FROM foreign_name ORDER BY lang"
    ).fetchall() == [("de", "Blitzschlag"), ("it", "Fulmine")]
    names = db.execute(
        "SELECT o.name FROM foreign_name n JOIN oracle o ON o.id = n.oracle_ref "
        "WHERE n.name_norm LIKE '%fulmin%'"
    ).fetchall()
    assert names == [("Lightning Bolt",)]


def test_other_english_names_are_searchable(tmp_path):
    cards = [
        bolt("b-sds", "sds", "1", flavor_name="Wrath of Khan"),
        bolt("b-om1", "om1", "2", printed_name="Omen Bolt"),
        bolt("b-lea", "lea", "3", printed_name="Lightning Bolt"),
    ]
    out = tmp_path / "catalog.sqlite"
    build_catalog(
        out,
        write_jsonl(tmp_path / "default.jsonl.gz", cards),
        None,
        write_jsonl(tmp_path / "rulings.jsonl.gz", []),
        SETS,
        {},
    )
    assert sqlite3.connect(out).execute(
        "SELECT o.name, n.lang, n.name_norm FROM foreign_name n "
        "JOIN oracle o ON o.id = n.oracle_ref ORDER BY n.name"
    ).fetchall() == [
        ("Lightning Bolt", "en", "omen bolt"),
        ("Lightning Bolt", "en", "wrath of khan"),
    ]


def test_foreign_white_border_is_its_own_set(tmp_path):
    revised = {
        "code": "3ed",
        "name": "Revised Edition",
        "set_type": "core",
        "released_at": "1994-04-11",
        "icon_svg_uri": "https://x/3ed.svg",
    }
    english = bolt("b-3ed", "3ed", "162")
    foreign = [
        bolt("b-3ed-it", "3ed", "162", lang="it", printed_name="Fulmine"),
        bolt("b-3ed-fr", "3ed", "162", lang="fr", printed_name="Foudre"),
        bolt("b-3ed-de", "3ed", "162", lang="de", printed_name="Blitzschlag"),
    ]
    out = tmp_path / "catalog.sqlite"
    stats = build_catalog(
        out,
        write_jsonl(tmp_path / "default.jsonl.gz", [*DEFAULT, english]),
        write_jsonl(tmp_path / "all.jsonl.gz", [*ALL, english, *foreign]),
        write_jsonl(tmp_path / "rulings.jsonl.gz", RULINGS),
        [*SETS, revised],
        {},
    )
    db = sqlite3.connect(out)
    assert stats["foreign_white_border"] == 3
    assert db.execute(
        "SELECT p.scryfall_id, p.lang, p.printed_name, p.collector_number, o.name "
        "FROM printing p JOIN oracle o ON o.id = p.oracle_ref "
        "WHERE p.set_code = 'fwb' ORDER BY p.scryfall_id"
    ).fetchall() == [
        ("b-3ed-de", "de", "Blitzschlag", "162", "Lightning Bolt"),
        ("b-3ed-fr", "fr", "Foudre", "162", "Lightning Bolt"),
        ("b-3ed-it", "it", "Fulmine", "162", "Lightning Bolt"),
    ]
    assert fwb_printings(out) == {
        ("162", "de"): "b-3ed-de",
        ("162", "fr"): "b-3ed-fr",
        ("162", "it"): "b-3ed-it",
    }
    # Revised keeps only its English cards, and other sets get no foreign printings.
    assert db.execute(
        "SELECT scryfall_id FROM printing WHERE set_code IN ('3ed', 'm10') ORDER BY 1"
    ).fetchall() == [("b-3ed",), ("b-m10",)]
    # One card (number 162) in three languages counts once.
    assert db.execute("SELECT * FROM card_set WHERE code = 'fwb'").fetchall() == [
        (
            "fwb",
            "Foreign White Border",
            "core",
            "1994-04-11",
            1,
            None,
            0,
            "https://x/3ed.svg",
        )
    ]


def test_without_foreign_file(tmp_path):
    stats, db = build(tmp_path, with_foreign=False)
    assert stats["foreign_name"] == 0
    assert db.execute("SELECT count(*) FROM foreign_name").fetchone()[0] == 0


def test_rulings_sets_meta(tmp_path):
    stats, db = build(tmp_path)
    assert stats["ruling"] == 1
    assert (
        db.execute("SELECT name FROM card_set").fetchone()[0] == "Limited Edition Alpha"
    )
    meta = dict(db.execute("SELECT key, value FROM meta"))
    assert meta["schema_version"] == "2"
    assert meta["scryfall_updated_at"] == "2026-12-13"
