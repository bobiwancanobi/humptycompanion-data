"""Downloads from Scryfall, MTGJSON and the ECB, cached under .cache/."""

import json
import shutil
import urllib.request
from pathlib import Path

# Generic client name: Scryfall requires an accurate User-Agent; no personal details.
USER_AGENT = "HumptyCompanionData/0.1"
SCRYFALL_BULK_INDEX = "https://api.scryfall.com/bulk-data"
SCRYFALL_SETS = "https://api.scryfall.com/sets"
MTGJSON_BASE = "https://mtgjson.com/api/v5/"
ECB_DAILY = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"


def _request(url: str) -> urllib.request.Request:
    return urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"}
    )


def fetch_json(url: str) -> dict:
    with urllib.request.urlopen(_request(url), timeout=60) as resp:
        return json.load(resp)


def fetch_bytes(url: str) -> bytes:
    with urllib.request.urlopen(_request(url), timeout=60) as resp:
        return resp.read()


def download(url: str, dest: Path) -> Path:
    """Stream url to dest, skipping the download if dest already exists."""
    if dest.exists():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    with (
        urllib.request.urlopen(_request(url), timeout=60) as resp,
        part.open("wb") as f,
    ):
        shutil.copyfileobj(resp, f, length=1 << 20)
    part.replace(dest)
    return dest


def scryfall_bulk(cache: Path, kinds: list[str]) -> dict[str, tuple[str, Path]]:
    """Download the given Scryfall bulk types; returns kind -> (updated_at, path)."""
    index = {item["type"]: item for item in fetch_json(SCRYFALL_BULK_INDEX)["data"]}
    out = {}
    for kind in kinds:
        item = index[kind]
        uri = item["jsonl_download_uri"]
        out[kind] = (
            item["updated_at"],
            download(uri, cache / "scryfall" / uri.rsplit("/", 1)[1]),
        )
    return out


def mtgjson(cache: Path, files: list[str]) -> tuple[str, dict[str, Path]]:
    """Download MTGJSON files (paths relative to api/v5/); returns (build date, name -> path)."""
    date = fetch_json(MTGJSON_BASE + "Meta.json")["data"]["date"]
    folder = cache / "mtgjson" / date
    return date, {
        f: download(MTGJSON_BASE + f, folder / f.replace("/", "_")) for f in files
    }
