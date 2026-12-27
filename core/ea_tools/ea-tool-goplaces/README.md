# Goplaces

Searches and resolves places with the Google Places API (New) from the terminal.

## What it does

A CLI wrapper around the Google Places API (New) that provides:

- **Text search** — find places by free-text query.
- **Place resolution** — resolve a place from an ID or known details.
- **Place details** — get full details for a resolved place.

Output is human-readable by default; `--json` returns structured JSON. All calls run through the `terminal` tool.

## How to use

Read the request constraints first (location, category, open-now, rating floor, budget, count), then search with those constraints directly — don't search generically and filter afterwards.

## Configuration

Required environment variable: `GOOGLE_PLACES_API_KEY`.

## Requirements

Bundled with Encre Agent; requires a Google Cloud project with the Places API (New) enabled and an API key.
