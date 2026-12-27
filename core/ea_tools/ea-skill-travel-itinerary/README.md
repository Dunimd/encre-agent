# Travel Itinerary

Builds multi-day travel itineraries with logistics, pacing, and combined transport + stays + activities.

## What it does

A travel-planning skill that assembles complete multi-day itineraries. It combines transport, accommodation, and activities into a coherent day-by-day plan, handling logistics and pacing so the trip is realistic rather than overstuffed. It uses **search + fetch** against aggregator sources to fill in real, current details.

## How to use

Trigger it when the user asks for a trip plan or itinerary. Gather the destination and dates, research transport/stays/activities with `web_search` + `web_fetch`, then lay out each day with sensible pacing and travel time between stops in an `info` card (`display: "base"`, self-contained HTML).

## Configuration

None required; relies on the agent's `web_search`, `web_fetch`, and `info` tools. Opening hours, prices, and travel times come from fetched pages — never fabricated.

## Requirements

Bundled with Encre Agent; no extra setup, no CLI, no package install.
