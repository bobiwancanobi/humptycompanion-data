"""Builds catalog.sqlite (cards, sets, foreign names, rulings, tokens) from Scryfall bulk data.

The app references cards only by Scryfall ID (printing) or oracle ID (any printing);
the integer ids below are internal to one catalog build.
"""

import csv
import gzip
import json
import re
import sqlite3
import unicodedata
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime
from pathlib import Path

SCHEMA_VERSION = 2
SEARCH_LANGS = frozenset({"it", "es", "fr", "de", "ru", "ja"})
COLOR_BITS = {"W": 1, "U": 2, "B": 4, "R": 8, "G": 16}
FINISH_BITS = {"nonfoil": 1, "foil": 2, "etched": 4}
GAME_BITS = {"paper": 1, "arena": 2, "mtgo": 4}
FLAG_BITS = {
    "digital": 1,
    "promo": 2,
    "reprint": 4,
    "full_art": 8,
    "textless": 16,
    "oversized": 32,
    "variation": 64,
    "booster": 128,
    "story_spotlight": 256,
    "content_warning": 512,
}
LEGALITY_CODES = {"legal": "l", "not_legal": "n", "banned": "b", "restricted": "r"}
# Scryfall files the white-border Italian, French and German cards of 1994 under Revised
# and leaves them out of its default file. ManaBox has them as a set of their own, FWB
# (the white-border sibling of FBB, Foreign Black Border); the catalog does the same.
FWB = "fwb"
FWB_LANGS = frozenset({"it", "fr", "de"})
FACE_KEYS = (
    "name",
    "mana_cost",
    "type_line",
    "oracle_text",
    "power",
    "toughness",
    "loyalty",
    "defense",
    "colors",
)

SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
-- oracle.legal holds one status letter per format (l, n, b, r), at position idx (1-based).
CREATE TABLE format (idx INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
CREATE TABLE card_set (
  code TEXT PRIMARY KEY, name TEXT NOT NULL, set_type TEXT, released_at TEXT,
  card_count INTEGER, parent_code TEXT, digital INTEGER NOT NULL, icon_svg_uri TEXT
);
CREATE TABLE oracle (
  id INTEGER PRIMARY KEY,
  oracle_id TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  name_norm TEXT NOT NULL,
  layout TEXT NOT NULL,
  mana_cost TEXT,
  cmc REAL NOT NULL,
  type_line TEXT,
  oracle_text TEXT,
  power TEXT, toughness TEXT, loyalty TEXT, defense TEXT,
  colors INTEGER NOT NULL,
  color_identity INTEGER NOT NULL,
  produced_mana TEXT,
  keywords TEXT,
  legal TEXT NOT NULL,
  reserved INTEGER NOT NULL,
  game_changer INTEGER NOT NULL,
  faces TEXT
);
-- One row per face of a multi-face card (idx from 0), so a search can match any face.
-- colors is NULL when Scryfall gives the face none (split, adventure, flip cards).
CREATE TABLE face (
  oracle_ref INTEGER NOT NULL REFERENCES oracle(id),
  idx INTEGER NOT NULL,
  colors INTEGER,
  power TEXT, toughness TEXT, loyalty TEXT,
  PRIMARY KEY (oracle_ref, idx)
) WITHOUT ROWID;
CREATE TABLE printing (
  id INTEGER PRIMARY KEY,
  scryfall_id TEXT NOT NULL UNIQUE,
  oracle_ref INTEGER NOT NULL REFERENCES oracle(id),
  set_code TEXT NOT NULL,
  collector_number TEXT NOT NULL,
  cn_sort INTEGER NOT NULL,
  lang TEXT NOT NULL,
  printed_name TEXT,
  rarity TEXT NOT NULL,
  released_at TEXT,
  finishes INTEGER NOT NULL,
  flags INTEGER NOT NULL,
  games INTEGER NOT NULL,
  border_color TEXT,
  frame TEXT,
  frame_effects TEXT,
  promo_types TEXT,
  artist TEXT,
  flavor_text TEXT,
  img_version INTEGER,          -- image URL: see image_uri()
  img_faces INTEGER NOT NULL,   -- 0 no image, 1 front, 2 front and back
  tcgplayer_id INTEGER,
  cardmarket_id INTEGER
);
CREATE INDEX printing_oracle ON printing(oracle_ref);
CREATE INDEX printing_set_cn ON printing(set_code, collector_number);
-- Printed names in the search languages, for every printing in that language, and in
-- English only the names that differ from the card's: other_names().
CREATE TABLE foreign_name (
  oracle_ref INTEGER NOT NULL REFERENCES oracle(id),
  lang TEXT NOT NULL,
  name TEXT NOT NULL,
  name_norm TEXT NOT NULL,
  PRIMARY KEY (oracle_ref, lang, name)
) WITHOUT ROWID;
CREATE TABLE ruling (
  oracle_ref INTEGER NOT NULL REFERENCES oracle(id),
  published_at TEXT, source TEXT, comment TEXT NOT NULL
);
CREATE INDEX ruling_oracle ON ruling(oracle_ref);
CREATE TABLE token_link (
  oracle_ref INTEGER NOT NULL REFERENCES oracle(id),
  token_oracle_ref INTEGER NOT NULL REFERENCES oracle(id),
  PRIMARY KEY (oracle_ref, token_oracle_ref)
) WITHOUT ROWID;
-- Official preconstructed decks (MTGJSON setDecks). digital = every card is a digital-only printing.
CREATE TABLE precon (
  id INTEGER PRIMARY KEY, set_code TEXT NOT NULL, name TEXT NOT NULL,
  type TEXT, released_at TEXT, digital INTEGER NOT NULL
);
CREATE TABLE precon_card (
  precon_id INTEGER NOT NULL REFERENCES precon(id),
  printing_ref INTEGER NOT NULL REFERENCES printing(id),
  board TEXT NOT NULL,   -- commander | main | side (in a Secret Lair Drop: its possible extra cards)
  count INTEGER NOT NULL,
  finish TEXT NOT NULL   -- nonfoil | foil | etched
);
CREATE INDEX precon_card_precon ON precon_card(precon_id);
"""
PRECON_BOARDS = {"commander": "commander", "mainBoard": "main", "sideBoard": "side"}
SECRET_LAIR = "Secret Lair Drop"


def norm(text: str) -> str:
    """Lowercase, expand ligatures and strip Latin accents. The app must apply the same steps."""
    s = text.lower().replace("æ", "ae").replace("œ", "oe")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not "\u0300" <= c <= "\u036f")
    return unicodedata.normalize("NFC", s)


def read_jsonl(path: Path) -> Iterator[dict]:
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def bit_mask(names: Iterable[str] | None, bits: dict[str, int]) -> int:
    return sum(bits[n] for n in set(names or ()) if n in bits)


def cn_sort(collector_number: str) -> int:
    m = re.search(r"\d+", collector_number)
    return int(m.group()) if m else 0


def _first(card: dict, key: str):
    """The card's own value, else the first face's."""
    if card.get(key) is not None:
        return card[key]
    for face in card.get("card_faces") or ():
        if face.get(key) is not None:
            return face[key]
    return None


def _joined_faces(card: dict, key: str, sep: str) -> str | None:
    faces = card.get("card_faces") or ()
    parts = [f[key] for f in faces if f.get(key)]
    return sep.join(parts) if parts else None


def oracle_fields(card: dict) -> tuple:
    """Oracle-level columns, in schema order, without id, oracle_id and legal."""
    faces = card.get("card_faces") or []
    text = card.get("oracle_text")
    if text is None:
        text = _joined_faces(card, "oracle_text", "\n//\n")
    mana_cost = card["mana_cost"] if "mana_cost" in card else _first(card, "mana_cost")
    colors = card.get("colors")
    if colors is None:
        colors = [c for f in faces for c in f.get("colors") or ()]
    face_json = None
    if faces:
        face_json = json.dumps(
            [{k: f[k] for k in FACE_KEYS if f.get(k) is not None} for f in faces],
            ensure_ascii=False,
            separators=(",", ":"),
        )
    return (
        card["name"],
        norm(card["name"]),
        card["layout"],
        mana_cost,
        float(_first(card, "cmc") or 0),
        card.get("type_line") or _joined_faces(card, "type_line", " // "),
        text,
        _first(card, "power"),
        _first(card, "toughness"),
        _first(card, "loyalty"),
        _first(card, "defense"),
        bit_mask(colors, COLOR_BITS),
        bit_mask(card.get("color_identity"), COLOR_BITS),
        "".join(sorted(set(card.get("produced_mana") or ()))) or None,
        "|".join(card.get("keywords") or ()) or None,
        int(bool(card.get("reserved"))),
        int(bool(card.get("game_changer"))),
        face_json,
    )


def image_uri(
    scryfall_id: str, version: int, side: str = "front", size: str = "normal"
) -> str:
    """The URL the app builds from a printing's Scryfall ID and img_version."""
    sid = scryfall_id
    return (
        f"https://cards.scryfall.io/{size}/{side}/{sid[0]}/{sid[1]}/{sid}.jpg?{version}"
    )


def image_version(card: dict) -> tuple[int | None, int] | None:
    """(img_version, img_faces); None if Scryfall's URIs don't fit image_uri()."""
    if card.get("image_uris"):
        uris = [card["image_uris"].get("normal")]
    else:
        uris = [
            (f.get("image_uris") or {}).get("normal")
            for f in card.get("card_faces") or ()
        ]
    uris = [u for u in uris[:2] if u]
    if not uris:
        return None, 0
    m = re.search(r"\?(\d+)$", uris[0])
    if m is None:
        return None
    version = int(m[1])
    for side, uri in zip(("front", "back"), uris):
        if uri != image_uri(card["id"], version, side):
            return None
    return version, len(uris)


def printed_name(card: dict) -> str | None:
    return card.get("printed_name") or _joined_faces(card, "printed_name", " // ")


def other_names(card: dict) -> set[str]:
    """Names an English printing shows instead of the card's own ("Khan, Engineered Evil")."""
    flavor = card.get("flavor_name") or _joined_faces(card, "flavor_name", " // ")
    return {n for n in (flavor, printed_name(card)) if n and n != card["name"]}


def printing_fields(card: dict, image: tuple[int | None, int]) -> tuple:
    """Printing-level columns, in schema order, after id and oracle_ref."""
    return (
        card["set"],
        card["collector_number"],
        cn_sort(card["collector_number"]),
        card["lang"],
        printed_name(card) if card["lang"] != "en" else None,
        card["rarity"],
        card.get("released_at"),
        bit_mask(card.get("finishes"), FINISH_BITS),
        sum(bit for key, bit in FLAG_BITS.items() if card.get(key)),
        bit_mask(card.get("games"), GAME_BITS),
        card.get("border_color"),
        card.get("frame"),
        ",".join(card.get("frame_effects") or ()) or None,
        ",".join(card.get("promo_types") or ()) or None,
        _first(card, "artist"),
        _first(card, "flavor_text"),
        *image,
        card.get("tcgplayer_id"),
        card.get("cardmarket_id"),
    )


def _insert_fwb(db: sqlite3.Connection, cards: list[tuple[int, dict]]) -> int:
    """Adds (oracle ref, Scryfall card) pairs as the set FWB, described by Revised's set row."""
    if not cards:
        return 0
    db.execute(
        "INSERT INTO card_set SELECT ?, 'Foreign White Border', set_type, released_at, ?, "
        "NULL, 0, icon_svg_uri FROM card_set WHERE code = '3ed'",
        (FWB, len({card["collector_number"] for _, card in cards})),
    )
    first = db.execute("SELECT max(id) + 1 FROM printing").fetchone()[0]
    for pid, (ref, card) in enumerate(cards, start=first):
        fields = printing_fields({**card, "set": FWB}, image_version(card) or (None, 0))
        db.execute(
            "INSERT INTO printing VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (pid, card["id"], ref, *fields),
        )
    return len(cards)


def fwb_printings(path: Path) -> dict[tuple[str, str], str]:
    """(collector number, language) -> Scryfall ID of the catalog's FWB printings."""
    db = sqlite3.connect(path)
    try:
        return {
            (number, lang): sid
            for number, lang, sid in db.execute(
                "SELECT collector_number, lang, scryfall_id FROM printing "
                "WHERE set_code = ?",
                (FWB,),
            )
        }
    finally:
        db.close()


def fwb_names(path: Path) -> dict[str, list[str]]:
    """norm(card name) -> Scryfall IDs of the catalog's FWB printings of it (one per language)."""
    db = sqlite3.connect(path)
    try:
        out: dict[str, list[str]] = {}
        for name, sid in db.execute(
            "SELECT o.name, p.scryfall_id FROM printing p JOIN oracle o ON o.id = p.oracle_ref "
            "WHERE p.set_code = ? ORDER BY p.scryfall_id",
            (FWB,),
        ):
            out.setdefault(norm(name), []).append(sid)
        return out
    finally:
        db.close()


def secret_lair_extras(path: Path) -> dict[tuple[str, str], set[tuple[str, str]]]:
    """(set code, deck name) -> (Scryfall ID, finish) of every extra card the drop may hold.

    MTGJSON's decks leave the extra card out. The set file's sealed products have it: a fixed
    card, one of a few (variable) or one from a pool (pack, a booster of the set).
    """
    with gzip.open(path, "rt", encoding="utf-8") as f:
        data = json.load(f)["data"]
    scryfall = {
        c["uuid"]: c["identifiers"]["scryfallId"]
        for c in data["cards"] + data["tokens"]
    }
    boosters = data.get("booster") or {}
    out: dict[tuple[str, str], set[tuple[str, str]]] = {}
    for product in data["sealedProduct"]:
        contents = product.get("contents") or {}
        configs = [c for v in contents.get("variable", ()) for c in v["configs"]]
        found: list[tuple[str, str]] = []
        for part in (contents, *configs):
            for c in part.get("card", ()):
                finish = (
                    "etched"
                    if c.get("etched")
                    else "foil"
                    if c.get("foil")
                    else "nonfoil"
                )
                found.append((c["uuid"], finish))
            for pack in part.get("pack", ()):
                for sheet in boosters.get(pack["code"], {}).get("sheets", {}).values():
                    finish = "foil" if sheet["foil"] else "nonfoil"
                    found += [(uuid, finish) for uuid in sheet["cards"]]
        extras = {(scryfall[u], finish) for u, finish in found if u in scryfall}
        for deck in contents.get("deck", ()):
            out.setdefault((deck["set"].lower(), deck["name"]), set()).update(extras)
    return out


def _insert_precons(
    db: sqlite3.Connection,
    set_decks: Path,
    uuid_to_scryfall: dict[str, str],
    printing_ref: dict[str, int],
    digital: set[int],
    extras: dict[tuple[str, str], set[tuple[str, str]]],
) -> dict[str, int]:
    csv.field_size_limit(1 << 24)  # board columns hold long JSON lists
    precons = cards_total = skipped = extras_total = 0
    with gzip.open(set_decks, "rt", encoding="utf-8", newline="") as f:
        for deck in csv.DictReader(f):
            # Faces of one card can map to the same printing: keep the larger count.
            cards: dict[tuple[int, str, str], int] = {}
            for column, board in PRECON_BOARDS.items():
                for e in json.loads(deck[column] or "[]"):
                    pid = printing_ref.get(uuid_to_scryfall.get(e["uuid"], ""))
                    if pid is None:
                        skipped += 1
                        continue
                    finish = (
                        "etched"
                        if e.get("isEtched")
                        else "foil"
                        if e.get("isFoil")
                        else "nonfoil"
                    )
                    key = (pid, board, finish)
                    cards[key] = max(cards.get(key, 0), int(e["count"]))
            if not cards:
                continue
            precons += 1
            db.execute(
                "INSERT INTO precon VALUES (?,?,?,?,?,?)",
                (
                    precons,
                    deck["setCode"].lower(),
                    deck["name"],
                    deck["type"] or None,
                    deck["releaseDate"] or None,
                    int(all(pid in digital for pid, _, _ in cards)),
                ),
            )
            if deck["type"] == SECRET_LAIR:
                own = len(cards)
                for sid, finish in extras.get(
                    (deck["setCode"].lower(), deck["name"]), ()
                ):
                    if sid in printing_ref:
                        cards[printing_ref[sid], "side", finish] = 1
                extras_total += len(cards) - own
            db.executemany(
                "INSERT INTO precon_card VALUES (?,?,?,?,?)",
                ((precons, pid, b, n, fin) for (pid, b, fin), n in cards.items()),
            )
            cards_total += len(cards)
    return {
        "precon": precons,
        "precon_card": cards_total,
        "precon_skipped": skipped,
        "secret_lair_extra": extras_total,
    }


def build_catalog(
    out: Path,
    default_cards: Path,
    all_cards: Path | None,
    rulings: Path,
    sets: list[dict],
    meta: dict[str, str],
    set_decks: Path | None = None,
    uuid_to_scryfall: dict[str, str] | None = None,
    secret_lair: Iterable[Path] = (),
) -> dict[str, int]:
    """Write a fresh catalog database to out; returns row counts.

    Precons need MTGJSON's setDecks.csv.gz plus its uuid -> Scryfall ID map, and
    its files of the Secret Lair sets for the extra cards of those drops.
    """
    out.unlink(missing_ok=True)
    db = sqlite3.connect(out)
    db.executescript(SCHEMA)
    stats: dict[str, int] = {}

    with db:
        db.executemany(
            "INSERT INTO card_set VALUES (?,?,?,?,?,?,?,?)",
            (
                (
                    s["code"],
                    s["name"],
                    s.get("set_type"),
                    s.get("released_at"),
                    s.get("card_count"),
                    s.get("parent_set_code"),
                    int(bool(s.get("digital"))),
                    s.get("icon_svg_uri"),
                )
                for s in sets
            ),
        )

        # Pass 1: printings, collecting oracle rows in memory to build the format list.
        oracle_ref: dict[str, int] = {}
        oracle_rows: list[tuple] = []
        oracle_legal: list[dict] = []
        formats: dict[str, None] = {}
        printing_ref: dict[str, int] = {}
        printing_oracle: dict[int, int] = {}
        token_pairs: set[tuple[int, str]] = set()
        digital: set[int] = set()
        names: set[tuple[int, str, str]] = set()
        image_unmatched = 0
        for card in read_jsonl(default_cards):
            oid = _first(card, "oracle_id")
            if oid is None:
                continue
            ref = oracle_ref.get(oid)
            if ref is None:
                ref = oracle_ref[oid] = len(oracle_rows) + 1
                oracle_rows.append(oracle_fields(card))
                legalities = card.get("legalities") or {}
                oracle_legal.append(legalities)
                formats.update(dict.fromkeys(legalities))
            elif oracle_rows[ref - 1][2] == "reversible_card" != card["layout"]:
                # A reversible printing is two copies of one card ("A // A"):
                # describe the card with a regular printing when there is one.
                oracle_rows[ref - 1] = oracle_fields(card)
            pid = len(printing_ref) + 1
            printing_ref[card["id"]] = pid
            printing_oracle[pid] = ref
            if card["lang"] == "en":
                names.update((ref, "en", n) for n in other_names(card))
            if card.get("digital"):
                digital.add(pid)
            image = image_version(card)
            if image is None:
                image_unmatched += 1
                image = (None, 0)
            db.execute(
                "INSERT INTO printing VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (pid, card["id"], ref, *printing_fields(card, image)),
            )
            for part in card.get("all_parts") or ():
                if part.get("component") == "token":
                    token_pairs.add((ref, part["id"]))

        format_names = list(formats)
        db.executemany(
            "INSERT INTO format VALUES (?,?)", enumerate(format_names, start=1)
        )
        for (oid, ref), fields, legalities in zip(
            oracle_ref.items(), oracle_rows, oracle_legal, strict=True
        ):
            legal = "".join(
                LEGALITY_CODES.get(legalities.get(f, "not_legal"), "n")
                for f in format_names
            )
            db.execute(
                "INSERT INTO oracle VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (ref, oid, *fields[:15], legal, *fields[15:]),
            )
            for idx, face in enumerate(json.loads(fields[-1] or "[]")):
                colors = face.get("colors")
                db.execute(
                    "INSERT INTO face VALUES (?,?,?,?,?,?)",
                    (
                        ref,
                        idx,
                        None if colors is None else bit_mask(colors, COLOR_BITS),
                        face.get("power"),
                        face.get("toughness"),
                        face.get("loyalty"),
                    ),
                )
        stats["oracle"] = len(oracle_rows)
        stats["printing"] = len(printing_ref)
        stats["image_unmatched"] = image_unmatched

        tokens = {
            (ref, printing_oracle[printing_ref[tid]])
            for ref, tid in token_pairs
            if tid in printing_ref
        }
        db.executemany(
            "INSERT INTO token_link VALUES (?,?)", ((a, b) for a, b in tokens if a != b)
        )

        # Pass 2: printed names in the search languages, and the FWB printings,
        # from the all-languages file.
        fwb: list[tuple[int, dict]] = []
        if all_cards is not None:
            for card in read_jsonl(all_cards):
                if card["lang"] not in SEARCH_LANGS:
                    continue
                ref = oracle_ref.get(_first(card, "oracle_id"))
                name = printed_name(card)
                if ref is not None and name:
                    names.add((ref, card["lang"], name))
                if (
                    ref is not None
                    and card["set"] == "3ed"
                    and card["lang"] in FWB_LANGS
                ):
                    fwb.append((ref, card))
        stats["foreign_white_border"] = _insert_fwb(db, fwb)
        db.executemany(
            "INSERT INTO foreign_name VALUES (?,?,?,?)",
            ((ref, lang, n, norm(n)) for ref, lang, n in names),
        )
        stats["foreign_name"] = len(names)

        count = 0
        for r in read_jsonl(rulings):
            ref = oracle_ref.get(r.get("oracle_id"))
            if ref is not None:
                db.execute(
                    "INSERT INTO ruling VALUES (?,?,?,?)",
                    (ref, r.get("published_at"), r.get("source"), r["comment"]),
                )
                count += 1
        stats["ruling"] = count

        stats.update(
            _insert_precons(
                db,
                set_decks,
                uuid_to_scryfall or {},
                printing_ref,
                digital,
                {k: v for f in secret_lair for k, v in secret_lair_extras(f).items()},
            )
            if set_decks is not None
            else {}
        )

        meta = {
            **meta,
            "schema_version": str(SCHEMA_VERSION),
            "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        db.executemany("INSERT INTO meta VALUES (?,?)", meta.items())

    db.execute("ANALYZE")
    db.execute("VACUUM")
    db.close()
    return stats
