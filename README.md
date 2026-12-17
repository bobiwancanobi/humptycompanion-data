# humptycompanion-data

Card data for HumptyCompanion, a personal Magic: The Gathering collection app for Android.
A GitHub Actions workflow runs every day at 06:30 UTC and publishes compact SQLite files on the release `data`.

## Files on the release
- `manifest.json`: read this first. For each file it gives the name, a content hash, the source date, the schema version, the size and the sha256.
- `catalog-<hash>.sqlite.gz`: sets, cards, printings, foreign names (IT, ES, FR, DE, RU, JA), rulings, tokens and precons. It changes only when the card data changes.
- `prices-<hash>.sqlite.gz`: one price per store, retail and buylist, by finish, plus ECB exchange rates. Daily.

Manifest:
https://github.com/bobiwancanobi/humptycompanion-data/releases/download/data/manifest.json

## Run locally
Needs uv.
- Build: `uv run humptycompanion-data` (add `--no-foreign` to skip the 389 MB all-languages file)
- Test: `uv run pytest`

## Sources and attribution
Card data from Scryfall:
https://scryfall.com

Prices and preconstructed decks from MTGJSON:
https://mtgjson.com

Exchange rates from the European Central Bank:
https://www.ecb.europa.eu

Unofficial Fan Content permitted under the Fan Content Policy. Not approved/endorsed by Wizards. Portions of the materials used are property of Wizards of the Coast. ©Wizards of the Coast LLC.
