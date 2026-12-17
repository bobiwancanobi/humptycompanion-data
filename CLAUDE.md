# humptycompanion-data

Card data pipeline for the HumptyCompanion Android app (sibling folder `../HumptyCompanion`, roadmap in its PLAN.md).
Downloads Scryfall bulk data, MTGJSON prices and IDs and ECB exchange rates, then builds `out/catalog-<hash>.sqlite.gz`, `out/prices-<hash>.sqlite.gz` and `out/manifest.json`.
Published by `.github/workflows/build.yml` (daily, 06:30 UTC) to the rolling release `data` of the public repo `bobiwancanobi/humptycompanion-data` (card data only).
`<hash>` is `content_hash()`: the tables without `meta`. With `--previous-manifest`, unchanged files are reused and not uploaded again; `humptycompanion-publish` uploads new files, then the manifest, then deletes files the manifest no longer names.
If GitHub pauses the schedule after 60 days without repo activity, re-enable it with `gh workflow enable build.yml`.

## Stack
Python 3.15 with uv, standard library only at runtime. pytest and ruff are dev dependencies.

## Commands
- Build everything: `uv run humptycompanion-data` (add `--no-foreign` to skip the 389 MB all-languages file)
- Publish `out/` to the release (needs `gh`): `uv run humptycompanion-publish`
- Test: `uv run pytest`
- If `uv` isn't on the PATH (winget installed it; shells opened before that don't see it): `& "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\astral-sh.uv_Microsoft.Winget.Source_8wekyb3d8bbwe\uv.exe"`
- Format and lint: `uv run ruff format .` and `uv run ruff check .`

## Conventions
- Downloads are cached in `.cache/` and the build output goes to `out/`. Both are gitignored.
- The app references cards only by Scryfall ID (printing) or oracle ID. Integer ids are internal to one catalog build.
- `catalog.norm()` is the name normalization the app must reproduce exactly.
- Bump `SCHEMA_VERSION` in `catalog.py` or `prices.py` whenever a table changes.
- HTTP requests use the generic User-Agent in `sources.py` and carry no personal details.
