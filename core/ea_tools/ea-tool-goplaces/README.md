# Goplaces

Searches Google Places API (New) and Routes from the terminal with the official `goplaces` CLI.

## What it does

- **Search and nearby** — text search and radius-restricted nearby discovery with type, rating, price-level, open-now, language/region and location-bias filters.
- **Resolve and autocomplete** — turn free-form location names into coordinate/place candidates and get place/query suggestions from partial input.
- **Details and photos** — fetch address, coordinates, contact links, opening hours and status; optionally reviews and photo metadata, then resolve a photo resource to a media URL.
- **Routes and directions** — search places along a route and get distance, duration, steps, mode comparison and time-aware directions.
- Output is compact human text by default; `--json` returns stable structured output.

## How it works

- Declares `goplaces` in `requires_bins`; activation bootstraps the official CLI when missing: Windows downloads the official release zip (checksum-verified) into `%LOCALAPPDATA%\Programs\goplaces`, macOS uses Homebrew `openclaw/tap/goplaces`, and Linux downloads the official release tarball (checksum-verified) into `~/.local/bin`.
- Declares the shared CLI auth contract (`kind: "cli"`): a Google Maps Platform API key stored as an encrypted auth field and injected as `GOOGLE_PLACES_API_KEY`. The official CLI has no login/logout command or credential store, so there are no apply/logout steps.
- Ships the single user-facing `goplaces` skill (`skills/goplaces/SKILL.md`) covering all eight official commands and current flags; no installation or login checks live in the skill body.
- Registers the official `places.googleapis.com` and `routes.googleapis.com` hosts, the `goplaces` binary, and the documented environment allow-list; no config file or inbound listener is needed.

## Configuration

Create a Google Maps Platform API key in the Google Cloud Console, enable **Places API (New)** and (for `route`/`directions`) **Routes API**, then paste the key into the plugin configuration card. Official docs: <https://goplaces.sh/> and <https://github.com/openclaw/goplaces>.
