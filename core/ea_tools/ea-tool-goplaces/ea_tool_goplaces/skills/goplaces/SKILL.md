---
name: goplaces
description: "Google Places API (New) and Routes CLI (goplaces): search places by text, find nearby places, autocomplete, resolve locations, fetch details/reviews/photos, search along a route and get directions with compact text or stable JSON output."
aliases:
  - goplaces
  - google-places
  - google-places-cli
  - places
when_to_use: "Look up places, restaurants, cafes, shops, hotels, ratings, opening hours, reviews, photos, coordinates or place IDs; find places near a location or along a route; get directions or distance/duration through the goplaces CLI."
metadata:
  requires:
    bins:
      - goplaces
  cliHelp: "goplaces --help"
---

# Goplaces (Google Places API New + Routes)

Run all commands through the `terminal` tool. Prefer `--json` whenever you will compare, filter or compute with the result; default output is compact human-readable text. Use `goplaces <command> --help` for the installed version's exact flags.

## Safety and cost

- **Every API call is billed** against the configured Google Maps Platform key and is quota-limited. Do not probe, retry repeatedly or batch-refresh many places unless the user asked for it.
- **Never print or pass the API key.** The host injects `GOOGLE_PLACES_API_KEY` into the CLI environment; do not echo it, put it in command arguments or output it in results.
- **Quote facts exactly** as returned (names, addresses, ratings, review counts, hours, prices, distances, durations). Never invent or round values; an empty result or failed call is not proof that a place does not exist.
- **Confirm high-volume or expensive work** (large `route` scans, many details calls, many pages) with the user first. Fetch details or photos only for the candidates that matter.

## Quick workflow

1. Extract the user's constraints: query or category, location, open-now, minimum rating, price level, language/region, count.
2. Pick the narrowest command: `search` for text queries, `nearby` when the user gave coordinates and radius, `resolve` to turn an area name into coordinates/place candidates.
3. Pass filters to the API instead of fetching broadly and filtering locally.
4. Fetch `details` (optionally `--reviews --photos`) only for the shortlisted places.
5. Present a short ranked list with the facts that drove the ranking and cite Google Places as the source.

## Commands

### Search by text

```shell
goplaces search "coffee" --min-rating 4 --open-now --limit 5 --json
goplaces search "pizza" --lat 40.8065 --lng -73.9719 --radius-m 3000 --language en --region US --json
goplaces search "sushi" --page-token "$NEXT_PAGE_TOKEN" --json
```

- `--limit` 1-20 (default 10); `--page-token` continues a paginated response.
- `--type` is repeatable (category filter); `--keyword` appends a keyword to the text query.
- `--open-now` limits to currently open places; `--min-rating` 0-5; `--price-level` 0-4, repeatable.
- `--lat`, `--lng`, `--radius-m` form an optional location bias and must be supplied together.
- `--language` (BCP-47) and `--region` (CLDR) are optional hints.
- `--json` returns a response object with `results` and any `next_page_token`; stop paginating when the token is empty (never pass an empty `--page-token`).

### Nearby search

```shell
goplaces nearby --lat 47.6062 --lng -122.3321 --radius-m 1500 --type cafe --type bakery --limit 5 --json
```

- `--lat`, `--lng`, `--radius-m` are required.
- `--limit` 1-20 (default 10); `--type` and `--exclude-type` are repeatable; `--language`/`--region` optional.
- `--json` returns `results` and any `next_page_token`; results can include `business_status`.

### Autocomplete

```shell
goplaces autocomplete "cof" --session-token "goplaces-demo" --limit 5 --json
goplaces autocomplete "pizza" --lat 40.7411 --lng -73.9897 --radius-m 1500 --json
```

- `--limit` 1-20 (default 5); `--session-token` should be a fresh token per autocomplete session.
- Location bias requires all three of `--lat`, `--lng`, `--radius-m`.
- `details` cannot send the autocomplete session token to complete the session.

### Resolve a free-form location

```shell
goplaces resolve "Riverside Park, New York" --limit 5 --region US --json
```

- Turns location text into candidate places (useful before `details`, `directions` or scripts needing a place ID).
- `--limit` 1-10 (default 5); `--language`/`--region` optional.

### Place details, reviews and photos

```shell
goplaces details ChIJN1t_tDeuEmsRUsoyG83frY4 --reviews --photos --json
goplaces photo "places/PLACE_ID/photos/PHOTO_ID" --max-width 1200 --json
```

- `details` takes a place ID and returns address, coordinates, contact links, opening hours and status; `--reviews` includes reviews and `--photos` includes photo metadata.
- `photo` converts a photo resource name (from `details --photos`) into a media URL; provide at least one of `--max-width` / `--max-height` (1-4800 pixels).

### Route-aware search

```shell
goplaces route "coffee" --from "Seattle, WA" --to "Portland, OR" --max-waypoints 5 --json
```

- `--from` and `--to` give origin and destination address or place name.
- `--mode` is `DRIVE`, `WALK`, `BICYCLE`, `TWO_WHEELER` or `TRANSIT` (default `DRIVE`).
- `--radius-m` search radius per sampled waypoint (default 1000); `--max-waypoints` default 5; `--limit` per waypoint 1-20 (default 5).
- Requires both **Places API (New)** and **Routes API** enabled on the key.

### Directions and distance

```shell
goplaces directions --from "Pike Place Market" --to "Space Needle" --json
goplaces directions --from "Pike Place Market" --to "Space Needle" --mode drive --compare --steps --units imperial --json
goplaces directions --from "GIG Airport" --to "Leblon, Rio de Janeiro" --mode transit --arrival-time "2026-02-01T18:30:00Z" --json
```

- Inputs: `--from`/`--to` addresses or place names; `--from-place-id`/`--to-place-id` place IDs; or coordinate pairs `--from-lat`+`--from-lng` / `--to-lat`+`--to-lng` (provide both in a pair).
- `--mode` is `walk`, `drive`, `bicycle` or `transit` (default `walk`).
- `--compare` adds a second-mode comparison; `--steps` includes step-by-step instructions; `--units` is `metric` (default) or `imperial`.
- `--departure-time` (RFC3339) is supported for time-aware routing; `--arrival-time` is for transit and is mutually exclusive with departure time (must fall within Google's schedule window).
- Driving modifiers: `--avoid-tolls`, `--avoid-highways`, `--avoid-ferries`. `--language`/`--region` optional.
- Requires **Routes API** enabled on the key.

## Global flags and output

| Flag | Meaning |
|---|---|
| `--json` | Stable machine-readable response shape (preferred for parsing/comparison) |
| `--no-color` | Disable ANSI color (also honours non-empty `NO_COLOR`) |
| `--timeout <duration>` | Request timeout |
| `--api-key <key>` | Key override; avoid — the host injects `GOOGLE_PLACES_API_KEY` |
| `--api-key-file <path>` | POSIX only private key file (`0600`/`0400`); unavailable on Windows and conflicts with `--api-key` |

Endpoint overrides intended for tests/proxies: `GOOGLE_PLACES_BASE_URL` (default `https://places.googleapis.com/v1`), `GOOGLE_ROUTES_BASE_URL` and `GOOGLE_DIRECTIONS_BASE_URL` (default `https://routes.googleapis.com`). Blank filter values and empty page tokens fail before any API call; omit unused flags instead of passing empty strings.

## Common pitfalls

- Assuming repeated `--type` filters are ignored: current goplaces sends repeatable types to Google.
- Passing an empty `--page-token "$token"` when no next page exists — it is an error; stop when the token is empty.
- Treating one page as complete: inspect `next_page_token` in `--json` output and follow up when needed.
- Presenting a place name without its address: two venues often share a name.
- Searching the whole city for a generic term and returning an unfiltered dump; apply constraints and return a short ranked list.

## References

- Documentation: <https://goplaces.sh/>
- Source and releases: <https://github.com/openclaw/goplaces>
- API key setup: <https://github.com/openclaw/goplaces/blob/main/docs/api-key-setup.md>
