# Yelp

Searches businesses, reviews, and local options, and audits listing quality using the official Yelp APIs plus public pages.

## What it does

A Yelp-specific research skill for when the answer depends on Yelp's own fields — rating, review count, categories, price, location, transactions, hours, photos, and business-page evidence — rather than a generic web search. It keeps state in `~/yelp/` (runs a setup guide if missing).

Three core rules govern every use:

1. **Choose the operating mode before querying** — consumer research vs owner-side actions.
2. **Resolve the exact business before analysis** — confirm the specific business, not a fuzzy match.
3. **Separate consumer research from owner actions** — never mix the two.

## How to use

Trigger it on "find a restaurant", "compare local options", or "audit my listing". First ensure the `~/yelp/` state exists, then follow the three rules for the chosen mode.

## Configuration

Requires Yelp API credentials (for the official API path); public-page paths need none.

## Requirements

Bundled with Encre Agent; Yelp API key required for API-based lookups.
