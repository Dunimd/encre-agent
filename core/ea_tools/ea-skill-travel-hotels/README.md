# Travel Hotels

Compares lodging prices, reads reviews, and finds short-stay rentals.

## What it does

A travel-research skill for accommodation. It compares hotel prices, reads guest reviews, and surfaces short-stay rentals. With no open API, it uses **search + fetch** against aggregator and booking sites to gather current availability and pricing.

## How to use

Trigger it when the user asks about hotels, lodging, or short-stay rentals. Run the search workflow with `web_search`, fetch the listing/review pages with `web_fetch`, compare options by price and review quality, and render a shortlist with the `info` tool (`display: "base"`, self-contained HTML).

## Configuration

None required; relies on the agent's `web_search`, `web_fetch`, and `info` tools. Prices and guest scores come from fetched pages — never fabricated.

## Requirements

Bundled with Encre Agent; no extra setup, no CLI, no package install.
