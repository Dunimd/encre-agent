# Travel Flights

Searches and compares flight fares, routes, and layovers.

## What it does

A travel-research skill for air travel. It searches flights, compares fares across airlines, tracks price trends for a route, and analyzes routes/layovers. With no open API available, it uses **search + fetch** against aggregator sites to gather current schedules and prices.

## How to use

Trigger it when the user asks about flights, fares, or flight routes. Run the search workflow with `web_search`, fetch the result pages with `web_fetch`, and render the comparison card with the `info` tool (`display: "base"`, self-contained HTML). Compare options and present the best choices with prices and connection details.

## Configuration

None required; relies on the agent's `web_search`, `web_fetch`, and `info` tools. Schedules and fares come from fetched pages — never fabricated.

## Requirements

Bundled with Encre Agent; no extra setup, no CLI, no package install.
