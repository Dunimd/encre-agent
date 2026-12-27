# Travel Trains

Looks up train tickets, schedules, fares, and rail passes.

## What it does

A travel-research skill for rail travel. It searches train schedules, compares fares, and checks rail passes for a route. It uses **search + fetch** against official railway and aggregator sites to get current, accurate data.

## How to use

Trigger it when the user asks about trains, rail schedules, or fares. Run the search workflow with `web_search` + `web_fetch` against the relevant official/aggregator sources and present the options with times and prices in an `info` card (`display: "base"`, self-contained HTML).

## Configuration

None required; relies on the agent's `web_search`, `web_fetch`, and `info` tools. Schedules, fares, and availability come from fetched pages — never fabricated.

## Requirements

Bundled with Encre Agent; no extra setup, no CLI, no package install.
