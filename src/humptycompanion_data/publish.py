"""Publishes out/ to the rolling GitHub Release 'data' with the gh CLI.

Order matters for phones syncing meanwhile: new files first, then manifest.json,
then the files the new manifest no longer names.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

TAG = "data"
NOTES = "Daily card data build. Read manifest.json first: it names the current files."


def plan(manifest: dict, assets: set[str]) -> tuple[list[str], list[str]]:
    """(files to upload, assets to delete) for a new manifest and the release's assets."""
    wanted = {entry["file"] for entry in manifest.values()}
    return sorted(wanted - assets), sorted(assets - wanted - {"manifest.json"})


def gh(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["gh", *args], check=check, capture_output=True, text=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("out"))
    args = parser.parse_args()
    manifest = json.loads((args.out / "manifest.json").read_text(encoding="utf-8"))

    if gh("release", "view", TAG, check=False).returncode != 0:
        gh("release", "create", TAG, "--title", "Card data", "--notes", NOTES)
    view = json.loads(gh("release", "view", TAG, "--json", "assets").stdout)
    upload, delete = plan(manifest, {a["name"] for a in view["assets"]})

    missing = [name for name in upload if not (args.out / name).exists()]
    if missing:
        sys.exit(
            f"not in {args.out} and not on the release: {missing};"
            " rebuild without --previous-manifest"
        )
    for name in upload:
        gh("release", "upload", TAG, str(args.out / name))
        print("uploaded", name)
    gh("release", "upload", TAG, str(args.out / "manifest.json"), "--clobber")
    print("uploaded manifest.json")
    for name in delete:
        gh("release", "delete-asset", TAG, name, "--yes")
        print("deleted", name)
