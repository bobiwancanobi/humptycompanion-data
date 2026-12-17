# humptycompanion-data

Card data pipeline for the HumptyCompanion Android app (sibling folder `../HumptyCompanion`, roadmap in its PLAN.md).
Downloads Scryfall bulk data, MTGJSON prices and IDs and ECB exchange rates, then builds `out/catalog.sqlite.gz`, `out/prices.sqlite.gz` and `out/manifest.json`.
Planned: a daily GitHub Actions run publishing these as Release assets (public repo, card data only).

## Stack
Python 3.15 with uv, standard library only at runtime. pytest and ruff are dev dependencies.

## Commands
- Build everything: `uv run humptycompanion-data` (add `--no-foreign` to skip the 389 MB all-languages file)
- Test: `uv run pytest`
- Format and lint: `uv run ruff format .` and `uv run ruff check .`

## Conventions
- Downloads are cached in `.cache/` and the build output goes to `out/`. Both are gitignored.
- The app references cards only by Scryfall ID (printing) or oracle ID. Integer ids are internal to one catalog build.
- `catalog.norm()` is the name normalization the app must reproduce exactly.
- Bump `SCHEMA_VERSION` in `catalog.py` or `prices.py` whenever a table changes.
- HTTP requests use the generic User-Agent in `sources.py` and carry no personal details.
