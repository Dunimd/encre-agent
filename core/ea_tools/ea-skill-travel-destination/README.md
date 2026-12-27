# Travel Destination

Discovers travel destinations — attractions, points of interest, neighborhoods, food, and things to do.

## What it does

A travel-research skill that finds destination highlights. Because there is no open API for this data, it uses **search + fetch** against aggregator sites to gather attraction lists, POI details, neighborhood guides, and local food recommendations. It pairs with the other `travel-*` skills to build a complete trip plan.

## How to use

Trigger it when the user asks what to do or see in a destination. Run the search workflow with `web_search`, fetch the most relevant pages with `web_fetch`, and render a concise destination card with the `info` tool (`display: "base"`, self-contained HTML). Follow the skill's best practices and avoid its listed pitfalls.

## Configuration

None required; relies on the agent's `web_search`, `web_fetch`, and `info` tools. Live ratings, hours, and prices come from fetched pages — never fabricated.

## Requirements

Bundled with Encre Agent; no extra setup, no CLI, no package install.
